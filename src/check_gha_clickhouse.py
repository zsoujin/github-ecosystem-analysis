"""Diagnostic check for ``CreateEvent`` ``ref_type`` values on ClickHouse playground."""
import requests


def q(sql):
    """Run a ClickHouse playground query and print status and truncated output.

    Args:
        sql: ClickHouse SQL query string.
    """
    r = requests.post("https://play.clickhouse.com/", params={"user": "play"},
                      data=sql.encode(), timeout=600)
    print(r.status_code); print(r.text[:1500]); print("-" * 40)

# 1) which ref_type values exist, in a recent week and in an old one
for a, b in [("2026-10-05", "2026-10-12"), ("2022-10-03", "2022-10-10")]:
    q(f"""SELECT ref_type, count() AS n FROM github_events
          WHERE event_type = 'CreateEvent'
            AND created_at >= '{a}' AND created_at < '{b}'
          GROUP BY ref_type FORMAT TSV""")

# 2) how the enum columns are defined
q("""SELECT name, type FROM system.columns
     WHERE table = 'github_events' AND name IN ('event_type', 'ref_type')
     FORMAT TSV""")