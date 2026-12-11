"""Figures for the final report, from v3/outputs (research.json, final/*). No model is refit, no rule changes.

    python midterm_crowding_reversal/v3/make_figures.py   -> v3/outputs/figs/*.png

The rolling-IC figure needs y7, so it rebuilds the label panel with the same code as final.py (labels only).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import final  # noqa: E402
import lib  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams.update({"font.sans-serif": ["Arial Unicode MS", "Hiragino Sans", "DejaVu Sans"], "axes.unicode_minus": False,
                     "font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": 0.25, "figure.dpi": 160, "savefig.bbox": "tight"})
F = lib.OUT / "final"
FIG = lib.OUT / "figs"
FIG.mkdir(exist_ok=True)
C = {"v3": "#1f4e79", "ml": "#c55a11", "ew": "#7f7f7f", "btc": "#bf9000", "neg": "#a61c1c", "pos": "#2e7d32"}
LAB = {"v3": "v3 主策略（規則 −F7）", "ml": "ML 挑戰者（LightGBM）", "ew": "被動：等權做多 U_ALL", "btc": "被動：BTC 買進持有"}
PER = ["val", "y2025", "y2026", "holdout"]
HS = lib.HOLD0


def series(nm):
    return pd.concat([pd.read_parquet(F / f"bt_{nm}_{p}.parquet") for p in PER])


def shade(ax):
    ax.axvspan(pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2026-10-31", tz="UTC"), color="#eeeeee", zorder=0)
    ax.axvspan(HS, lib.HOLD1, color="#fde2e2", zorder=0)
    ax.axvline(HS, color=C["neg"], lw=1.2, ls="--")


def fig_equity():
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw={"width_ratios": [3, 1.3]})
    for nm in ["v3", "ml", "ew", "btc"]:
        s = series(nm)["net"]
        a.plot((1 + s).cumprod(), color=C[nm], lw=1.3 if nm == "v3" else 0.9, label=LAB[nm])
        h = s[s.index >= HS]
        b.plot((1 + h).cumprod(), color=C[nm], lw=1.5 if nm == "v3" else 1.0)
    a.set_yscale("log"); shade(a)
    a.text(pd.Timestamp("2025-02-01", tz="UTC"), a.get_ylim()[1] * 0.6, "2025–2026/10\n已看過", fontsize=8, color="#555")
    a.text(HS, a.get_ylim()[0] * 1.3, " holdout\n 起點", fontsize=8, color=C["neg"])
    a.set_title("扣成本後權益曲線（對數，2021-01 ~ 2026-12-06）", fontsize=10)
    a.legend(fontsize=7.5, loc="upper left")
    b.set_title("Holdout 放大（2026-11-02 ~ 12-06）", fontsize=10); b.axhline(1, color="k", lw=0.6)
    b.xaxis.set_major_locator(matplotlib.dates.WeekdayLocator(byweekday=0)); b.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%m/%d"))
    fig.savefig(FIG / "fig_equity.png"); plt.close(fig)


def fig_rolling():
    panel = final.build_full_panel(); p = lib.prepare(panel)
    plt.rcParams["font.sans-serif"] = ["Arial Unicode MS", "Hiragino Sans", "DejaVu Sans"]  # src.config resets fonts
    pred = pd.read_parquet(F / "pred_h7_all.parquet")
    d = pred.merge(p[["date", "symbol", "u_all", "y7"]], on=["date", "symbol"])
    fig, (a, b) = plt.subplots(2, 1, figsize=(10, 4.6), sharex=True)
    for m, nm in [("rule", "v3"), ("lgbm", "ml")]:
        ic = lib.ic_series(d, m, "y7", mondays=True)
        a.plot(ic.rolling(26, min_periods=13).mean(), color=C[nm], lw=1.2, label=f"{LAB[nm]}：26 週滾動平均 IC")
    a.axhline(0, color="k", lw=0.6); shade(a); a.legend(fontsize=7.5, loc="upper right")
    a.set_title("滾動訊號：每週一 Spearman IC（7 天標籤）", fontsize=10)
    for nm in ["v3", "ml"]:
        s = series(nm)["net"]
        b.plot(s.rolling(182, min_periods=90).mean() / s.rolling(182, min_periods=90).std() * np.sqrt(365), color=C[nm], lw=1.2, label=LAB[nm])
    b.axhline(0, color="k", lw=0.6); shade(b); b.legend(fontsize=7.5, loc="upper right")
    b.set_title("滾動 182 天淨 Sharpe（年化）", fontsize=10)
    fig.savefig(FIG / "fig_rolling.png"); plt.close(fig)
    out = {}
    for per, (a0, a1) in final.PERIODS.items():
        x = d[(d["date"] >= a0) & (d["date"] <= a1)]
        for m in ["rule", "ridge", "lgbm", "lstm"]:
            s = lib.nw(lib.ic_series(x, m, "y7", mondays=True)); out[f"{m}|{per}"] = s
    lib.jdump(out, F / "ic_by_model.json")
    ic_all = lib.ic_series(d, "rule", "y7", mondays=True)
    ic_all.to_frame("ic").to_parquet(F / "rule_monday_ic.parquet")


def fig_cost(res):
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.4))
    names = {"val": "驗證 2021–24", "y2025": "2025\n（已看過）", "y2026": "2026/01–10\n（已看過）", "holdout": "Holdout"}
    cols = {"val": C["v3"], "y2025": "#8faadc", "y2026": "#a9d18e", "holdout": C["neg"]}
    for per in PER:
        cs = res["cost_sweep"][f"v3|{per}"]; avg = res["perf"][f"v3|{per}"]["avg_cost_bps"]
        x = [float(k) * avg for k in cs]; a.plot(x, list(cs.values()), "o-", color=cols[per], ms=3, label=names[per])
    a.axhline(0, color="k", lw=0.6); a.set_xlabel("平均每邊成本（bp）"); a.set_ylabel("淨 Sharpe")
    a.axvline(res["perf"]["v3|val"]["avg_cost_bps"], color="#555", ls=":", lw=1); a.text(res["perf"]["v3|val"]["avg_cost_bps"] + 0.5, a.get_ylim()[0] + 0.1, "實際假設", fontsize=7.5)
    a.set_title("成本掃描（0 ~ 4 倍分級成本）", fontsize=10); a.legend(fontsize=7.5)
    xs = np.arange(len(PER)); w = 0.38
    g = [res["perf"][f"v3|{p}"]["gross_sharpe"] for p in PER]; n = [res["perf"][f"v3|{p}"]["net_sharpe"] for p in PER]
    b.bar(xs - w / 2, g, w, color="#9dc3e6", label="毛 Sharpe"); b.bar(xs + w / 2, n, w, color=C["v3"], label="淨 Sharpe")
    for i, per in enumerate(PER):
        be = res["perf"][f"v3|{per}"]["breakeven_bps"]
        b.text(i, max(g[i], n[i]) + 0.08, f"損益兩平\n{be:.0f} bp", ha="center", fontsize=7.5)
    b.set_xticks(xs, [names[p] for p in PER], fontsize=7.5); b.axhline(0, color="k", lw=0.6)
    b.set_ylim(top=max(g) + 0.6); b.set_title("毛 vs 淨 Sharpe 與損益兩平成本（每邊）", fontsize=10); b.legend(fontsize=7.5, loc="lower left")
    fig.savefig(FIG / "fig_cost.png"); plt.close(fig)


def fig_drawdown():
    s = series("v3")
    ov = pd.concat([lib.overlay(pd.read_parquet(F / f"bt_v3_{p}.parquet")) for p in PER])["net"]
    fig, a = plt.subplots(figsize=(10, 2.8))
    for r, c, lab in [(s["net"], C["v3"], "v3 主策略"), (ov, "#8faadc", "加風險覆蓋（20% 波動目標 + 回撤階梯）")]:
        eq = (1 + r).cumprod(); dd = eq / eq.cummax() - 1
        a.fill_between(dd.index, dd, 0, color=c, alpha=0.35 if c != C["v3"] else 0.5, label=lab)
    for lv, t in [(-0.10, "減半 −10%"), (-0.15, "停止 −15%")]:
        a.axhline(lv, color=C["neg"], lw=0.8, ls="--"); a.text(pd.Timestamp("2021-01-05", tz="UTC"), lv + 0.01, t, fontsize=7.5, color=C["neg"])
    shade(a); a.set_title("回撤（扣成本淨報酬；投組層級）", fontsize=10); a.legend(fontsize=7.5, loc="lower right")
    a.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    fig.savefig(FIG / "fig_drawdown.png"); plt.close(fig)


def fig_attribution(res):
    at = res["attribution"]
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.4), gridspec_kw={"width_ratios": [1.1, 1.3, 1.3]})
    # (a) deployed rule: P&L decomposition by period
    a = axs[0]
    names = ["驗證", "2025", "2026/1–10", "Holdout"]
    comp = {"多頭腿": "ann_long", "空頭腿": "ann_short", "成本": "ann_cost"}
    x = np.arange(4); w = 0.26
    for i, (lab, k) in enumerate(comp.items()):
        v = [res["perf"][f"v3|{p}"][k] * (-1 if k == "ann_cost" else 1) / 52 * 100 for p in PER]
        a.bar(x + (i - 1) * w, v, w, label=lab, color=["#2e75b6", "#c55a11", "#7f7f7f"][i])
    a.set_xticks(x, names, fontsize=7.5); a.axhline(0, color="k", lw=0.6); a.set_ylabel("平均每週貢獻（%）")
    a.set_title("部署模型（規則 −F7，唯一輸入 F7）\n報酬來源拆解", fontsize=9); a.legend(fontsize=7)
    # (b) LightGBM SHAP
    sh = pd.Series(at.get("lgbm_shap_mean_abs", {})).sort_values()
    axs[1].barh(sh.index, sh.values, color=C["ml"]); axs[1].set_title("ML 挑戰者 LightGBM：平均 |SHAP|\n（holdout 折模型，訓練期最後一年）", fontsize=9)
    axs[1].tick_params(axis="y", labelsize=7)
    pm = pd.Series(at["permutation_ic_drop"]).sort_values()
    axs[2].barh(pm.index, pm.values, color="#f4b183"); axs[2].set_title("LightGBM：置換重要度\n（打亂該特徵後 IC 下降）", fontsize=9)
    axs[2].tick_params(axis="y", labelsize=7); axs[2].axvline(0, color="k", lw=0.6)
    fig.tight_layout(); fig.savefig(FIG / "fig_attribution.png"); plt.close(fig)


def fig_ic_ladder(rj):
    fig, axs = plt.subplots(1, 2, figsize=(10, 2.9), sharey=False)
    lab = {"rule": "規則 −F7", "ridge": "Ridge", "lgbm": "LightGBM", "lstm": "LSTM"}
    for a, h, t in [(axs[0], "h1", "1 天標籤（每日 IC）"), (axs[1], "h7", "7 天標籤（每週一 IC）")]:
        st = rj["A"][h]["stats"]; ad = rj["A"][h]["adopted"]
        for i, m in enumerate(["rule", "ridge", "lgbm", "lstm"]):
            s = st[m]; c = C["neg"] if m == ad else "#5b9bd5"
            a.errorbar(i, s["ic"], yerr=[[s["ic"] - s["lo"]], [s["hi"] - s["ic"]]], fmt="o", color=c, capsize=4, ms=6)
            a.text(i + 0.08, s["ic"], f"{s['ic']:+.3f}", fontsize=7.5)
        a.set_xticks(range(4), [lab[m] + (" ★" if m == ad else "") for m in ["rule", "ridge", "lgbm", "lstm"]], fontsize=8)
        a.axhline(0, color="k", lw=0.6); a.set_title(f"{t}，2021–24，NW 95% CI", fontsize=9.5)
    fig.savefig(FIG / "fig_ic_ladder.png"); plt.close(fig)


def fig_B(rj):
    steps = [("B1_direction", "B1 方向"), ("B2_universe", "B2 幣池"), ("B3_holding", "B3 持有"), ("B4_weighting", "B4 權重")]
    lab = {"LS": "多空", "LO": "只做多", "SO": "只做空", "SH": "空擁擠+\n多BTC/ETH", "u_all": "U_ALL", "u100": "≥1 億",
           "top10": "前 10", "daily": "每天", "weekly": "每週", "band": "每週+\n緩衝帶", "equal": "等權", "inv_vol": "反波動"}
    fig, axs = plt.subplots(1, 4, figsize=(10.5, 2.9), sharey=True)
    for a, (k, t) in zip(axs, steps):
        r = rj["B"][k]["results"]; pick = rj["B"][k]["pick"]; xs = np.arange(len(r))
        a.bar(xs, [v["net_sharpe"] for v in r.values()], 0.55, color=[C["neg"] if c == pick else "#5b9bd5" for c in r])
        a.plot(xs - 0.12, [v["h1_sharpe"] for v in r.values()], "v", color="k", ms=4, label="2021–22")
        a.plot(xs + 0.12, [v["h2_sharpe"] for v in r.values()], "^", color="#555", ms=4, label="2023–24")
        a.set_xticks(xs, [lab[c] for c in r], fontsize=7.5); a.axhline(0, color="k", lw=0.6); a.set_title(t, fontsize=9.5)
    axs[0].set_ylabel("淨 Sharpe（2021–24）"); axs[0].legend(fontsize=7, loc="lower left")
    fig.savefig(FIG / "fig_experiment_B.png"); plt.close(fig)


def main():
    res = json.loads((F / "final.json").read_text(encoding="utf-8"))
    rj = json.loads((lib.OUT / "research.json").read_text(encoding="utf-8"))
    fig_equity(); fig_cost(res); fig_drawdown(); fig_attribution(res); fig_ic_ladder(rj); fig_B(rj); fig_rolling()
    print("figures ->", FIG)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
