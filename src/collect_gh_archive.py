"""Step 2: Weekly metrics from GH Archive via the public ClickHouse playground.

Metrics (all weekly, weeks start on Monday, UTC):
    - ``gha_new_repos``: distinct repos with a ``CreateEvent(ref_type='repository')``.
    - ``gha_new_repos_pushed_7d``: of those, repos with a ``PushEvent`` within 7 days of creation.
    - ``gha_active_pushers``: distinct actors with at least one ``PushEvent`` (denominator).

Usage:
    pip install -r requirements.txt
    python src/collect_gh_archive.py --since 2026-10-05     # smoke test first
    python src/collect_gh_archive.py                        # full history

No token is needed. The script is resumable and splits a chunk in half if the
playground rejects the query due to a timeout or memory limit.
"""
import argparse
import datetime as dt
import os
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent      # the folder above src/
PLAY_URL = "https://play.clickhouse.com/"
PLAY_USER = "play"
START = dt.date(2015, 1, 5)                        # a Monday
# The GH Archive / Search ratio is stable (~1.26) through the week of 2025-05-12 and then
# breaks; repository CreateEvents disappear from the feed in Oct 2025 (checked on the
# playground and on raw hourly files). Later event volumes look distorted too.
GHA_RELIABLE_UNTIL = dt.date(2025, 5, 19)          # exclusive, a Monday
RAW = ROOT / "raw" / "gh_archive" / "counts.csv"
DONE = ROOT / "raw" / "gh_archive" / "done_chunks.csv"
STAGED = ROOT / "staged" / "gh_archive.parquet"
PAUSE = 3                                          # be polite to a shared public service
COLUMNS = ["week_start", "source", "metric", "segment", "value",
           "incomplete", "method", "fetched_at"]


class QueryError(Exception):
    """Raised when a ClickHouse playground query fails after retries."""


def run_query(sql, retries=3):
    """Execute a SQL query on the ClickHouse playground.

    Args:
        sql: ClickHouse SQL query string (expected to use ``FORMAT JSON``).
        retries: Maximum number of attempts before raising ``QueryError``.

    Returns:
        List of result row dictionaries from the JSON ``data`` field.

    Raises:
        QueryError: If all retry attempts fail.
    """
    last = None
    for attempt in range(retries):
        try:
            r = requests.post(PLAY_URL, params={"user": PLAY_USER},
                              data=sql.encode("utf-8"), timeout=600)
            if r.status_code == 200:
                time.sleep(PAUSE)
                return r.json()["data"]
            last = f"HTTP {r.status_code}: {r.text[:300]}"
        except requests.RequestException as e:
            last = str(e)
        print(f"  query failed ({last}); retry {attempt + 1}/{retries}")
        time.sleep(10 * (attempt + 1))
    raise QueryError(last)


# ---------------------------------------------------------------- queries
# Chunks are aligned to Mondays; d2 is exclusive. created_at is stored in UTC.

def sql_repos(d1, d2):
    """Build SQL to count weekly created repos and 7-day post-creation pushes.

    Args:
        d1: Inclusive chunk start date (Monday).
        d2: Exclusive chunk end date (Monday).

    Returns:
        ClickHouse SQL query string.
    """
    a = f"toDateTime('{d1} 00:00:00')"
    b = f"toDateTime('{d2} 00:00:00')"
    return f"""
WITH created AS (
    SELECT repo_name, min(created_at) AS t0
    FROM github_events
    WHERE event_type = 'CreateEvent' AND ref_type = 'repository'
      AND created_at >= {a} AND created_at < {b}
    GROUP BY repo_name
),
pushed AS (
    -- first push per repo; look 7 days past the chunk end for late pushes
    SELECT repo_name, min(created_at) AS tp
    FROM github_events
    WHERE event_type = 'PushEvent'
      AND repo_name IN (SELECT repo_name FROM created)
      AND created_at >= {a} AND created_at < {b} + INTERVAL 7 DAY
    GROUP BY repo_name
)
SELECT toString(toMonday(c.t0)) AS week_start,
       count() AS created,
       -- unmatched LEFT JOIN rows get the default value 1970-01-01
       countIf(p.tp != toDateTime(0) AND p.tp <= c.t0 + INTERVAL 7 DAY) AS pushed_7d
FROM created AS c
LEFT JOIN pushed AS p ON c.repo_name = p.repo_name
GROUP BY week_start
ORDER BY week_start
FORMAT JSON"""


def sql_actors(d1, d2):
    """Build SQL to count distinct weekly active pushers.

    Args:
        d1: Inclusive chunk start date (Monday).
        d2: Exclusive chunk end date (Monday).

    Returns:
        ClickHouse SQL query string.
    """
    a = f"toDateTime('{d1} 00:00:00')"
    b = f"toDateTime('{d2} 00:00:00')"
    return f"""
SELECT toString(toMonday(created_at)) AS week_start,
       uniqExact(actor_login) AS value
FROM github_events
WHERE event_type = 'PushEvent'
  AND created_at >= {a} AND created_at < {b}
GROUP BY week_start
ORDER BY week_start
FORMAT JSON"""


