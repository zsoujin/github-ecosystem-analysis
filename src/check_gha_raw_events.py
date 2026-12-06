"""Diagnostic check for ``CreateEvent`` ``ref_type`` counts in raw GH Archive files."""
import gzip, json, collections, requests

for url in ["https://data.gharchive.org/2025-06-15-12.json.gz",
            "https://data.gharchive.org/2026-01-15-12.json.gz"]:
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