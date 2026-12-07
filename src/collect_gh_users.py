"""Step 3: Weekly counts of new GitHub accounts via the Search Users API.

Used as a denominator for new repositories (new repos per new account).

Metrics (weekly, weeks start on Monday, UTC):
    - ``new_users``: accounts of ``type:user`` created in the week.
    - ``new_users_with_repos``: same, with at least one public repo (``repos:>0``).

Caution:
    The second metric depends on the search index, which was shown to be
    stale for the ``size`` field of repos created after July 2026. Treat
    ``new_users_with_repos`` as exploratory until checked the same way.

Usage:
    Token is read from ``.env`` in the project root, same as step 1:
        python src/collect_gh_users.py --since 2026-10-05    # pilot first
        python src/collect_gh_users.py                       # full history

The script is resumable: completed weeks are skipped on restart, and weeks
flagged with ``incomplete_results`` are requested again.
"""
import argparse
import datetime as dt
import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent      # the folder above src/
load_dotenv(ROOT / ".env")
TOKEN = os.getenv("GITHUB_TOKEN")
if not TOKEN:
    raise SystemExit(f"GITHUB_TOKEN not found. Check file {ROOT / '.env'}")

URL = "https://api.github.com/search/users"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
}
START = dt.date(2015, 1, 5)          # a Monday
RAW = ROOT / "raw" / "gh_users" / "counts.csv"
STAGED = ROOT / "staged" / "gh_users.parquet"
SLEEP = 2.1                          # search limit is ~30 requests/min

# metric -> query qualifiers
METRICS = {
    "new_users": "type:user",
    "new_users_with_repos": "type:user repos:>0",
}
COLUMNS = ["week_start", "source", "metric", "segment", "value",
           "incomplete", "method", "fetched_at"]


def search_count(q, retries=6):
    """Execute a single GitHub user search query with ``per_page=1``.

    Args:
        q: GitHub user search query string.
        retries: Maximum number of attempts before raising an error.

    Returns:
        Tuple of ``(total_count, incomplete_results)``.

    Raises:
        RuntimeError: If all retry attempts fail.
    """
    params = {"q": q, "per_page": 1}
    for attempt in range(retries):
        try:
            r = requests.get(URL, headers=HEADERS, params=params, timeout=30)
        except requests.RequestException as e:
            wait = 5 * (attempt + 1)
            print(f"Network error: {e}. Retrying in {wait} sec...")
            time.sleep(wait)
            continue

        if r.status_code == 200:
            time.sleep(SLEEP)
            j = r.json()
            return j["total_count"], bool(j.get("incomplete_results"))

        if r.status_code in (403, 429):
            if r.headers.get("Retry-After"):
                wait = int(r.headers["Retry-After"]) + 2
            elif r.headers.get("X-RateLimit-Remaining") == "0":
                wait = max(int(r.headers["X-RateLimit-Reset"]) - int(time.time()) + 2, 10)
            else:
                wait = 60
            print(f"API rate limit. Waiting {wait} sec...")
            time.sleep(wait)
            continue

        print(f"Error {r.status_code}: {r.text[:200]}")
        time.sleep(5)
    raise RuntimeError(f"Failed to execute request: {q}")


def count_range(d1, d2, extra):
    """Count accounts created within an inclusive date range.

    If the API reports incomplete results, retries up to 3 times and then falls
    back to splitting the range into individual days and summing their counts.

    Args:
        d1: Inclusive start date.
        d2: Inclusive end date.
        extra: Additional GitHub user search qualifiers.

    Returns:
        Tuple of ``(total_count, incomplete_flag, method)``, where ``method``
        is ``"week"``, ``"day"``, or ``"days"``.
    """
    q = f"created:{d1.isoformat()}..{d2.isoformat()} {extra}".strip()
    for _ in range(3):
        total, incomplete = search_count(q)
        if not incomplete:
            return total, False, "week" if d1 != d2 else "day"
        time.sleep(5)
    if d1 == d2:
        return total, True, "day"
    total, flag = 0, False
    d = d1
    while d <= d2:
        t, i, _ = count_range(d, d, extra)
        total += t
        flag |= i
        d += dt.timedelta(days=1)
    return total, flag, "days"


def monday_on_or_before(d):
    """Return the Monday on or before the given date.

    Args:
        d: Input date.

    Returns:
        Date of the Monday for the week containing ``d``.
    """
    return d - dt.timedelta(days=d.weekday())


def last_full_week_start(today=None):
    """Return the Monday of the most recent fully completed week.

    Args:
        today: Reference date. Defaults to ``datetime.date.today()``.

    Returns:
        Monday date of the last completed week.
    """
    today = today or dt.date.today()
    return monday_on_or_before(today) - dt.timedelta(days=7)


def load_done():
    """Load keys already collected without the ``incomplete`` flag.

    Returns:
        Set of ``(week_start, metric)`` tuples.
    """
    if not os.path.exists(RAW):
        return set()
    df = pd.read_csv(RAW)
    df = df[~df["incomplete"]]
    return set(zip(df["week_start"], df["metric"]))


def stage():
    """Deduplicate raw rows (keeping the latest fetch) and write staged parquet."""
    df = pd.read_csv(RAW)
    df = (df.sort_values("fetched_at")
            .drop_duplicates(["week_start", "metric", "segment"], keep="last")
            .sort_values(["week_start", "metric", "segment"]))
    os.makedirs(os.path.dirname(STAGED), exist_ok=True)
    df[COLUMNS].to_parquet(STAGED, index=False)
    print(f"staged: {len(df)} rows -> {STAGED}, "
          f"incomplete: {int(df['incomplete'].sum())}")


def main(argv=None):
    """Parse CLI arguments, collect missing weekly user counts, and stage output.

    Args:
        argv: Optional list of CLI arguments. Defaults to ``sys.argv[1:]``.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=dt.date.fromisoformat, default=START,
                    help="first week to fetch (snapped back to a Monday)")
    args = ap.parse_args(argv)

    os.makedirs(os.path.dirname(RAW), exist_ok=True)
    done = load_done()
    last = last_full_week_start()
    week, n = monday_on_or_before(args.since), 0
    while week <= last:
        end = week + dt.timedelta(days=6)
        for metric, extra in METRICS.items():
            if (week.isoformat(), metric) in done:
                continue
            total, incomplete, method = count_range(week, end, extra)
            row = pd.DataFrame([{
                "week_start": week.isoformat(), "source": "gh_search_users",
                "metric": metric, "segment": "all", "value": total,
                "incomplete": incomplete, "method": method,
                "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            }])
            # append immediately so an interrupted run loses nothing
            row.to_csv(RAW, mode="a", header=not os.path.exists(RAW), index=False)
            n += 1
            if n % 20 == 0:
                print(f"[{week}] {metric}: {total}  (rows written: {n})")
        week += dt.timedelta(days=7)
    if os.path.exists(RAW):
        stage()


if __name__ == "__main__":
    main()
