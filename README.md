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
5. **GitHub Search (topics & languages):** `python src/collect_gh_segments.py` -> `raw/gh_segments/counts.csv`, `staged/gh_segments.parquet`
6. **Build panel:** `python src/build_panel.py` -> `data/panel.parquet`, `data/panel_wide.parquet`, `data/panel_wide.csv`

Diagnostic ClickHouse / raw hourly GH Archive checks live in `src/check_gha_create_events.py`.

## Layout

- `src/` — data collection, validation, and panel-building scripts
- `data/` — final tracked datasets (`panel.parquet`, `panel_wide.parquet`, `panel_wide.csv`) and `events.csv`
- `notebooks/` — end-to-end EDA (`notebooks/eda.ipynb`), validation notebooks, and plots
- `paper/` — academic working paper ([PDF](paper/github_ecosystem_2015_2026.pdf)), Typst source (`paper/main.typ`), and figure generator (`paper/make_figures.py`)
- `raw/`, `staged/` — intermediate collected data (gitignored)

## Data Dictionary

All time-series tables are aggregated weekly (`W-MON`, UTC), where `week_start` is the Monday starting each 7-day window (`2015-01-05` onward; `2020-01-06` onward for topics).

### `data/panel.parquet` (long format)

| Column | Type | Description |
| --- | --- | --- |
| `week_start` | `datetime64` | Monday UTC start date of the week |
| `source` | `str` | Source collector (`gh_search`, `gh_archive`, `gh_search_users`, `gh_search_segments`) |
| `metric` | `str` | Metric name (e.g., `new_repos`, `new_users`, `gha_new_repos`, `new_repos_lang`, `new_repos_topic`) |
| `segment` | `str` | Slice within metric (`all`, language name, or topic slug) |
| `value` | `int64` | Weekly count |
| `incomplete` | `bool` | Whether GitHub Search API returned `incomplete_results=true` |
| `method` | `str` | Collection granularity/query method (`week`, `day`, `days`, `clickhouse_repos`, `clickhouse_actors`) |
| `fetched_at` | `str` | UTC ISO-8601 timestamp when the row was collected |
| `staged_file` | `str` | Originating file under `staged/` |
| `valid` | `bool` | Data-quality flag used to filter into `panel_wide` |
| `note` | `str` | Reason if `valid=False` |

### `data/panel_wide.parquet` / `data/panel_wide.csv` (wide format, `valid=True` only)

Indexed by `week_start` (`W-MON`, UTC):

- `new_repos`: weekly public non-fork repositories created (GitHub Search API).
- `new_users`: weekly `type:user` accounts created (GitHub Search Users API).
- `repos_per_new_user`: `new_repos / new_users`.
- `gha_new_repos`, `gha_new_repos_pushed_7d`, `gha_active_pushers`: GH Archive weekly counts (valid before `2025-05-19`).
- `new_repos_lang:<Language>`: weekly new repositories by primary detected language (10 languages).
- `new_repos_topic:<topic>`: weekly new repositories tagged with a given topic (9 AI/ML topics, from `2020-01-06`).
- `flag_high_new_repos`, `flag_high_new_users`: `True` when a week exceeds `1.25x` its 9-week centered rolling median.
- `events`: semicolon-separated reference milestone labels from `data/events.csv`.

## Methodology & Known Limitations

- **GH Archive cutoff (`2025-05-19`):** `gha_new_repos / new_repos` stays stable (~1.26) through `2025-05-12`, drops afterward (`1.13` on `2025-05-19`, `0.83` on `2025-05-26`), and repository `CreateEvent` entries disappear from GH Archive in October 2025. GH Archive rows from `2025-05-19` onward are marked `valid=False` in `panel.parquet` and excluded from `panel_wide`.
- **`size:>0` and `repos:>0` Search qualifiers:** `raw/sample/repo_checks.csv` (1,072 sampled repositories checked against the REST commits endpoint) shows that Search `size:0` does not reliably mean empty and that the Search index `size` field becomes stale for repositories created after July 2026. Both `new_repos_nonempty` and `new_users_with_repos` are kept in `panel.parquet` with `valid=False`.
- **Survival & metadata age bias:** GitHub Search API counts reflect *currently visible* public, non-deleted repositories and current metadata (`language`, `topic`) at `fetched_at`. Older weeks have had more time to accumulate topics; recently created repositories may not yet have a detected language or owner-added topics.
- **Topic counts are non-additive:** a repository can carry multiple topics, so `new_repos_topic:*` columns must not be summed across topics.

## License

- **Code:** [MIT License](LICENSE)
- **Generated datasets & documentation:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (sourced from public GitHub API and GH Archive records).

