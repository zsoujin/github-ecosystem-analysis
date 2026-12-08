#set document(
  title: "Twelve Years of GitHub Creation (2015–2026): Account-Driven Expansion, Source Integrity Audits, and Language Reallocation in the Generative AI Era",
  author: "Akniyet Manas",
  date: datetime(year: 2026, month: 12, day: 8),
)

#set page(
  paper: "a4",
  margin: (x: 2.0cm, y: 1.9cm),
  numbering: "1",
  header: context {
    if counter(page).get().first() > 1 [
      #set text(size: 8.5pt, fill: luma(110))
      #grid(
        columns: (1fr, auto),
        [Working Paper — GitHub Ecosystem Analysis (2015–2026)],
        [December 2026],
      )
      #v(-6pt)
      #line(length: 100%, stroke: 0.4pt + luma(180))
    ]
  },
)

#set text(
  font: "Libertinus Serif",
  size: 10.5pt,
  lang: "en",
)
#set par(justify: true, leading: 0.62em, spacing: 0.85em)
#set heading(numbering: "1.1")
#show heading: it => {
  set text(weight: "bold")
  if it.level == 1 {
    v(0.8em, weak: true)
    block(text(size: 12.5pt, it))
    v(0.3em, weak: true)
  } else {
    v(0.6em, weak: true)
    block(text(size: 11pt, it))
    v(0.2em, weak: true)
  }
}
#show raw: set text(font: "DejaVu Sans Mono", size: 8.5pt)
#show figure.caption: set text(size: 9pt, fill: luma(60))

#show table: set par(justify: false)

// Booktabs-style helper
#let booktable(columns: (), align: auto, ..args) = {
  set text(size: 8.6pt)
  table(
    columns: columns,
    align: align,
    stroke: none,
    inset: (x: 5pt, y: 3.5pt),
    table.hline(stroke: 1.0pt + black),
    ..args,
    table.hline(stroke: 1.0pt + black),
  )
}

// Title Block
#align(center)[
  #text(size: 9pt, tracking: 0.08em, fill: luma(90))[WORKING PAPER · EMPIRICAL SOFTWARE ENGINEERING & ECOSYSTEM MEASUREMENT]
  #v(6pt)
  #text(size: 16.5pt, weight: "bold")[
    Twelve Years of GitHub Creation (2015–2026): Account-Driven Expansion, Source Integrity Audits, and Language Reallocation in the Generative AI Era
  ]
  #v(10pt)
  #text(size: 11pt)[Akniyet Manas] \
  #text(size: 9pt, fill: luma(90))[Independent Research · December 8, 2026]
]

#v(8pt)
#line(length: 100%, stroke: 0.6pt + luma(140))
#v(4pt)
#block(inset: (x: 10pt, y: 4pt))[
  #text(weight: "bold", size: 9.5pt)[Abstract.]
  #text(size: 9.5pt)[
    We construct and validate a 622-week longitudinal panel of public GitHub ecosystem activity spanning January 5, 2015 through November 30, 2026, combining the GitHub Search API (repositories, user accounts, top-10 programming languages, and 9 AI/ML topics) with GH Archive event streams and a direct REST API commit audit ($n = 1,072$ sampled repositories). Our empirical findings establish three results. First, public repository creation accelerated sharply—from 43.39 million in 2024 to 57.88 million in 2025 and 91.30 million over the first 48 weeks of 2026—yet this expansion is primarily extensive rather than intensive: between `2024-09–2025-08` and `2025-10–2026-09`, weekly new repositories grew $1.67 times$ (`0.99M` to `1.65M`) while newly registered accounts grew $1.96 times$ (`0.62M` to `1.22M`), reducing mean repositories per new account from $1.59$ to $1.35$. Second, multi-source auditing uncovers two major measurement artifacts: GH Archive `CreateEvent` coverage degrades abruptly starting May 19, 2025, and the Search API `size:>0` qualifier collapses from $84.9%$ in July 2026 to $33.7%$ in September 2026 due to index staleness; commit-level REST verification demonstrates that 90.4%–93.7% of newly created repositories in late 2026 actually contain commits, alongside an isolated spike on September 21, 2026 (`2.79M` repositories) marked by exact 500-commit automated repositories. Third, an interrupted time series specification with Newey-West HAC standard errors (12 lags) and pre-period placebo checks shows that, relative to 2019–2022 trends, only Python ($+2.08$ pp/year, $p < 0.001$) and TypeScript ($+1.36$ pp/year, $p < 0.001$) exhibit robust post-ChatGPT slope acceleration exceeding all placebo breaks, whereas explicit AI topics (`ai-agent` $24.2 times$, `mcp` $11.7 times$, `llm` $6.6 times$) remain under $1%$ of total creation volume.
  ]
  #v(4pt)
  #text(size: 9pt)[*Keywords:* GitHub ecosystem, software repository mining, data quality auditing, interrupted time series, generative AI, programming language dynamics.]
]
#line(length: 100%, stroke: 0.6pt + luma(140))
#v(6pt)

