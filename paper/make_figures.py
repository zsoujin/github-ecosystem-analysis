"""Generate publication-quality SVG figures for the working paper."""
import math
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW_SAMPLE = ROOT / "raw" / "sample" / "repo_checks.csv"
FIG_DIR = Path(__file__).resolve().parent / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial"],
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
    "legend.frameon": False,
    "figure.facecolor": "white",
})


def fig1_macro(w):
    """Panel A: weekly new repos & users; Panel B: repos/user & 7-day push share."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7.2, 5.2), sharex=True,
                                   gridspec_kw={"height_ratios": [1.3, 1.0]})

    ax1.plot(w.index, w["new_repos"] / 1e6, color="#1f4e78", lw=1.1, label="New public repositories")
    ax1.plot(w.index, w["new_users"] / 1e6, color="#d95f02", lw=1.1, label="New user accounts")
    ax1.set_ylabel("Weekly count (millions)")
    ax1.set_title("A. Weekly GitHub Repository and Account Creation (2015–2026)", loc="left")
    ax1.legend(loc="upper left")

    ev_labels = {
        "2020-03-09": "COVID-19",
        "2022-06-20": "Copilot GA",
        "2022-11-28": "ChatGPT",
        "2025-02-24": "Claude Code",
    }
    ymax = 2.95
    ax1.set_ylim(0, ymax)
    for dt_str, lbl in ev_labels.items():
        d = pd.Timestamp(dt_str)
        ax1.axvline(d, color="#666666", ls=":", lw=0.9)
        ax1.text(d + pd.Timedelta(days=20), ymax * 0.93, lbl, rotation=90,
                 va="top", ha="left", fontsize=7.8, color="#444444")

    ax2.plot(w.index, w["repos_per_new_user"], color="#2b6cb0", lw=1.1,
             label="New repos per new account (left)")
    ax2.set_ylabel("Repos per new user", color="#2b6cb0")
    ax2.tick_params(axis="y", labelcolor="#2b6cb0")
    ax2.set_ylim(0.70, 2.30)

    ax2b = ax2.twinx()
    ax2b.spines["top"].set_visible(False)
    pushed = 100 * w["gha_new_repos_pushed_7d"] / w["gha_new_repos"]
    ax2b.plot(w.index, pushed, color="#1b7837", lw=1.0, alpha=0.85,
              label="7-day push share, % (GH Archive, right)")
    ax2b.set_ylabel("Pushed within 7 days (%)", color="#1b7837")
    ax2b.tick_params(axis="y", labelcolor="#1b7837")
    ax2b.set_ylim(28, 68)
    ax2.set_title("B. Creation Intensity and Early Repository Activity", loc="left")
    ax2.xaxis.set_major_locator(mdates.YearLocator(2))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    lines1, labels1 = ax2.get_legend_handles_labels()
    lines2, labels2 = ax2b.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, labels1 + labels2, loc="lower left", ncol=2, fontsize=7.6)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_macro.svg", bbox_inches="tight")
    plt.close(fig)


def fig2_validation(p, rc):
    """Panel A: GH Archive / Search ratio; Panel B: size:>0 vs sample-adjusted share."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.2))

    ga = p[p["source"] == "gh_archive"].pivot(index="week_start", columns="metric", values="value")
    gs = p[p["source"] == "gh_search"].pivot(index="week_start", columns="metric", values="value")
    rat = (ga["gha_new_repos"] / gs["new_repos"]).dropna()

    valid_rat = rat.loc[:"2025-05-12"]
    broken_rat = rat.loc["2025-05-19":]
    ax1.plot(valid_rat.index, valid_rat.values, color="#1f4e78", lw=1.0, label="Valid (< 2025-05-19)")
    ax1.plot(broken_rat.index, broken_rat.values, color="#c51b7d", lw=1.2, label="Excluded (feed degraded)")
    ax1.axvline(pd.Timestamp("2025-05-19"), color="#c51b7d", ls="--", lw=0.9)
    ax1.set_title("A. GH Archive / Search Ratio", loc="left")
    ax1.set_ylabel("gha_new_repos / new_repos")
    ax1.xaxis.set_major_locator(mdates.YearLocator(2))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax1.legend(loc="upper right", fontsize=8)

    # Panel B: sample-adjusted non-empty share
    s = gs
    weeks = sorted(rc["week"].unique())
    raw_shares, adj_shares, adj_ci = [], [], []
    for wk in weeks:
        d = rc[rc["week"] == wk]
        n_all = s.loc[pd.Timestamp(wk), "new_repos"]
        n_pos = s.loc[pd.Timestamp(wk), "new_repos_nonempty"]
        n_zero = n_all - n_pos
        raw_shares.append(100 * n_pos / n_all)

        d0 = d[(d["group"] == "size0") & (d["repo_status"] == 200) & d["commits"].notna()]
        d1 = d[(d["group"] == "size_pos") & (d["repo_status"] == 200) & d["commits"].notna()]
        e0 = (d0["commits"] == 0).mean()
        e1 = (d1["commits"] == 0).mean()
        se0 = math.sqrt(e0 * (1 - e0) / len(d0))
        se1 = math.sqrt(e1 * (1 - e1) / len(d1))
        adj = (n_pos * (1 - e1) + n_zero * (1 - e0)) / n_all
        se_adj = math.sqrt(((n_pos / n_all) * se1) ** 2 + ((n_zero / n_all) * se0) ** 2)
        adj_shares.append(100 * adj)
        adj_ci.append(100 * 1.96 * se_adj)

    x = np.arange(len(weeks))
    ax2.plot(x, raw_shares, "o--", color="#d95f02", lw=1.2, ms=5, label="Raw Search size:>0 (%)")
    ax2.errorbar(x, adj_shares, yerr=adj_ci, fmt="s-", color="#1b7837", lw=1.3, ms=5,
                 capsize=3, label="Commit-verified adjusted (%, 95% CI)")
    ax2.set_xticks(x)
    ax2.set_xticklabels([wk[2:] for wk in weeks], rotation=30, ha="right", fontsize=8)
    ax2.set_ylim(20, 102)
    ax2.set_ylabel("Non-empty share (%)")
    ax2.set_title("B. Search size:>0 vs Verified Commits", loc="left")
    ax2.legend(loc="lower left", fontsize=7.8)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_validation.svg", bbox_inches="tight")
    plt.close(fig)


