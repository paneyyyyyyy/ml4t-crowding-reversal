"""Redraw the report figures with English labels from the saved outputs (no model is re-run,
the holdout is not re-opened). Writes outputs_en/fig_*.png."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
import yaml

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
EN = ROOT / "outputs_en"
EN.mkdir(exist_ok=True)
matplotlib.rcParams["font.sans-serif"] = ["DejaVu Sans"]
SETUP = yaml.safe_load((ROOT / "setup.yaml").read_text(encoding="utf-8"))
COST = SETUP["costs"]["per_side_bps"]
J = lambda n: json.loads((OUT / n).read_text(encoding="utf-8"))  # noqa: E731
bt, mc, rk, ho = J("backtest.json"), J("model_comparison.json"), J("risk.json"), J("holdout.json")
ch = bt["chosen"]
REG = {"低波動": "Low vol", "中波動": "Mid vol", "高波動": "High vol", "上漲": "up", "下跌": "down", "・": " · "}


def reg_en(s):
    for a, b in REG.items():
        s = s.replace(a, b)
    return s


def save(fig, name):
    fig.tight_layout(); fig.savefig(EN / name, dpi=150); plt.close(fig)


# ---- data figures (02)
pan = pd.read_parquet(ROOT / "data" / "processed" / "panel.parquet")
pan = pan[pan["date"] < pd.Timestamp(SETUP["holdout"]["start"], tz="UTC")]
delay = pan["funding_delay_h"].dropna()
fig, ax = plt.subplots(figsize=(7, 3.2))
ax.hist(delay, bins=np.arange(-0.5, 9, 1), color="#1f4e9c")
ax.set_xlabel("Decision time − last funding settlement (hours)"); ax.set_ylabel("Count")
ax.set_title("Knowledge delay: funding is always settled before the decision (negative = leakage)", fontsize=10)
save(fig, "fig_knowledge_delay.png")

ntrad = pan.groupby("date")["tradable"].sum()
fig, ax = plt.subplots(figsize=(8, 3.2))
ntrad.plot(ax=ax, color="#1f4e9c"); ax.axhline(8, ls="--", c="r", lw=1, label="Trade only with ≥ 8 names")
ax.set_ylabel("Tradable names"); ax.set_xlabel("")
ax.set_title("Tradable names per day (listed ≥ 60 days, 30-day avg turnover ≥ 20M USDT)", fontsize=10); ax.legend()
save(fig, "fig_tradable_count.png")

# ---- triage (03)
t = pd.read_csv(OUT / "triage.csv", encoding="utf-8-sig").dropna(subset=["ic"]).sort_values("ic")
fig, ax = plt.subplots(figsize=(8, 4))
ax.barh(t["feature"], t["ic"], xerr=[t["ic"] - t["lo"], t["hi"] - t["ic"]], color="#1f4e9c", alpha=.8)
ax.axvline(0, c="k", lw=.8); ax.set_xlabel("Validation-period daily Spearman IC (Newey-West 95% CI)")
ax.set_title("Feature triage: single-feature predictive power")
save(fig, "fig_triage_ic.png")

# ---- models (04)
bf = pd.read_csv(OUT / "wf_ic_by_fold.csv")
S = mc["summary"]
fig, axes = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
for ax, m, lab in zip(axes, ["rule", "ridge", "lgbm"], ["Rule −funding_z_30d", "Ridge", "LightGBM"]):
    ax.bar(bf["fold"], bf[f"{m}_ic"], color=np.where(bf[f"{m}_ic"] > 0, "#1f4e9c", "#c0392b"))
    ax.errorbar(bf["fold"], bf[f"{m}_ic"], yerr=[bf[f"{m}_ic"] - bf[f"{m}_lo"], bf[f"{m}_hi"] - bf[f"{m}_ic"]],
                fmt="none", ecolor="gray", lw=1)
    s = S[m]
    ax.axhline(s["ic"], c="k", ls="--", lw=1)
    ax.axhspan(s["lo"], s["hi"], color="gray", alpha=.15)
    ax.axhline(0, c="k", lw=.6); ax.set_title(f"{lab}\nIC {s['ic']:+.3f} [{s['lo']:+.3f}, {s['hi']:+.3f}]")
    ax.set_xlabel("fold (2021Q1–2024Q4)"); ax.set_xticks(range(1, 17, 3))
axes[0].set_ylabel("Mean daily IC per fold (HAC 95%)")
save(fig, "fig_ic_by_fold.png")

sh = pd.read_parquet(OUT / "shap_sample.parquet")
feats = [c for c in sh.columns if not c.startswith("x_") and f"x_{c}" in sh.columns]
plt.figure()
shap.summary_plot(sh[feats].values, sh[[f"x_{f}" for f in feats]].values, feature_names=feats, show=False,
                  max_display=len(feats))
plt.title("LightGBM SHAP (16 validation folds pooled; descriptive, not causal)", fontsize=10)
plt.tight_layout(); plt.savefig(EN / "fig_shap.png", dpi=150); plt.close()

# ---- backtest (05)
d = pd.read_parquet(OUT / "backtest_daily.parquet").set_index("date")
net = {k: d[f"{k}_gross"] - d[f"{k}_turnover"] * COST / 1e4 for k in ["rule", "ridge", "lgbm"]}
lab = {"rule": "Rule −funding_z", "ridge": "Ridge", "lgbm": "LightGBM"}
fig, ax = plt.subplots(figsize=(9, 4))
for k, c in [("rule", "#1f4e9c"), ("ridge", "#2e8b57"), ("lgbm", "#e07020")]:
    ax.plot((1 + net[k]).cumprod(), label=f"{lab[k]} (net, 7 bp)" + (" ★ adopted" if k == ch else ""), color=c,
            lw=2 if k == ch else 1)
ax.plot((1 + d["overlay_net"]).cumprod(), label=f"{lab[ch]} + overlay", color="purple", ls="--", lw=1)
ax.plot((1 + d["ew_long"]).cumprod(), label="Passive: equal-weight long", color="gray", lw=1)
ax.plot((1 + d["btc_long"]).cumprod(), label="BTC long", color="goldenrod", lw=.8, alpha=.7)
ax.set_yscale("log"); ax.set_title("Figure 1  Equity curves (validation 2021–2024, net, log scale)"); ax.legend(fontsize=8)
save(fig, "fig_equity.png")

sweep = pd.read_csv(OUT / "cost_sweep.csv")
T = bt["table"]
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
for k, c in [("rule", "#1f4e9c"), ("ridge", "#2e8b57"), ("lgbm", "#e07020")]:
    axes[0].plot(sweep["cost_bps"], sweep[k], marker="o", label=lab[k], color=c)
axes[0].axvline(COST, c="r", ls="--", lw=1, label="Assumed cost 7 bp")
axes[0].axhline(0, c="k", lw=.6); axes[0].set_xlabel("Cost per side (bp)"); axes[0].set_ylabel("Net Sharpe")
axes[0].set_title("Cost sweep"); axes[0].legend(fontsize=8)
axes[1].bar(["Gross Sharpe", "Net Sharpe (7 bp)", "+ overlay"],
            [T[ch]["gross_sharpe"], T[ch]["sharpe"], T[f"{ch}_overlay"]["sharpe"]], color=["#1f4e9c", "#c0392b", "purple"])
axes[1].axhline(0, c="k", lw=.6)
axes[1].set_title(f"Figure 3  Gross to net ({lab[ch]}); breakeven {bt['breakeven_bps']:.1f} bp/side")
save(fig, "fig_cost_sweep.png")

# ---- risk (06)
sl = pd.DataFrame(rk["regime_slices"])
sl["regime"] = sl["regime"].map(reg_en)
fig, ax = plt.subplots(figsize=(8, 3.6))
ax.bar(sl["regime"], sl["sharpe"], color=["#c0392b" if s < 0 else "#1f4e9c" for s in sl["sharpe"]])
for i, r in sl.iterrows():
    ax.text(i, r["sharpe"], f"{r['days']} d\nMDD {r['max_dd']:.0%}", ha="center",
            va="bottom" if r["sharpe"] >= 0 else "top", fontsize=7)
lo, hi = sl["sharpe"].min(), sl["sharpe"].max()
ax.set_ylim(min(lo, 0) * 1.35, max(hi, 0) * 1.25)
ax.axhline(0, c="k", lw=.6); ax.set_ylabel("Net Sharpe")
ax.set_title("Figure 4  Regime slices: BTC vol tercile × 30-day trend")
plt.xticks(fontsize=7.5); save(fig, "fig_regimes.png")

r = pd.read_parquet(OUT / "risk_daily.parquet").set_index("date")
ladder = SETUP["portfolio_extras"]["drawdown_ladder"]
fig, axes = plt.subplots(2, 1, figsize=(9, 5), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
axes[0].fill_between(r.index, r["dd"], 0, color="#c0392b", alpha=.4)
for k, v in ladder.items():
    axes[0].axhline(-v, ls="--", lw=.8, c="k")
    axes[0].text(r.index[0], -v, {"warn": "Warn 5%", "halve": "Halve 10%", "stop": "Stop 15%", "flat": "Flat 20%"}[k],
                 fontsize=7, va="bottom")
axes[0].set_title("Figure 6  Drawdown and stop-loss ladder thresholds (net at 7 bp, no overlay)")
axes[0].set_ylabel("Drawdown")
axes[1].plot(r["roll_beta"], c="#1f4e9c", lw=1); axes[1].axhline(0, c="k", lw=.6); axes[1].set_ylabel("60-day BTC beta")
save(fig, "fig_drawdown.png")

# ---- holdout (08), redrawn from the saved daily returns of the single opening
h = pd.read_parquet(OUT / "holdout_daily.parquet").set_index("date")
fig, ax = plt.subplots(figsize=(9, 3.6))
for m, c in [("rule", "#1f4e9c"), ("ridge", "#2e8b57"), ("lgbm", "#e07020")]:
    ax.plot((1 + h[f"{m}_net"]).cumprod(), label=m + (" ★" if m == ch else ""), color=c, lw=2 if m == ch else 1)
ax.plot((1 + h["ew_long"]).cumprod(), label="Equal-weight long", color="gray", lw=1)
ax.set_title(f"Sealed holdout 2025 (opened once: {ho['opened_at']}), net equity"); ax.legend(fontsize=8)
save(fig, "fig_holdout.png")
print("wrote", sorted(p.name for p in EN.glob("*.png")))