= Introduction

Longitudinal measurement of public software ecosystems provides essential evidence on developer entry, tooling adoption, and shifts in programming language ecosystems. Since late 2022, the rapid adoption of large language model (LLM) assistants—including GitHub Copilot, ChatGPT, GPT-4, and agentic coding environments—has prompted widespread claims that AI coding tools are fundamentally altering both the volume of software creation and the composition of programming languages. Measuring those shifts rigorously requires separating genuine ecosystem dynamics from platform growth, metadata lag, and upstream telemetry failures.

Platform-level summaries such as GitHub's annual Octoverse reports @octoverse2024 @octoverse2025 document headline milestones—such as Python overtaking JavaScript in 2024, TypeScript reaching \#1 in 2025, and developer counts expanding past 180 million—but do not expose continuous, weekly, machine-readable series audited across independent collection channels. Conversely, raw event streams such as GH Archive @gharchive and query-based endpoints such as the GitHub Search API @githubsearch each exhibit distinct failure modes that can severely distort naive time-series inference if left unchecked.

This working paper makes three contributions:
1. *Audited 12-year weekly panel.* We assemble a unified, reproducible weekly panel (`data/panel.parquet` and `data/panel_wide.parquet`) covering 622 consecutive weeks (`2015-01-05` to `2026-11-30`, Monday UTC) across repository creation, user registration, early 7-day push survival, top-10 programming languages, and 9 AI and control topics.
2. *Cross-source validation and measurement forensics.* We document two severe data-quality breaks that invalidate naive single-source pipelines: (a) an abrupt degradation and subsequent disappearance of repository `CreateEvent` records in GH Archive beginning in May 2025, and (b) stale `size` indexing in the GitHub Search API after July 2026. Using a 1,072-repository REST API commit sample, we reconstruct true non-empty creation rates and isolate an automated 500-commit spike on `2026-09-21`.
3. *Quasi-experimental language reallocation analysis.* Using segmented linear regressions with Newey-West heteroskedasticity- and autocorrelation-consistent (HAC) standard errors @neweywest1987 and pre-period placebo tests @bernal2017, we quantify which language shifts represent statistically robust trend breaks after the November 2022 ChatGPT release.

= Data Construction and Quality Audit

== Multi-Source Collection Pipeline

All series are aligned to Monday-starting UTC weeks (`W-MON`) from `2015-01-05` through `2026-11-30` (622 weeks; topic series start `2020-01-06`, 361 weeks). Four primary collectors populate staged Parquet tables that are merged by `src/build_panel.py`:

