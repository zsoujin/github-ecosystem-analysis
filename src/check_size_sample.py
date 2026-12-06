"""Step 2b: Verify whether the Search API ``size:0`` qualifier means empty repo.

For selected weeks, this script samples repositories labeled ``size:0`` (and
``size:>0`` as a control group) by the GitHub Search index, then queries the
REST API to check whether each repository actually has commits. It reports the
share of truly empty repositories per group and adjusts the weekly non-empty
share from step 1 accordingly.

Usage:
    Token is read from ``.env`` in the project root, same as step 1:
        python src/check_size_sample.py                   # default weeks, 150 repos per group
        python src/check_size_sample.py --n 50            # quick pilot
        python src/check_size_sample.py --summary-only    # print summary only

The script is resumable: every checked repository is appended immediately to
``raw/sample/repo_checks.csv``, and restarting only tops up groups below
``--n``. Sampling is quasi-random (random one-minute windows inside the week,
a few repositories per window) and is reproducible only via the saved CSV.
"""
import argparse
import datetime as dt
import math
import os
import random
import re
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

API = "https://api.github.com"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
}
OUT = ROOT / "raw" / "sample" / "repo_checks.csv"
SEARCH_STAGED = ROOT / "staged" / "gh_search.parquet"
SEARCH_SLEEP = 2.1                       # search limit is ~30 requests/min

# group name -> search qualifier
GROUPS = {"size0": "size:0", "size_pos": "size:>0"}
# a week with a very low non-empty share, and two "normal" control weeks
DEFAULT_WEEKS = ["2026-09-21", "2026-05-04", "2025-09-22"]
PER_WINDOW = 5                           # repos taken from each random minute
COLUMNS = ["week", "group", "id", "full_name", "search_size", "search_created_at",
           "repo_status", "api_size", "commits_status", "commits",
           "created_at", "pushed_at", "owner_type", "stars", "language", "checked_at"]


def api_get(url, params=None, retries=5):
    """Perform a GitHub API GET request with rate-limit and network retries.

    Args:
        url: Request URL.
        params: Optional query parameters dictionary.
        retries: Maximum number of attempts before raising an error.

    Returns:
        ``requests.Response`` object for the completed request.

    Raises:
        RuntimeError: If all retry attempts fail.
    """
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, params=params, timeout=30)
        except requests.RequestException as e:
            wait = 5 * (attempt + 1)
            print(f"Network error: {e}. Retrying in {wait} sec...")
            time.sleep(wait)
            continue
        if r.status_code in (403, 429):
            # 403 is also used for blocked repos, so wait only on real rate limits
            if (r.headers.get("Retry-After")
                    or r.headers.get("X-RateLimit-Remaining") == "0"
                    or "rate limit" in r.text.lower()):
                if r.headers.get("Retry-After"):
                    wait = int(r.headers["Retry-After"]) + 2
                elif r.headers.get("X-RateLimit-Reset"):
                    wait = max(int(r.headers["X-RateLimit-Reset"]) - int(time.time()) + 2, 10)
                else:
                    wait = 60
                print(f"API rate limit. Waiting {wait} sec...")
                time.sleep(wait)
                continue
        return r
    raise RuntimeError(f"Failed to execute request: {url}")


def search_window(extra, t0, per_page=PER_WINDOW):
    """Fetch repositories created within one minute starting at ``t0``.

    Args:
        extra: Additional search qualifier (e.g., ``size:0`` or ``size:>0``).
        t0: UTC start timestamp of the one-minute window.
        per_page: Maximum number of items to return from the window.

    Returns:
        List of repository dictionaries from the search response.
    """
    t1 = t0 + dt.timedelta(seconds=59)
    q = f"created:{t0:%Y-%m-%dT%H:%M:%SZ}..{t1:%Y-%m-%dT%H:%M:%SZ} {extra}"
    r = api_get(f"{API}/search/repositories", {"q": q, "per_page": per_page})
    time.sleep(SEARCH_SLEEP)
    if r.status_code != 200:
        print(f"Search returned {r.status_code}: {r.text[:150]}")
        return []
    return r.json().get("items", [])


def check_repo(full_name):
    """Inspect a repository's current metadata and commit count via REST API.

    Args:
        full_name: Repository ``owner/name`` slug.

    Returns:
        Dictionary with HTTP statuses, repository metadata, and commit count.
    """
    out = {}
    r = api_get(f"{API}/repos/{full_name}")
    out["repo_status"] = r.status_code
    if r.status_code != 200:          # 404 = deleted/renamed, 451 = blocked, ...
        return out
    j = r.json()
    out.update(api_size=j.get("size"), created_at=j.get("created_at"),
               pushed_at=j.get("pushed_at"), stars=j.get("stargazers_count"),
               language=j.get("language"),
               owner_type=(j.get("owner") or {}).get("type"))
    c = api_get(f"{API}/repos/{full_name}/commits", {"per_page": 1})
    out["commits_status"] = c.status_code
    if c.status_code == 409:          # "Git Repository is empty."
        out["commits"] = 0
    elif c.status_code == 200:
        # with per_page=1 the page number of rel="last" equals the commit count
        m = re.search(r'page=(\d+)>; rel="last"', c.headers.get("Link", ""))
        out["commits"] = int(m.group(1)) if m else len(c.json())
    return out


