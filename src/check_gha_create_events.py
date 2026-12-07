"""Diagnostic checks confirming GH Archive CreateEvent drop-off in late 2025.

Verifies on both the ClickHouse playground and raw hourly GH Archive JSON.GZ
files that ``CreateEvent(ref_type='repository')`` disappears in October 2025.

Usage:
    python src/check_gha_create_events.py
    python src/check_gha_create_events.py --only clickhouse
    python src/check_gha_create_events.py --only raw
"""
import argparse
import collections
import gzip
import json

import requests


def query_clickhouse(sql):
    """Run a ClickHouse playground query and print status and truncated output.

    Args:
        sql: ClickHouse SQL query string.
    """
    r = requests.post("https://play.clickhouse.com/", params={"user": "play"},
                      data=sql.encode(), timeout=600)
    print(r.status_code)
    print(r.text[:1500])
    print("-" * 40)


def check_clickhouse():
    """Check ``CreateEvent`` ``ref_type`` counts and enum schema on ClickHouse."""
    for a, b in [("2026-10-05", "2026-10-12"), ("2022-10-03", "2022-10-10")]:
        query_clickhouse(f"""SELECT ref_type, count() AS n FROM github_events
            WHERE event_type = 'CreateEvent'
              AND created_at >= '{a}' AND created_at < '{b}'
            GROUP BY ref_type FORMAT TSV""")

    query_clickhouse("""SELECT name, type FROM system.columns
        WHERE table = 'github_events' AND name IN ('event_type', 'ref_type')
        FORMAT TSV""")


def check_raw_hourly():
    """Count ``CreateEvent`` ``ref_type`` values in raw hourly GH Archive files."""
    urls = [
        "https://data.gharchive.org/2025-06-15-12.json.gz",
        "https://data.gharchive.org/2026-01-15-12.json.gz",
    ]
    for url in urls:
        cnt = collections.Counter()
        with requests.get(url, stream=True, timeout=600) as r:
            r.raise_for_status()
            with gzip.GzipFile(fileobj=r.raw) as f:
                for line in f:
                    if b'"CreateEvent"' in line:        # cheap pre-filter
                        e = json.loads(line)
                        if e["type"] == "CreateEvent":
                            cnt[e["payload"].get("ref_type")] += 1
        print(url, dict(cnt))


def main(argv=None):
    """Parse CLI arguments and run the requested GH Archive diagnostic checks.

    Args:
        argv: Optional list of CLI arguments. Defaults to ``sys.argv[1:]``.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["clickhouse", "raw", "all"], default="all")
    args = ap.parse_args(argv)
    if args.only in ("clickhouse", "all"):
        check_clickhouse()
    if args.only in ("raw", "all"):
        check_raw_hourly()


if __name__ == "__main__":
    main()