- *GitHub Search Repositories (`new_repos`, `new_repos_nonempty`):* Weekly queries to `/search/repositories` with `per_page=1` capturing `total_count` for `created:YYYY-MM-DD..YYYY-MM-DD` (excluding forks by default). Whenever `incomplete_results=true` persists after three retries, the script splits the week into seven single-day queries and sums them. Across all 622 weeks, zero rows remain flagged as incomplete.
- *GitHub Search Users (`new_users`, `new_users_with_repos`):* Weekly queries to `/search/users` with `type:user` (and `repos:>0` for the exploratory subset), providing an account-creation denominator over all 622 weeks.
- *GH Archive via ClickHouse (`gha_new_repos`, `gha_new_repos_pushed_7d`, `gha_active_pushers`):* Queries against the public ClickHouse playground (`github_events` table) counting distinct repositories with `CreateEvent` (`ref_type = 'repository'`), the subset receiving a `PushEvent` within 7 days of creation, and distinct weekly `PushEvent` actors.
- *Repository Segments (`new_repos_lang:*`, `new_repos_topic:*`):* Weekly Search API counts for 10 major languages (`Python`, `JavaScript`, `TypeScript`, `Java`, `C++`, `C#`, `Go`, `Rust`, `PHP`, `Shell`) and 9 topics—7 AI topics (`llm`, `ai-agent`, `chatgpt`, `openai`, `langchain`, `rag`, `mcp`) and 2 classic ML control topics (`machine-learning`, `deep-learning`).

All metrics are preserved in long format in `data/panel.parquet` (13,645 rows) with explicit `valid` and `note` quality-control columns; `data/panel_wide.parquet` (622 rows $times$ 28 columns) retains only validated series (`valid = True`).

== GH Archive Feed Degradation (May 2025 Cutoff)

Cross-checking `gha_new_repos` against `new_repos` exposes a sharp structural break in GH Archive (@fig-validation, Panel A). Through `2025-05-12`, the ratio `gha_new_repos / new_repos` averages $1.55$ (and stays tightly clustered around $1.24$–$1.27$ during spring 2025: `1.272` on `2025-04-28`, `1.274` on `2025-05-05`, and `1.241` on `2025-05-12`). Starting the week of `2025-05-19`, the ratio drops to `1.130`, falls to `0.833` on `2025-05-26`, and hovers near `0.81`–$0.90$ through June 2025 before repository `CreateEvent` records disappear completely in October 2025. Independent inspection of ClickHouse enum schemas and raw hourly `.json.gz` archive files (`src/check_gha_create_events.py`) confirms the absence of `CreateEvent(ref_type='repository')` entries in late 2025 and 2026 (`0` repository creations on `2026-01-15-12` vs. normal volumes on `2025-06-15-12`). Consequently, all GH Archive series are marked `valid = False` from `2025-05-19` onward, leaving 541 valid weeks (`2015-01-05` to `2025-05-12`).

#figure(
  image("figures/fig2_validation.svg", width: 100%),
  caption: [Cross-source data quality audit. *Panel A:* Weekly ratio of GH Archive to Search API new repositories, showing abrupt feed degradation starting `2025-05-19`. *Panel B:* Raw Search `size:>0` share versus commit-verified sample-adjusted non-empty share with 95% confidence intervals (`raw/sample/repo_checks.csv`, $n = 1,072$).],
) <fig-validation>

== Search `size:>0` Staleness and Commit-Level Verification

In raw Search API counts, the share of repositories matching `size:>0` (`new_repos_nonempty / new_repos`) sits between 83.6% and 86.2% through July 2026, then drops precipitously to 42.2% (`2026-08-10`) and 33.7% (`2026-09-21`) before partially rebounding to 52.6% (`2026-11-23`). Taken at face value, this drop would suggest a sudden flood of empty repositories.