def nw_se(X, resid, lags):
    u = X * resid[:, None]
    S = u.T @ u
    for lag in range(1, lags + 1):
        G = u[lag:].T @ u[:-lag]
        S += (1 - lag / (lags + 1)) * (G + G.T)
    bread = np.linalg.inv(X.T @ X)
    return np.sqrt(np.diag(bread @ S @ bread))


def fit_its(y, brk, lags=12):
    t = ((y.index - y.index[0]).days / 365.25).to_numpy()
    t_break = (brk - y.index[0]).days / 365.25
    post = np.asarray(y.index >= brk, dtype=float)
    X = np.column_stack([np.ones_like(t), t, post, (t - t_break) * post])
    yy = y.to_numpy()
    beta = np.linalg.lstsq(X, yy, rcond=None)[0]
    se = nw_se(X, yy - X @ beta, lags)
    cf = pd.Series(beta[0] + beta[1] * t, index=y.index)
    fit = pd.Series(X @ beta, index=y.index)
    return beta, se, cf, fit


def fig3_its(w):
    """2x2 Interrupted Time Series for Python, TypeScript, JavaScript, Java."""
    lang_cols = [c for c in w.columns if c.startswith("new_repos_lang:")]
    START = pd.Timestamp("2019-01-07")
    BREAK = pd.Timestamp("2022-11-28")
    share = (100 * w[lang_cols].div(w["new_repos"], axis=0)).loc[START:]
    share.columns = [c.split(":")[1] for c in share.columns]

    fig, axes = plt.subplots(2, 2, figsize=(7.5, 5.2), sharex=True)
    for ax, ln in zip(axes.ravel(), ["Python", "TypeScript", "JavaScript", "Java"]):
        beta, se, cf, fit = fit_its(share[ln], BREAK, lags=12)
        ax.plot(share.index, share[ln], color="#4c78a8", lw=0.8, alpha=0.65, label="Actual (weekly)")
        ax.plot(share.index, fit, color="#1f4e78", lw=1.4, label="Segmented OLS fit")
        ax.plot(share.index, cf, color="#d62728", ls="--", lw=1.2, label="2019–2022 counterfactual")
        ax.axvline(BREAK, color="#555555", ls=":", lw=1.0)
        ax.set_title(f"{ln} (Δslope = {beta[3]:+.2f} ± {1.96*se[3]:.2f} pp/yr)", loc="left", fontsize=9.5)
        ax.set_ylabel("Share (%)")
        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    axes[0, 0].legend(loc="upper left", fontsize=7.5)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_its_languages.svg", bbox_inches="tight")
    plt.close(fig)


