"""Step 5: Weekly counts of new repositories by topic and language (Search API).

Same definition as ``new_repos`` in step 1 (created in the week, forks excluded
by default), with one extra qualifier:
    - ``topics``: metric ``new_repos_topic``, ``segment`` = topic name (``topic:llm``).
    - ``languages``: metric ``new_repos_lang``, ``segment`` = language (``language:Python``).

Cautions (check before drawing conclusions):
    - Topics are added by owners after creation, and language is detected after
      the first push. Counts reflect today's metadata snapshot, so recent weeks
      can be understated while older weeks had more time to get tagged (age bias).
    - A repository can carry several topics, so topic counts must not be summed.
    - Repositories without a detected language are excluded from language counts.

Usage:
    Token is read from ``.env`` in the project root, same as step 1:
        python src/collect_gh_segments.py --group topics --since 2026-10-05   # pilot
        python src/collect_gh_segments.py --group topics
        python src/collect_gh_segments.py --group languages
        python src/collect_gh_segments.py --only llm Python                   # selected segments
        python src/collect_gh_segments.py --sleep 2.1                         # delay between requests (sec)

The script is resumable: completed ``(week, metric, segment)`` keys are skipped
on restart, and incomplete ones are requested again. Segments are processed one
at a time so each finished segment is a complete series. Staged output is
written even if interrupted with Ctrl+C.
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

URL = "https://api.github.com/search/repositories"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
}
RAW = ROOT / "raw" / "gh_segments" / "counts.csv"
STAGED = ROOT / "staged" / "gh_segments.parquet"
SLEEP = 2.1                          # search limit is ~30 requests/min

# AI topics start in 2020 (almost nothing before); languages cover the whole history.
SEGMENT_SETS = {
    "topics": {
        "metric": "new_repos_topic",
        "qualifier": "topic:{}",
        "start": dt.date(2020, 1, 6),                 # a Monday
        "names": ["llm", "ai-agent", "chatgpt", "openai", "langchain", "rag", "mcp",
                  "machine-learning", "deep-learning"],   # last two are "classic ML" controls
    },
    "languages": {
        "metric": "new_repos_lang",
        "qualifier": "language:{}",
        "start": dt.date(2015, 1, 5),                 # a Monday
        "names": ["Python", "JavaScript", "TypeScript", "Java", "Go", "Rust",
                  "C++", "C#", "PHP", "Shell"],
    },
}
COLUMNS = ["week_start", "source", "metric", "segment", "value",
           "incomplete", "method", "fetched_at"]


def search_count(q, retries=6, sleep=SLEEP):
    """Execute a single GitHub repository search query with ``per_page=1``.

    Args:
        q: GitHub search query string.
        retries: Maximum number of attempts before raising an error.
        sleep: Seconds to pause after a successful request.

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
            time.sleep(sleep)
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


def count_range(d1, d2, extra, sleep=SLEEP):
    """Count repositories created within an inclusive date range matching ``extra``.

    If the API reports incomplete results, retries up to 3 times and then falls
    back to splitting the range into individual days and summing their counts.

    Args:
        d1: Inclusive start date.
        d2: Inclusive end date.
        extra: Additional GitHub search qualifiers.
        sleep: Seconds to pause after each successful Search API request.

    Returns:
        Tuple of ``(total_count, incomplete_flag, method)``, where ``method``
        is ``"week"``, ``"day"``, or ``"days"``.
    """
    q = f"created:{d1.isoformat()}..{d2.isoformat()} {extra}".strip()
    for _ in range(3):
        total, incomplete = search_count(q, sleep=sleep)
        if not incomplete:
            return total, False, "week" if d1 != d2 else "day"
        time.sleep(5)
    if d1 == d2:
        return total, True, "day"
    total, flag = 0, False
    d = d1
    while d <= d2:
        t, i, _ = count_range(d, d, extra, sleep=sleep)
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
        Set of ``(week_start, metric, segment)`` tuples.
    """
    if not os.path.exists(RAW):
        return set()
    df = pd.read_csv(RAW)
    df = df[~df["incomplete"]]
    return set(zip(df["week_start"], df["metric"], df["segment"]))


def stage():
    """Deduplicate raw rows (keeping the latest fetch) and write staged parquet."""
    if not os.path.exists(RAW):
        return
    df = pd.read_csv(RAW)
    df = (df.sort_values("fetched_at")
            .drop_duplicates(["week_start", "metric", "segment"], keep="last")
            .sort_values(["week_start", "metric", "segment"]))
    os.makedirs(os.path.dirname(STAGED), exist_ok=True)
    df[COLUMNS].to_parquet(STAGED, index=False)
    print(f"staged: {len(df)} rows -> {STAGED}, "
          f"incomplete: {int(df['incomplete'].sum())}")


def run(args):
    """Collect missing weekly counts for the selected segment groups.

    Args:
        args: Parsed CLI namespace from ``main()``.
    """
    done = load_done()
    last = last_full_week_start()
    groups = SEGMENT_SETS if args.group == "all" else {args.group: SEGMENT_SETS[args.group]}
    n = 0
    for gname, cfg in groups.items():
        start = cfg["start"]
        if args.since:
            start = max(start, monday_on_or_before(args.since))
        for name in cfg["names"]:
            if args.only and name not in args.only:
                continue
            extra = cfg["qualifier"].format(name)
            week = start
            while week <= last:
                key = (week.isoformat(), cfg["metric"], name)
                if key not in done:
                    total, incomplete, method = count_range(
                        week, week + dt.timedelta(days=6), extra, sleep=args.sleep)
                    row = pd.DataFrame([{
                        "week_start": week.isoformat(), "source": "gh_search_segments",
                        "metric": cfg["metric"], "segment": name, "value": total,
                        "incomplete": incomplete, "method": method,
                        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    }])
                    os.makedirs(os.path.dirname(RAW), exist_ok=True)
                    # append immediately so an interrupted run loses nothing
                    row.to_csv(RAW, mode="a", header=not os.path.exists(RAW), index=False)
                    n += 1
                    if n % 25 == 0:
                        print(f"[{gname}/{name}] {week}: {total}  (rows written: {n})")
                week += dt.timedelta(days=7)
            print(f"{gname}/{name}: done")


def main(argv=None):
    """Parse CLI arguments, collect segment counts, and always stage partial output.

    Args:
        argv: Optional list of CLI arguments. Defaults to ``sys.argv[1:]``.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", choices=["topics", "languages", "all"], default="all")
    ap.add_argument("--since", type=dt.date.fromisoformat, default=None,
                    help="first week to fetch (snapped back to a Monday); "
                         "never earlier than the group's own start")
    ap.add_argument("--only", nargs="+", help="only these segment names")
    ap.add_argument("--sleep", type=float, default=SLEEP,
                    help=f"seconds to sleep between search requests (default {SLEEP})")
    args = ap.parse_args(argv)
    try:
        run(args)
    finally:
        stage()          # also on Ctrl+C or an error, so partial results are usable


if __name__ == "__main__":
    main()
