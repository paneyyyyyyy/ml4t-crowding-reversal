"""Step 5: backtest the adopted score, benchmarks, cost sweep, breakeven, allocators, overlays, DSR.

Outputs: backtest.json, backtest_daily.parquet (for the app), cost_sweep.csv,
fig_equity.png, fig_cost_sweep.png
"""

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import backtest as B
from src.config import COST_BPS, OUT, PROCESSED, SETUP
from src.ledger import log_run, n_trials
from src.metrics import deflated_sharpe, min_track_record_years, perf

D = pd.read_parquet(OUT / "model_panel.parquet")
P = pd.read_parquet(OUT / "wf_predictions.parquet")
mc = json.loads((OUT / "model_comparison.json").read_text(encoding="utf-8"))
chosen = mc["chosen"]
start, end = P["date"].min(), P["date"].max()
base = D[["date", "symbol", "ret_long_simple", "rvol_20d", "ret_long"]].merge(P, on=["date", "symbol"])
pp = pd.read_parquet(PROCESSED / "panel.parquet", columns=["date", "symbol", "ret_price", "funding_hold", "tradable"])
base = base.merge(pp, on=["date", "symbol"], how="left")

runs, W_cache = {}, {}
for name, score, alloc in [("rule", "rule", "equal"), ("ridge", "ridge", "equal"), ("lgbm", "lgbm", "equal"),
                           (f"{chosen}_invvol", chosen, "inv_vol")]:
    W_cache[name] = B.weights(base, score, alloc)
    runs[name] = B.run(base, score, COST_BPS, W=W_cache[name])

strat = runs[chosen]
over_full = B.apply_overlays(strat, COST_BPS)
over_vt = B.apply_overlays(strat, COST_BPS, ladder={"warn": 9, "halve": 9, "stop": 9})
runs[f"{chosen}_overlay"] = over_full

# benchmarks under the same timing: equal-weight long all tradable names (pays funding), BTC long
ew = base[base["tradable"]].groupby("date").agg(r=("ret_long_simple", "mean"))
dates = strat.index
ew_r = ew["r"].reindex(dates).fillna(0)
btc = base[base["symbol"] == "BTCUSDT"].set_index("date")["ret_long_simple"].reindex(dates).fillna(0)

table = {k: perf(v["net"], v["turnover"]) | {"gross_sharpe": perf(v["gross"])["sharpe"],
                                               "breakeven_bps": B.breakeven_bps(v)}
         for k, v in runs.items()}
table["ew_long"] = perf(ew_r)
table["btc_long"] = perf(btc)
table[f"{chosen}_voltarget_only"] = perf(over_vt["net"])

sweep = []
for c in SETUP["costs"]["sweep_bps"]:
    row = {"cost_bps": c}
    for k in ["rule", "ridge", "lgbm"]:
        r = runs[k]
        row[k] = perf(r["gross"] - r["turnover"] * c / 1e4)["sharpe"]
    sweep.append(row)
sweep = pd.DataFrame(sweep)
sweep.to_csv(OUT / "cost_sweep.csv", index=False)
be = B.breakeven_bps(strat)
zone = "硬底線（< 1 倍成本）" if be < COST_BPS else ("灰色地帶（1–2 倍）" if be < 2 * COST_BPS else "舒適區（> 2 倍）")

# components: price vs funding
comp = dict(price_pnl_ann=float((strat["gross"] - strat["funding_pnl"]).mean() * 365),
            funding_pnl_ann=float(strat["funding_pnl"].mean() * 365),
            cost_ann=float((strat["turnover"] * COST_BPS / 1e4).mean() * 365))

# DSR: N from the ledger (+ the two variants below, logged first), sigma from all backtested variants
log_run("allocator", "equal_vs_invvol", {"score": chosen, "invvol": "rvol_20d"}, "2021-2024 validation", "portfolio",
        {"equal": table[chosen], "inv_vol": table[f"{chosen}_invvol"]}, "report both; keep equal (setup)", n_configs=1)
log_run("overlay", "voltarget20_plus_ladder", SETUP["portfolio_extras"], "2021-2024 validation", "portfolio",
        {"no_overlay": table[chosen], "overlay": table[f"{chosen}_overlay"]}, "report both", n_configs=1)
N = n_trials()
sr_daily = [runs[k]["net"].mean() / runs[k]["net"].std() for k in runs]
dsr = deflated_sharpe(strat["net"], N, float(np.std(sr_daily, ddof=1)))
mtrl = min_track_record_years(table[chosen]["sharpe"])

ic = mc["summary"][chosen]
falsified = {"ic_ci_contains_0": bool(ic["lo"] <= 0 <= ic["hi"]),
             "net_sharpe_le_0": bool(table[chosen]["sharpe"] <= 0)}

