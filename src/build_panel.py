"""Step 4: Merge all staged sources into one weekly panel.

Inputs (relative to project root):
    - ``staged/*.parquet``: long format (``week_start | source | metric | segment | value | ...``).
    - ``data/events.csv``: ``date,label,category`` reference events.

Outputs (under ``data/``):
    - ``data/panel.parquet``: long format, every row kept, with ``valid`` and ``note`` columns.
    - ``data/panel_wide.parquet``: one row per week, only valid rows, plus derived columns.
    - ``data/panel_wide.csv``: same as ``data/panel_wide.parquet``, for quick viewing.

Usage:
    python src/build_panel.py
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent      # the folder above src/
STAGED = ROOT / "staged"
DATA = ROOT / "data"
EVENTS = DATA / "events.csv"
OUT_LONG = DATA / "panel.parquet"
OUT_WIDE = DATA / "panel_wide.parquet"
OUT_WIDE_CSV = DATA / "panel_wide.csv"

# Quality rules, based on the checks done in steps 1-3.
# The GH Archive feed is distorted from this week on: the GH Archive / Search ratio is a stable
# ~1.26 through 2025-05-12, then falls (1.13 on 05-19, 0.83 on 05-26); events vanish in Oct 2025.
GHA_VALID_BEFORE = pd.Timestamp("2025-05-19")
# Metrics kept in the long panel but excluded from the wide one.
UNRELIABLE = {
    "new_repos_nonempty": "size:>0 does not mean non-empty; search index size is stale after Jul 2026",
    "new_users_with_repos": "depends on the search index; not validated",
}
MAIN_SERIES = ["new_repos", "new_users"]
SPIKE_RATIO = 1.25        # flag a week if it is 25% above the rolling median
KEY = ["week_start", "metric", "segment"]


def load_staged():
    """Load and concatenate all staged parquet files.

    Returns:
        Combined DataFrame with normalized ``week_start`` and ``incomplete`` columns.

    Raises:
        SystemExit: If no parquet files are found in ``STAGED``.
    """
    frames = []
    for path in sorted(STAGED.glob("*.parquet")):
        df = pd.read_parquet(path)
        df["staged_file"] = path.name
        frames.append(df)
    if not frames:
        raise SystemExit(f"No parquet files found in {STAGED}")
    df = pd.concat(frames, ignore_index=True)
    df["week_start"] = pd.to_datetime(df["week_start"])
    df["incomplete"] = df["incomplete"].fillna(False).astype(bool)
    return df


def add_validity(df):
    """Annotate rows with ``valid`` and ``note`` data-quality flags.

    Args:
        df: Combined long-format DataFrame from ``load_staged()``.

    Returns:
        DataFrame with ``valid`` and ``note`` columns populated.
    """
    df["valid"] = True
    df["note"] = ""

    bad = df["metric"].isin(UNRELIABLE)
    df.loc[bad, "valid"] = False
    df.loc[bad, "note"] = df.loc[bad, "metric"].map(UNRELIABLE)

    late = (df["source"] == "gh_archive") & (df["week_start"] >= GHA_VALID_BEFORE)
    df.loc[late, "valid"] = False
    df.loc[late, "note"] = "GH Archive feed distorted from 2025-05"

    inc = df["incomplete"]
    df.loc[inc, "valid"] = False
    df.loc[inc & (df["note"] == ""), "note"] = "incomplete search result"
    return df


def check(df):
    """Validate week alignment and primary-key uniqueness.

    Args:
        df: Long-format panel DataFrame.

    Raises:
        SystemExit: If any ``week_start`` is not a Monday or duplicate keys exist.
    """
    problems = []
    n_not_monday = int((df["week_start"].dt.day_of_week != 0).sum())
    if n_not_monday:
        problems.append(f"{n_not_monday} rows with week_start not on Monday")
    n_dup = int(df.duplicated(KEY).sum())
    if n_dup:
        problems.append(f"{n_dup} duplicates on {KEY} (same metric names across sources?)")
    if problems:
        raise SystemExit("Data errors: " + "; ".join(problems))


def make_wide(df):
    """Pivot valid rows into a weekly wide table with derived columns and event labels.

    Args:
        df: Long-format panel DataFrame with ``valid`` flags.

    Returns:
        Wide DataFrame indexed by ``week_start``.
    """
    v = df[df["valid"]].copy()
    v["col"] = v["metric"].where(v["segment"] == "all", v["metric"] + ":" + v["segment"])
    wide = v.pivot(index="week_start", columns="col", values="value").sort_index()

    if set(MAIN_SERIES) <= set(wide.columns):
        wide["repos_per_new_user"] = wide["new_repos"] / wide["new_users"]

    # flag unusually high weeks against a centered rolling median (robust to trend)
    for c in MAIN_SERIES:
        if c in wide.columns:
            med = wide[c].rolling(9, center=True, min_periods=5).median()
            wide[f"flag_high_{c}"] = (wide[c] / med) > SPIKE_RATIO

    # attach event labels to the week they fall into
    if EVENTS.exists():
        ev = pd.read_csv(EVENTS, parse_dates=["date"])
        ev["week_start"] = ev["date"] - pd.to_timedelta(ev["date"].dt.day_of_week, unit="D")
        labels = ev.groupby("week_start")["label"].agg("; ".join)
        wide["events"] = labels.reindex(wide.index)
    else:
        print(f"Warning: {EVENTS} not found, events column omitted")
    return wide


def report(df, wide):
    """Print coverage summary, missing weeks, and flagged spike counts.

    Args:
        df: Long-format panel DataFrame.
        wide: Wide-format panel DataFrame.
    """
    cov = (df.groupby(["source", "metric", "segment"])
             .agg(first=("week_start", "min"), last=("week_start", "max"),
                  weeks=("week_start", "nunique"), valid_weeks=("valid", "sum")))
    print(cov.to_string())
    for c in MAIN_SERIES:
        if c in wide.columns:
            expected = pd.date_range(wide[c].dropna().index.min(),
                                     wide[c].dropna().index.max(), freq="W-MON")
            missing = expected.difference(wide[c].dropna().index)
            print(f"{c}: missing weeks: {len(missing)}"
                  + (f" ({', '.join(d.strftime('%Y-%m-%d') for d in missing[:5])}...)"
                     if len(missing) else ""))
            flagged = wide.index[wide[f"flag_high_{c}"].fillna(False)]
            print(f"{c}: weeks with suspiciously high values: {len(flagged)}")


def main():
    """Build and save long and wide panel datasets and print a summary report."""
    DATA.mkdir(parents=True, exist_ok=True)
    df = add_validity(load_staged())
    check(df)
    wide = make_wide(df)
    df.sort_values(KEY).to_parquet(OUT_LONG, index=False)
    wide.to_parquet(OUT_WIDE)
    wide.to_csv(OUT_WIDE_CSV)
    report(df, wide)
    print(f"\nlong: {len(df)} rows -> {OUT_LONG}\nwide: {wide.shape} -> {OUT_WIDE}")


if __name__ == "__main__":
    main()