# name -> (sql builder, {metric: result column}, default chunk size in weeks,
#          days of extra data needed after the chunk end)
QUERIES = {
    "repos": (sql_repos, {"gha_new_repos": "created",
                          "gha_new_repos_pushed_7d": "pushed_7d"}, 4, 7),
    "actors": (sql_actors, {"gha_active_pushers": "value"}, 26, 0),
}


# ---------------------------------------------------------------- storage
DONE_KEYS = set()


def load_done():
    """Load already-completed ``(query, d1, d2)`` keys into ``DONE_KEYS``."""
    if os.path.exists(DONE):
        df = pd.read_csv(DONE)
        DONE_KEYS.update(zip(df["query"], df["d1"], df["d2"]))


def append_csv(path, df):
    """Append a DataFrame to a CSV file, writing the header if needed.

    Args:
        path: Target CSV file path.
        df: DataFrame rows to append.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, mode="a", header=not os.path.exists(path), index=False)


def fetch_chunk(name, d1, d2):
    """Fetch metrics for ``[d1, d2)``, splitting in half on query failure.

    Args:
        name: Query key from ``QUERIES``.
        d1: Inclusive start date (Monday).
        d2: Exclusive end date (Monday).

    Raises:
        QueryError: If a single-week chunk fails after retries.
    """
    key = (name, d1.isoformat(), d2.isoformat())
    if key in DONE_KEYS:
        return
    sql_fn, metrics, _, _ = QUERIES[name]
    try:
        rows = run_query(sql_fn(d1, d2))
    except QueryError as e:
        weeks = (d2 - d1).days // 7
        if weeks <= 1:
            raise
        print(f"  splitting {name} {d1}..{d2}: {e}")
        half = d1 + dt.timedelta(days=7 * (weeks // 2))
        fetch_chunk(name, d1, half)
        fetch_chunk(name, half, d2)
        return

    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    out = [{
        "week_start": row["week_start"], "source": "gh_archive",
        "metric": metric, "segment": "all", "value": int(row[col]),
        "incomplete": False, "method": f"clickhouse_{name}", "fetched_at": now,
    } for row in rows for metric, col in metrics.items()]
    if not out:
        # An empty result is suspicious (wrong filter, missing data); do not mark
        # the chunk as done, so it is requested again after the cause is fixed.
        print(f"[{name}] {d1}..{d2}: EMPTY RESULT, chunk not marked as done")
        return
    append_csv(RAW, pd.DataFrame(out))
    # log the chunk only after its rows are written (duplicates are deduped in stage())
    append_csv(DONE, pd.DataFrame([{"query": key[0], "d1": key[1], "d2": key[2]}]))
    DONE_KEYS.add(key)
    print(f"[{name}] {d1}..{d2}: {len(rows)} weeks")


def stage():
    """Deduplicate raw rows (keeping the latest fetch) and write staged parquet."""
    df = pd.read_csv(RAW)
    df = (df.sort_values("fetched_at")
            .drop_duplicates(["week_start", "metric", "segment"], keep="last")
            .sort_values(["week_start", "metric", "segment"]))
    os.makedirs(os.path.dirname(STAGED), exist_ok=True)
    df[COLUMNS].to_parquet(STAGED, index=False)
    print(f"staged: {len(df)} rows -> {STAGED}")


# ---------------------------------------------------------------- main
def monday_on_or_before(d):
    """Return the Monday on or before the given date.

    Args:
        d: Input date.

    Returns:
        Date of the Monday for the week containing ``d``.
    """
    return d - dt.timedelta(days=d.weekday())


def main():
    """Parse CLI arguments, fetch missing GH Archive chunks, and stage output."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=dt.date.fromisoformat, default=START,
                    help="first week to fetch (snapped back to a Monday)")
    ap.add_argument("--until", type=dt.date.fromisoformat, default=GHA_RELIABLE_UNTIL,
                    help="exclusive upper bound, snapped back to a Monday "
                         f"(default {GHA_RELIABLE_UNTIL}; pass a later date to override)")
    ap.add_argument("--only", choices=list(QUERIES), help="run one query only")
    ap.add_argument("--chunk-weeks", type=int, help="override chunk size in weeks")
    args = ap.parse_args()

    load_done()
    start = monday_on_or_before(args.since)

    # how far the playground data goes (it may lag behind today)
    data_max = run_query("SELECT toString(max(created_at)) AS m "
                         "FROM github_events FORMAT JSON")[0]["m"]
    data_day = dt.date.fromisoformat(data_max[:10])
    this_monday = monday_on_or_before(dt.date.today())
    print(f"playground data ends at {data_max}")

    for name, (_, _, default_weeks, extra_days) in QUERIES.items():
        if args.only and name != args.only:
            continue
        # only whole weeks, and for "repos" also the 7-day push window after the week
        limit = data_day - dt.timedelta(days=extra_days)
        end = min(monday_on_or_before(limit), this_monday)
        if args.until:
            end = min(end, monday_on_or_before(args.until))
        step = dt.timedelta(weeks=args.chunk_weeks or default_weeks)
        d1 = start
        while d1 < end:
            d2 = min(d1 + step, end)
            fetch_chunk(name, d1, d2)
            d1 = d2
    stage()


if __name__ == "__main__":
    main()