# ---------- figures
lab = {"rule": "規則 -funding_z", "ridge": "Ridge", "lgbm": "LightGBM"}
fig, ax = plt.subplots(figsize=(9, 4))
for k, c in [("rule", "#1f4e9c"), ("ridge", "#2e8b57"), ("lgbm", "#e07020")]:
    ax.plot((1 + runs[k]["net"]).cumprod(), label=f"{lab[k]}（淨，7 bp）" + (" ★採用" if k == chosen else ""), color=c,
            lw=2 if k == chosen else 1)
ax.plot((1 + over_full["net"]).cumprod(), label=f"{lab[chosen]} + overlay", color="purple", ls="--", lw=1)
ax.plot((1 + ew_r).cumprod(), label="被動：等權做多", color="gray", lw=1)
ax.plot((1 + btc).cumprod(), label="BTC 做多", color="goldenrod", lw=.8, alpha=.7)
ax.set_yscale("log"); ax.set_title("圖 1　權益曲線（驗證期 2021-2024，淨值，log 尺度）"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "fig_equity.png", dpi=150); plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
for k, c in [("rule", "#1f4e9c"), ("ridge", "#2e8b57"), ("lgbm", "#e07020")]:
    axes[0].plot(sweep["cost_bps"], sweep[k], marker="o", label=lab[k], color=c)
axes[0].axvline(COST_BPS, c="r", ls="--", lw=1, label="假設成本 7 bp")
axes[0].axhline(0, c="k", lw=.6); axes[0].set_xlabel("每邊成本（bp）"); axes[0].set_ylabel("淨 Sharpe")
axes[0].set_title("成本掃描"); axes[0].legend(fontsize=8)
g, n = table[chosen]["gross_sharpe"], table[chosen]["sharpe"]
axes[1].bar(["毛 Sharpe", "淨 Sharpe（7 bp）", "+ overlay"], [g, n, table[f"{chosen}_overlay"]["sharpe"]],
            color=["#1f4e9c", "#c0392b", "purple"])
axes[1].axhline(0, c="k", lw=.6); axes[1].set_title(f"圖 3　毛到淨（{lab[chosen]}）；損益兩平 {be:.1f} bp/邊")
fig.tight_layout(); fig.savefig(OUT / "fig_cost_sweep.png", dpi=150); plt.close(fig)

daily = pd.DataFrame({f"{k}_{c}": runs[k][c] for k in ["rule", "ridge", "lgbm", f"{chosen}_invvol"] for c in ["gross", "turnover"]})
daily["overlay_net"] = over_full["net"]; daily["overlay_scale"] = over_full["scale"]
daily["ew_long"] = ew_r; daily["btc_long"] = btc
daily.reset_index(names="date").to_parquet(OUT / "backtest_daily.parquet", index=False)
latest_w = W_cache[chosen].iloc[-1]
res = dict(chosen=chosen, window=[str(start.date()), str(end.date())], table=table, sweep=sweep.to_dict("records"),
           breakeven_bps=be, breakeven_zone=zone, components=comp, dsr=dsr, min_track_record_years=mtrl,
           n_trials=N, falsified=falsified, cost_bps=COST_BPS,
           flat_days=int((strat["n_names"] == 0).sum()),
           invvol_vs_equal=dict(d_sharpe=table[f"{chosen}_invvol"]["sharpe"] - table[chosen]["sharpe"],
                                hhi_equal=float((W_cache[chosen] ** 2).sum(axis=1)[strat["n_names"] > 0].mean()),
                                hhi_invvol=float((W_cache[f"{chosen}_invvol"] ** 2).sum(axis=1)[strat["n_names"] > 0].mean())),
           last_weights={k: float(v) for k, v in latest_w[latest_w != 0].items()})
(OUT / "backtest.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
log_run("backtest", chosen, {"cost_bps": COST_BPS, "k": 3}, "2021-2024 validation", "cost",
        {"net_sharpe": table[chosen]["sharpe"], "gross_sharpe": table[chosen]["gross_sharpe"], "breakeven_bps": be,
         "dsr": dsr["dsr"], "falsified": falsified}, "evaluate falsification", counts_as_trial=False, n_configs=0,
        note="evaluation of the adopted model; configs already counted")
print(json.dumps({k: res[k] for k in ["chosen", "breakeven_bps", "dsr", "n_trials", "falsified"]}, default=float, indent=1))
print(pd.DataFrame(table).T[["sharpe", "sharpe_lo", "sharpe_hi", "ann_ret", "max_dd"]].round(3))