To test whether `size:0` truly indicates empty repositories, `src/check_size_sample.py` draws quasi-random one-minute UTC creation windows across 7 weeks (`2025-09-22` through `2026-11-23`), sampling both `size:0` and `size:>0` repositories ($n = 1,072$ total, 0% unavailable/404) and querying `/repos/{full_name}/commits?per_page=1` directly (with HTTP `409` indicating an empty Git tree and the `Link` header's `rel="last"` page number giving commit count). Let $N_"pos"$ and $N_0$ denote weekly Search counts for `size:>0` and `size:0` ($N = N_"pos" + N_0$), and let $hat(e)_"pos"$ and $hat(e)_0$ denote sampled empty rates. The sample-adjusted non-empty share is:

$ hat(p)_"nonempty" = (N_"pos" (1 - hat(e)_"pos") + N_0 (1 - hat(e)_0)) / N. $

#figure(
  booktable(
    columns: (auto, auto, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right, right),
    table.header(
      [*Week*], [*$n_0$ / $n_"pos"$*], [*Search `size:>0`*], [*Empty in `size:0`*], [*`api_size=0` in `size:0`*], [*Lang detected (`size:0`)*], [*Adjusted non-empty (95% CI)*]
    ),
    table.hline(stroke: 0.5pt + black),
    [`2025-09-22`], [30 / 30],   [83.6%], [60.0%], [96.7%], [13.3%], [90.2% $plus.minus$ 2.9%],
    [`2026-05-04`], [150 / 82],  [86.2%], [66.0%], [99.3%], [5.3%],  [90.9% $plus.minus$ 1.0%],
    [`2026-07-13`], [60 / 60],   [84.9%], [68.3%], [98.3%], [3.3%],  [89.7% $plus.minus$ 1.8%],
    [`2026-08-10`], [60 / 60],   [42.2%], [16.7%], [30.0%], [51.7%], [90.4% $plus.minus$ 5.4%],
    [`2026-09-21`], [150 / 150], [33.7%], [12.7%], [26.7%], [39.3%], [91.6% $plus.minus$ 3.5%],
    [`2026-10-19`], [60 / 60],   [45.7%], [11.7%], [21.7%], [61.7%], [93.7% $plus.minus$ 4.4%],
    [`2026-11-23`], [60 / 60],   [52.6%], [15.0%], [25.0%], [50.0%], [92.9% $plus.minus$ 4.3%],
  ),
  caption: [Validation of GitHub Search `size:0` against REST API commit checks (`raw/sample/repo_checks.csv`, $n = 1,072$, all `repo_status = 200`, `empty = 0.0%` across all `size:>0` control groups).],
) <tbl-sample>

As @tbl-sample and @fig-validation (Panel B) show, `size:0` cleanly isolated empty repositories through July 2026 (60.0%–68.3% truly empty; 96.7%–99.3% with `api_size = 0`). From August 2026 onward, however, `83.3%`–`88.3%` of repositories returned by `size:0` actually contain commits, `39.3%`–`61.7%` carry a detected programming language, and only 21.7%–30.0% still have `api_size = 0` at check time. Thus, the apparent plunge in `size:>0` reflects stale search indexing rather than empty repositories; true non-empty creation remains stable at 90.4%–93.7%. Both `new_repos_nonempty` and `new_users_with_repos` are therefore excluded from `panel_wide.parquet`.

== Outlier Detection and Automated Spike Forensics

Using a 9-week centered rolling median threshold (`> 1.25x`), `build_panel.py` flags four `new_repos` spikes (`2015-01-19`: $1.51 times$, `2015-03-09`: $1.31 times$, `2015-08-10`: $1.27 times$, and `2026-09-21`: $1.27 times$) and one `new_users` spike (`2024-03-18`: $760.9"k"$, $1.50 times$ median). Two distinct signatures stand out:
- On `2015-08-10`, `new_repos_lang:Shell` jumped $17.8 times$ in one week (`1,525` to `27,081`), returning to `1,581` by `2015-08-24`.
- On `2026-09-21`, `new_repos` surged to `2.79M` ($+37.7%$ above `2026-09-07`) while `new_users` remained flat (`1.70M`). In our `size0` REST sample for that week ($n = 150$), 28 repositories (18.7%) had *exactly 500 commits* (and 3 more had 100–499), whereas zero repositories in the other six sampled weeks reached 500 commits—pointing directly to an automated burst of batch repositories.

= Macro Trajectory of Repository and Account Creation

Over the 12-year horizon, annual public repository creation expanded more than eighteen-fold, from `5.07M` (`97.6k/wk`) in 2015 to `43.39M` (`818.6k/wk`) in 2024, `57.88M` (`1,113.1k/wk`) in 2025, and `91.30M` (`1,902.0k/wk`) across the first 48 weeks of 2026 (@tbl-annual, @fig-macro). Weekly repository creation exceeded `2.5M/wk` in late November 2026 (`2.56M` on `2026-11-23`; `2.60M` on `2026-11-30`).

