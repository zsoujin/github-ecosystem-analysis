"""Step 1: Weekly counts of new repositories via the GitHub Search API.

Project layout:
    project/
        .env                     <- GITHUB_TOKEN=ghp_...
        src/collect_gh_search.py
        raw/, staged/            <- created automatically in the project root

Usage:
    pip install -r requirements.txt
    python src/collect_gh_search.py

The script is resumable: completed weeks are skipped on restart, and weeks
flagged with ``incomplete_results`` are requested again.
"""
import os
import time
import datetime as dt
from pathlib import Path

import requests
import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent # the folder above src/
load_dotenv(ROOT / ".env")
TOKEN = os.getenv("GITHUB_TOKEN")
if not TOKEN:
    raise SystemExit(f"GITHUB_TOKEN is not set. Check file {ROOT / '.env'}")

URL = "https://api.github.com/search/repositories"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
}
START = dt.date(2015, 1, 5) # a Monday
RAW = ROOT / "raw" / "gh_search" / "counts.csv"
STAGED = ROOT / "staged" / "gh_search.parquet"
SLEEP = 2.1 # search limit is ~30 requests/min

# metric -> extra query qualifier (forks are excluded by default in search)
METRICS = {
    "new_repos": "",
    "new_repos_nonempty": "size:>0",
}
# segment -> extra query qualifier (languages and AI topics get added here later)
SEGMENTS = {
    "all": "",
}
COLUMNS = ["week_start", "source", "metric", "segment", "value",
           "incomplete", "method", "fetched_at"]


def search_count(q, retries=6):
    """Execute a single GitHub repository search query with ``per_page=1``.

    Args:
        q: GitHub search query string.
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
    """Count repositories created within an inclusive date range.

    If the API reports incomplete results, retries up to 3 times and then falls
    back to splitting the range into individual days and summing their counts.

    Args:
        d1: Inclusive start date.
        d2: Inclusive end date.
        extra: Additional GitHub search qualifiers.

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


def last_full_week_start(today=None):
    """Return the Monday of the most recent fully completed week.

    Args:
        today: Reference date. Defaults to ``datetime.date.today()``.

    Returns:
        Monday date of the last completed week.
    """
    today = today or dt.date.today()
    this_monday = today - dt.timedelta(days=today.weekday())
    return this_monday - dt.timedelta(days=7)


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
    df = pd.read_csv(RAW)
    df = (df.sort_values("fetched_at")
            .drop_duplicates(["week_start", "metric", "segment"], keep="last")
            .sort_values(["week_start", "metric", "segment"]))
    os.makedirs(os.path.dirname(STAGED), exist_ok=True)
    df[COLUMNS].to_parquet(STAGED, index=False)
    print(f"staged: {len(df)} rows -> {STAGED}, "
          f"incomplete: {int(df['incomplete'].sum())}")


def main():
    """Collect missing weekly repository counts and update the staged dataset."""
    os.makedirs(os.path.dirname(RAW), exist_ok=True)
    done = load_done()
    last = last_full_week_start()
    week, n = START, 0
    while week <= last:
        end = week + dt.timedelta(days=6)
        for metric, m_extra in METRICS.items():
            for seg, s_extra in SEGMENTS.items():
                key = (week.isoformat(), metric, seg)
                if key in done:
                    continue
                extra = f"{m_extra} {s_extra}".strip()
                total, incomplete, method = count_range(week, end, extra)
                row = pd.DataFrame([{
                    "week_start": week.isoformat(), "source": "gh_search",
                    "metric": metric, "segment": seg, "value": total,
                    "incomplete": incomplete, "method": method,
                    "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                }])
                # append immediately so an interrupted run loses nothing
                row.to_csv(RAW, mode="a", header=not os.path.exists(RAW), index=False)
                n += 1
                if n % 20 == 0:
                    print(f"[{week}] {metric}/{seg}: {total}  (requests-rows: {n})")
        week += dt.timedelta(days=7)
    stage()


if __name__ == "__main__":
    main()