def load_existing():
    """Load previously checked repository records from disk.

    Returns:
        DataFrame with ``COLUMNS`` schema (empty if the CSV does not exist).
    """
    if os.path.exists(OUT):
        return pd.read_csv(OUT)
    return pd.DataFrame(columns=COLUMNS)


def append_row(row):
    """Append a single checked repository record to ``OUT``.

    Args:
        row: Dictionary mapping ``COLUMNS`` keys to checked values.
    """
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df = pd.DataFrame([row], columns=COLUMNS)
    df.to_csv(OUT, mode="a", header=not os.path.exists(OUT), index=False)


def sample_group(week, group, n, existing, rng):
    """Top up one ``(week, group)`` cell to ``n`` checked repositories.

    Args:
        week: ISO date string (Monday) identifying the week.
        group: Group key from ``GROUPS`` (e.g., ``"size0"`` or ``"size_pos"``).
        n: Target sample size for this ``(week, group)`` cell.
        existing: DataFrame of previously checked repositories.
        rng: ``random.Random`` instance for selecting one-minute windows.
    """
    mask = (existing["week"] == week) & (existing["group"] == group)
    have = int(mask.sum())
    seen = set(existing["id"].astype("int64"))
    start = dt.datetime.fromisoformat(week).replace(tzinfo=dt.timezone.utc)
    attempts = 0
    while have < n and attempts < 6 * n:
        attempts += 1
        t0 = start + dt.timedelta(minutes=rng.randrange(7 * 24 * 60))
        for item in search_window(GROUPS[group], t0):
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            row = dict.fromkeys(COLUMNS)
            row.update(week=week, group=group, id=item["id"],
                       full_name=item["full_name"], search_size=item.get("size"),
                       search_created_at=item.get("created_at"))
            row.update(check_repo(item["full_name"]))
            row["checked_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            append_row(row)
            have += 1
            if have >= n:
                break
        if attempts % 10 == 0:
            print(f"  {week} {group}: {have}/{n}")
    print(f"{week} {group}: {have}/{n} done")


def summarize():
    """Print share of truly empty repos per ``(week, group)`` and adjusted share."""
    df = pd.read_csv(OUT)
    rows = []
    for (week, group), d in df.groupby(["week", "group"]):
        avail = d[(d["repo_status"] == 200) & d["commits"].notna()]
        n = len(avail)
        p = (avail["commits"] == 0).mean() if n else float("nan")
        rows.append({
            "week": week, "group": group, "sampled": len(d), "checked": n,
            "unavailable": 1 - n / len(d),        # deleted, blocked or failed checks
            "empty": p,
            "ci95": 1.96 * math.sqrt(p * (1 - p) / n) if n else float("nan"),
            "median_commits": avail["commits"].median(),
            "api_size0": (avail["api_size"] == 0).mean(),
            "search_vs_api_size_differ": (avail["search_size"] != avail["api_size"]).mean(),
        })
    res = pd.DataFrame(rows)
    print(res.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    if not os.path.exists(SEARCH_STAGED):
        return
    s = pd.read_parquet(SEARCH_STAGED).pivot(
        index="week_start", columns="metric", values="value")
    print("\nWeekly non-empty share: by size:>0 (step 1) -> adjusted by sample")
    for week, d in res.groupby("week"):
        e = d.set_index("group")["empty"]
        if {"size0", "size_pos"} <= set(e.index) and week in s.index:
            n_all = s.loc[week, "new_repos"]
            n_pos = s.loc[week, "new_repos_nonempty"]
            n_zero = n_all - n_pos
            adj = (n_pos * (1 - e["size_pos"]) + n_zero * (1 - e["size0"])) / n_all
            print(f"{week}: {n_pos / n_all:.3f} -> {adj:.3f}")


def main():
    """Parse CLI arguments, run sampling if requested, and print the summary."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", nargs="+", default=DEFAULT_WEEKS,
                    help="week start dates (Mondays), e.g. 2026-09-21")
    ap.add_argument("--n", type=int, default=150, help="repos per (week, group)")
    ap.add_argument("--summary-only", action="store_true")
    args = ap.parse_args()

    if not args.summary_only:
        rng = random.Random()
        for week in args.weeks:
            for group in GROUPS:
                sample_group(week, group, args.n, load_existing(), rng)
    if os.path.exists(OUT):
        summarize()


if __name__ == "__main__":
    main()