#figure(
  image("figures/fig1_macro.svg", width: 100%),
  caption: [*Panel A:* Weekly GitHub new public repositories and new user accounts (`2015–2026`), with vertical markers for major events. *Panel B:* Creation intensity (`repos_per_new_user`, left axis) and 7-day push survival share among new repositories in GH Archive (`2015–May 2025`, right axis).],
) <fig-macro>

Crucially, decomposing creation by new user registrations reverses the popular intuition of an explosion in per-developer output. As @tbl-annual shows, `repos_per_new_user` rose steadily from `1.22` in 2015 to a peak of `1.74` in 2024, but *declined* to `1.45` in 2025 and `1.34` in 2026. Comparing two full-year windows—`2024-09-02..2025-08-25` (52 weeks) versus `2025-10-06..2026-09-21` (51 weeks)—weekly `new_repos` grew $1.67 times$ (`0.990M` to `1.650M`), while weekly `new_users` grew faster at $1.96 times$ (`0.621M` to `1.219M`). Benchmarking against GitHub's published Octoverse reports confirms external consistency: our user counts sum to `10.41M` in `2018-10–2019-09` (vs. \~10M reported) and `32.29M` in `2024-09–2025-08` (comparable to >36M reported across all account types/windows). Meanwhile, early repository engagement (`gha_new_repos_pushed_7d / gha_new_repos`) remained remarkably steady at `51.7%`–`54.7%` across `2015–2025`, apart from a `47.5%` trough in 2022.

#figure(
  booktable(
    columns: (auto, auto, auto, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right, right, right),
    table.header(
      [*Year*], [*Weeks*], [*Repos (M)*], [*Repos/wk (k)*], [*Users (M)*], [*Users/wk (k)*], [*Repos / User*], [*Pushed 7d (%)*]
    ),
    table.hline(stroke: 0.5pt + black),
    [2015], [52], [5.07],  [97.6],    [4.15],  [79.8],    [1.22], [53.8],
    [2016], [52], [7.56],  [145.3],   [5.61],  [107.9],   [1.35], [53.3],
    [2017], [52], [10.51], [202.2],   [7.14],  [137.3],   [1.47], [53.6],
    [2018], [53], [13.31], [251.1],   [8.92],  [168.2],   [1.49], [53.1],
    [2019], [52], [15.55], [299.0],   [11.37], [218.6],   [1.37], [52.7],
    [2020], [52], [21.12], [406.1],   [15.28], [293.8],   [1.38], [53.5],
    [2021], [52], [27.59], [530.5],   [16.71], [321.3],   [1.65], [51.7],
    [2022], [52], [33.31], [640.5],   [19.46], [374.1],   [1.71], [47.5],
    [2023], [52], [37.86], [728.1],   [23.79], [457.5],   [1.59], [52.0],
    [2024], [53], [43.39], [818.6],   [25.01], [471.9],   [1.74], [54.2],
    [2025], [52], [57.88], [1,113.1], [39.86], [766.6],   [1.45], [54.7\*],
    [2026], [48], [91.30], [1,902.0], [67.91], [1,414.8], [1.34], [—],
  ),
  caption: [Annual GitHub repository and user creation summary (`data/panel_wide.parquet`). \*2025 `Pushed 7d (%)` covers valid GH Archive weeks through `2025-05-12` (19 weeks); 2026 covers 48 weeks through `2026-11-30`.],
) <tbl-annual>

= Language Reallocation and Interrupted Time Series Analysis

Across the entire decade, the combined share of the top-10 programming languages remains nearly invariant—`43.77%` in 2015, `43.96%` in 2019, `43.00%` in 2023, and `43.63%` in 2026. Beneath this stable ceiling, however, composition shifted sharply between 2023 and 2026: `Python` rose from `8.46%` to `14.00%` and `TypeScript` more than doubled from `4.32%` to `9.59%`, while `JavaScript` fell from `15.43%` to `10.96%` and `Java` halved from `6.26%` to `3.18%`.