def fig4_segments(w):
    """Panel A: growth factors; Panel B: AI vs control topic shares."""
    lang_cols = [c for c in w.columns if c.startswith("new_repos_lang:")]
    topic_cols = [c for c in w.columns if c.startswith("new_repos_topic:")]
    seg_cols = lang_cols + topic_cols + ["new_repos", "new_users"]

    A = w.loc["2024-09-02":"2025-08-25", seg_cols].mean()
    B = w.loc["2025-10-06":"2026-09-21", seg_cols].mean()
    growth = ((B / A).rename(lambda c: c.replace("new_repos_lang:", "lang: ")
                                        .replace("new_repos_topic:", "topic: "))
              .sort_values(ascending=True))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.8),
                                   gridspec_kw={"width_ratios": [1.0, 1.15]})

    top12 = growth.tail(12)
    colors = ["#2b6cb0" if "topic:" in idx else ("#1b7837" if "lang:" in idx else "#666666")
              for idx in top12.index]
    ax1.barh(range(len(top12)), top12.values, color=colors, alpha=0.9)
    ax1.set_yticks(range(len(top12)))
    ax1.set_yticklabels(top12.index, fontsize=8)
    ax1.axvline(growth["new_repos"], color="#d62728", ls="--", lw=1.0,
                label=f"All new repos ({growth['new_repos']:.2f}×)")
    ax1.set_xscale("log")
    ax1.set_xlabel("Growth factor (log scale)")
    ax1.set_title("A. Fastest-Growing Segments", loc="left")
    ax1.legend(loc="lower right", fontsize=7.5)

    t = w[topic_cols].dropna(how="all")
    t.columns = [c.split(":", 1)[1] for c in t.columns]
    share = (t.div(w["new_repos"], axis=0).dropna(how="all") * 1000).rolling(4, min_periods=2).mean()
    ai_show = ["llm", "mcp", "ai-agent", "rag", "openai"]
    ctrl_show = ["machine-learning", "deep-learning"]
    for col in ai_show:
        ax2.plot(share.index, share[col].replace(0, np.nan), lw=1.2, label=col)
    for col in ctrl_show:
        ax2.plot(share.index, share[col].replace(0, np.nan), lw=1.1, ls="--", label=f"{col} (ctrl)")
    ax2.set_yscale("log")
    ax2.set_ylim(2e-4, 25)
    ax2.set_ylabel("Repos per 1,000 new repos (4-wk mean)")
    ax2.set_title("B. AI vs. Control Topics (2020–2026)", loc="left")
    ax2.xaxis.set_major_locator(mdates.YearLocator(2))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax2.legend(loc="upper left", ncol=2, fontsize=7.2)

    fig.tight_layout(w_pad=2.2)
    fig.savefig(FIG_DIR / "fig4_segments.svg", bbox_inches="tight")
    plt.close(fig)


def main():
    w = pd.read_parquet(DATA / "panel_wide.parquet")
    p = pd.read_parquet(DATA / "panel.parquet")
    rc = pd.read_csv(RAW_SAMPLE)
    fig1_macro(w)
    fig2_validation(p, rc)
    fig3_its(w)
    fig4_segments(w)
    print("Generated 4 figures in", FIG_DIR)


if __name__ == "__main__":
    main()
