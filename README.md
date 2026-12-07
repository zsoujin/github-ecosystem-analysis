# github-ecosystem-analysis

Weekly analysis of GitHub repository creation, account growth, and early repository activity (2015–present).

## Setup

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set `GITHUB_TOKEN` (required for GitHub Search / REST API scripts).

## Pipeline

1. **GitHub Search (repos):** `python src/collect_gh_search.py` -> `raw/gh_search/counts.csv`, `staged/gh_search.parquet`
2. **GH Archive (ClickHouse playground):** `python src/collect_gh_archive.py` -> `raw/gh_archive/counts.csv`, `staged/gh_archive.parquet`
3. **Sample check (`size:0` vs commits):** `python src/check_size_sample.py` -> `raw/sample/repo_checks.csv`
4. **GitHub Search (users):** `python src/collect_gh_users.py` -> `raw/gh_users/counts.csv`, `staged/gh_users.parquet`
5. **Build panel:** `python src/build_panel.py` -> `panel.parquet`, `panel_wide.parquet`, `panel_wide.csv`
6. **GitHub Search (topics & languages):** `python src/collect_gh_segments.py` -> `raw/gh_segments/counts.csv`, `staged/gh_segments.parquet`

Diagnostic ClickHouse / raw hourly GH Archive checks live in `src/check_gha_clickhouse.py` and `src/check_gha_raw_events.py`.

## Layout

- `src/` — data collection, validation, and panel-building scripts
- `data/events.csv` — reference timeline milestones (tracked in Git)
- `notebooks/` — exploratory analysis notebooks and plots
- `raw/`, `staged/`, `panel*.parquet`, `panel_wide.csv` — generated datasets (gitignored)