To test whether these trajectories represent a genuine structural break after ChatGPT's release (`2022-11-28`) rather than continuation of prior trends, we estimate a segmented linear interrupted time series (ITS) model @bernal2017 on each language's weekly percentage share $y_t$ from `2019-01-07` through `2026-11-30` ($T = 413$ weeks):

$ y_t = beta_0 + beta_1 t + beta_2 dot "post"_t + beta_3 dot (t - t_"break") dot "post"_t + epsilon_t, $

where $t$ is elapsed time in years, $"post"_t = bold(1)[t >= t_"break"]$, $beta_2$ captures an immediate level jump (percentage points, pp), and $beta_3$ captures the post-break change in annual slope (pp/year). Because weekly language shares exhibit serial correlation, inference relies on Newey-West HAC standard errors @neweywest1987 with a Bartlett kernel of $L = 12$ lags (and verified for robustness at $L = 8$ and $L = 24$ lags). We also compute `excess_52w`—actual mean share over the final 52 weeks minus the extrapolated 2019–2022 linear counterfactual—and conduct a pre-period placebo test fitting fake breaks every 13 weeks from `2020-07-06` to `2021-09-27`. A language is classified as standing out only if $|hat(beta)_3| > max |hat(beta)_("3,placebo")|$.

#figure(
  image("figures/fig3_its_languages.svg", width: 100%),
  caption: [Interrupted time series fits (`2019–2026`, break at `2022-11-28`) for the four largest languages. Dashed red lines show the extrapolated 2019–2022 linear pre-trend; headers report $hat(beta)_3 plus.minus 1.96 dot "SE"_("NW,12")$.],
) <fig-its>

#figure(
  booktable(
    columns: (auto, auto, auto, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right, right, center),
    table.header(
      [*Language*], [*Pre-slope*], [*Level jump (SE)*], [*Slope chg (SE)*], [*$p$ (12L)*], [*$p$ (24L)*], [*Excess 52w*], [*Max $|"Placebo"|$ / Pass*]
    ),
    table.hline(stroke: 0.5pt + black),
    [Python],     [-0.22], [-0.14 (0.31)], [+2.08 (0.14)], [$<0.001$], [$<0.001$], [+7.46 pp], [0.63 · *Yes*],
    [TypeScript], [+0.39], [-0.51 (0.29)], [+1.36 (0.16)], [$<0.001$], [$<0.001$], [+4.63 pp], [0.48 · *Yes*],
    [Java],       [-1.32], [+1.66 (0.41)], [+0.31 (0.17)], [0.064],    [0.110],    [+2.59 pp], [2.48 · No],
    [C++],        [-0.24], [+0.70 (0.14)], [+0.00 (0.06)], [0.951],    [0.955],    [+0.61 pp], [0.70 · No],
    [PHP],        [-0.30], [+0.47 (0.10)], [+0.07 (0.04)], [0.062],    [0.105],    [+0.59 pp], [0.22 · No],
    [Go],         [-0.07], [+0.10 (0.03)], [+0.04 (0.01)], [$<0.001$], [$<0.001$], [+0.26 pp], [0.13 · No],
    [Shell],      [-0.05], [+0.14 (0.13)], [-0.02 (0.05)], [0.630],    [0.685],    [+0.17 pp], [0.49 · No],
    [Rust],       [+0.03], [+0.01 (0.04)], [+0.02 (0.02)], [0.446],    [0.486],    [+0.14 pp], [0.07 · No],
    [C\#],        [-0.14], [+0.35 (0.12)], [-0.22 (0.05)], [$<0.001$], [$<0.001$], [-0.51 pp], [0.50 · No],
    [JavaScript], [+0.56], [+0.33 (0.47)], [-2.06 (0.22)], [$<0.001$], [$<0.001$], [-7.10 pp], [3.03 · No],
  ),
  caption: [Interrupted time series regression estimates (`2019-01-07` to `2026-11-30`, $T = 413$ weeks, break `2022-11-28`). Slopes are in percentage points per year; Newey-West HAC standard errors shown for $L = 12$ lags alongside 24-lag $p$-values.],
) <tbl-its>

The ITS results (@tbl-its, @fig-its) draw a sharp distinction between genuine trend breaks and pre-trend artifacts:
1. *Python and TypeScript show unambiguous gradual acceleration.* Neither exhibits a significant instantaneous level jump at `2022-11-28` (`Python`: $-0.14$ pp, $p = 0.647$; `TypeScript`: $-0.51$ pp, $p = 0.080$), confirming gradual adoption rather than an overnight shock. However, Python's slope pivots from $-0.22$ to $+1.85$ pp/year ($Delta"slope" = +2.08$ pp/year, $p < 0.001$, exceeding its max placebo of `0.63` by more than $3 times$), putting its recent 52-week share `+7.46` pp above the 2019–2022 trend. TypeScript's slope accelerates by $+1.36$ pp/year ($p < 0.001$, max placebo `0.48`), leaving a `+4.63` pp excess. Both results remain significant at $p < 0.001$ under 24-week HAC lags.
2. *JavaScript and Java fail the placebo falsification.* Although JavaScript's nominal slope change is $-2.06$ pp/year ($p < 0.001$), its 2020–2021 pandemic surge creates an artificial $+0.56$ pp/year linear pre-trend and a max placebo magnitude of `3.03` pp/year. Similarly, Java's steep pre-2022 decline ($-1.32$ pp/year) extrapolates below zero by 2026, yielding an apparent positive flattening that falls well below its `2.48` placebo bound.

= AI Topic Diffusion and Growth Heterogeneity

Comparing `2025-10-06..2026-09-21` against `2024-09-02..2025-08-25` (@fig-segments, @tbl-growth) reveals extreme relative growth in AI-tooling topics alongside steady language reallocation. Among the 9 tracked topics, `ai-agent` expanded $24.16 times$ (`28` to `676` repos/week), `mcp` $11.70 times$ (`132` to `1,544`/wk), `llm` $6.61 times$ (`357` to `2,360`/wk), and `rag` $6.49 times$ (`136` to `884`/wk)—all substantially exceeding classic ML controls (`machine-learning` $2.90 times$, `deep-learning` $2.20 times$). Between September and November 2026, `mcp` (`4,969`/wk) and `llm` (`4,942`/wk) reached nearly 5,000 repositories per week each. Among languages, `TypeScript` ($2.38 times$), `Rust` ($2.06 times$), `Python` ($2.01 times$), and `Shell` ($2.00 times$) outpaced overall repository growth ($1.67 times$), whereas `PHP` ($1.09 times$), `Java` ($1.18 times$), and `C#` ($1.19 times$) lagged.

#figure(
  image("figures/fig4_segments.svg", width: 100%),
  caption: [*Panel A:* Top 12 segments by growth factor (`Oct 2025–Sep 2026` vs. `Sep 2024–Aug 2025`, log scale). *Panel B:* Weekly repositories tagged with AI versus control topics per 1,000 new repositories (4-week rolling mean, log scale).],
) <fig-segments>

Despite extraordinary relative growth rates, explicit AI-tagged repositories remain a tiny fraction of aggregate volume. Summing all seven AI topics—which represents an *upper bound* since repositories can carry multiple topics—yields `957` repos/week in `2024-09–2025-08`, `6,469` repos/week in `2025-10–2026-09` (0.39% of `1.65M` weekly creations), and `14,711` repos/week in `2026-09–2026-11` (0.63% of `2.33M`). Thus, explicit topic tags account for less than 1% of macro repository growth.

#figure(
  booktable(
    columns: (auto, auto, auto, auto, auto),
    align: (left, right, right, right, right),
    table.header(
      [*Segment / Series*], [*Sep 24–Aug 25 (/wk)*], [*Oct 25–Sep 26 (/wk)*], [*Growth*], [*Sep–Nov 26 (/wk)*]
    ),
    table.hline(stroke: 0.5pt + black),
    [`topic: ai-agent`],         [28],      [676],       [24.16$times$], [1,659],
    [`topic: mcp`],              [132],     [1,544],     [11.70$times$], [4,969],
    [`topic: llm`],              [357],     [2,360],     [6.61$times$],  [4,942],
    [`topic: rag`],              [136],     [884],       [6.49$times$],  [1,607],
    [`topic: chatgpt`],          [43],      [158],       [3.70$times$],  [498],
    [`topic: openai`],           [149],     [520],       [3.49$times$],  [682],
    [`topic: langchain`],        [113],     [327],       [2.91$times$],  [353],
    [`topic: machine-learning`], [600],     [1,741],     [2.90$times$],  [2,272],
    [`lang: TypeScript`],        [66,297],  [157,711],   [2.38$times$],  [202,629],
    [`topic: deep-learning`],    [239],     [526],       [2.20$times$],  [654],
    [`lang: Rust`],              [4,232],   [8,708],     [2.06$times$],  [19,067],
    [`lang: Python`],            [109,923], [221,435],   [2.01$times$],  [343,690],
    [`lang: Shell`],             [6,792],   [13,579],    [2.00$times$],  [18,538],
    [`new_users` (all)],         [621,058], [1,218,555], [1.96$times$],  [1,753,133],
    [`new_repos` (all)],         [990,014], [1,650,380], [1.67$times$],  [2,327,095],
    [`lang: JavaScript`],        [129,750], [182,653],   [1.41$times$],  [243,922],
    [`lang: Java`],              [47,929],  [56,334],    [1.18$times$],  [65,670],
    [`lang: PHP`],               [15,885],  [17,277],    [1.09$times$],  [21,258],
  ),
  caption: [Selected segment weekly means and year-over-year growth factors (`data/panel_wide.parquet`). Topic counts are non-additive across topics.],
) <tbl-growth>

= Limitations and Threats to Validity

Four methodological boundaries govern interpretation of these findings:
1. *Survivorship and visibility bias:* GitHub Search counts only *public, non-fork* repositories still existing at the collection date (`2026-12-06`/`07`). Repositories later deleted, made private, or converted are omitted.
2. *Metadata age bias in segments:* Owners frequently add topics retroactively, and GitHub's language classifier runs only after code is pushed. Older weeks therefore enjoy longer tagging windows, potentially understating recent topic shares.
3. *Non-causality:* While Python and TypeScript trend breaks align temporally with generative AI adoption, parallel forces—most notably the $1.96 times$ surge in new developer accounts, changing beginner demographics, and framework evolution—cannot be separated without individual-level tooling attribution.
4. *Functional-form sensitivity in ITS:* A linear 2019–2022 pre-trend is inappropriate for series with strong pandemic-era curvature (notably JavaScript), underscoring why placebo falsification is indispensable.

= Conclusion

Between 2015 and late 2026, public repository creation on GitHub expanded from roughly `98k` to `2.6M` repositories per week. Cross-source validation shows that this expansion is overwhelmingly real—`90%`–`94%` of recent repositories contain commits once search-index staleness is corrected—and is driven primarily by faster new-account growth rather than rising per-user creation intensity. Within a stable \~43% top-10 language envelope, Python (`+2.08` pp/year) and TypeScript (`+1.36` pp/year) exhibit statistically robust post-ChatGPT accelerations that survive Newey-West autocorrelation adjustment and placebo falsification, while AI-specific topics serve as high-velocity leading indicators rather than bulk volume drivers.

#v(10pt)
#line(length: 100%, stroke: 0.5pt + luma(160))
#text(size: 8.8pt, fill: luma(70))[
  *Replication & Data Availability:* All collection scripts, REST validation samples, and weekly panel datasets (`data/panel.parquet`, `data/panel_wide.parquet`, `data/panel_wide.csv`) are openly available in the repository under MIT (code) and CC BY 4.0 (data) licenses. Figures can be regenerated via `python paper/make_figures.py`.
]

#bibliography("references.bib", style: "ieee")
