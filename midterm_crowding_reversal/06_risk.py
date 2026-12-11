"""Step 6: risk. VaR/CVaR by BTC-vol tercile, drawdown anatomy, BTC beta (HAC), stress tests,
regime slices (BTC vol tercile x trend). All on the adopted strategy at 7 bp.

Outputs: risk.json, fig_regimes.png (figure 4), fig_drawdown.png (figure 6)
"""

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

from src import backtest as B
from src.config import COST_BPS, OUT, PROCESSED, SETUP
from src.metrics import perf

bt = json.loads((OUT / "backtest.json").read_text(encoding="utf-8"))
chosen = bt["chosen"]
daily = pd.read_parquet(OUT / "backtest_daily.parquet").set_index("date")
net = daily[f"{chosen}_gross"] - daily[f"{chosen}_turnover"] * COST_BPS / 1e4
pan = pd.read_parquet(PROCESSED / "panel.parquet")
btc = pan[pan["symbol"] == "BTCUSDT"].set_index("date")
reg = pd.DataFrame({"terc": btc["btc_rvol_tercile"], "btc_hold": btc["ret_long_simple"],
                    # trend known at t: BTC 30d log return through day t-1
                    "trend": btc["logret"].rolling(30, min_periods=20).sum()}).reindex(net.index)
reg["trend_lab"] = np.where(reg["trend"] > 0, "上漲", "下跌")
terc_lab = {0: "低波動", 1: "中波動", 2: "高波動"}


def var_cvar(r, a=0.05):
    r = r.dropna()
    v = r.quantile(a)
    return float(-v), float(-r[r <= v].mean())


tail = {"全部": var_cvar(net)}
for k, g in net.groupby(reg["terc"]):
    tail[terc_lab[int(k)]] = var_cvar(g)

eq = (1 + net).cumprod()
dd = eq / eq.cummax() - 1
trough = dd.idxmin()
peak = eq[:trough].idxmax()
rec = eq[trough:][eq[trough:] >= eq[peak]]
dd_anat = dict(depth=float(dd.min()), peak=str(peak.date()), trough=str(trough.date()),
               duration_days=int((trough - peak).days),
               recovered=str(rec.index[0].date()) if len(rec) else "未恢復",
               recovery_days=int((rec.index[0] - trough).days) if len(rec) else None)

X = sm.add_constant(reg["btc_hold"].fillna(0))
ols = sm.OLS(net, X).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
beta = dict(beta=float(ols.params["btc_hold"]), lo=float(ols.conf_int().loc["btc_hold", 0]),
            hi=float(ols.conf_int().loc["btc_hold", 1]))
roll_beta = net.rolling(60).cov(reg["btc_hold"]) / reg["btc_hold"].rolling(60).var()

stress = {}
for lab, (a, b) in {"2022-05 LUNA": ("2022-05-01", "2022-05-31"), "2022-11 FTX": ("2022-11-01", "2022-11-30")}.items():
    s = net[a:b]
    stress[lab] = dict(total=float((1 + s).prod() - 1), worst_day=float(s.min()), btc=float((1 + reg["btc_hold"][a:b]).prod() - 1))
spread3 = COST_BPS + 2 * SETUP["costs"]["half_spread_bps"]
r3 = daily[f"{chosen}_gross"] - daily[f"{chosen}_turnover"] * spread3 / 1e4
stress["價差 x3（每邊 %d bp）" % spread3] = perf(r3)

slices = []
for (t, tr), g in net.groupby([reg["terc"], reg["trend_lab"]]):
    p = perf(g)
    slices.append(dict(regime=f"{terc_lab[int(t)]}・{tr}", days=len(g), sharpe=p["sharpe"], ann_ret=p["ann_ret"], max_dd=p["max_dd"]))
slices = pd.DataFrame(slices)

ladder = SETUP["portfolio_extras"]["drawdown_ladder"]
ov = B.apply_overlays(daily[[f"{chosen}_gross", f"{chosen}_turnover"]].rename(
    columns={f"{chosen}_gross": "gross", f"{chosen}_turnover": "turnover"}).assign(n_names=1), COST_BPS, vol_target=None)
trig = {k: int((ov["base_dd"] <= -v).sum()) for k, v in ladder.items()}
first_trig = {k: (str(ov.index[ov["base_dd"] <= -v][0].date()) if (ov["base_dd"] <= -v).any() else None) for k, v in ladder.items()}

fig, ax = plt.subplots(figsize=(8, 3.6))
cols = ["#c0392b" if s < 0 else "#1f4e9c" for s in slices["sharpe"]]
ax.bar(slices["regime"], slices["sharpe"], color=cols)
for i, r in slices.iterrows():
    ax.text(i, r["sharpe"], f"{r['days']}天\nMDD {r['max_dd']:.0%}", ha="center", va="bottom" if r["sharpe"] >= 0 else "top", fontsize=7)
ax.axhline(0, c="k", lw=.6); ax.set_ylabel("淨 Sharpe"); ax.set_title("圖 4　市場狀態切片：BTC 波動三分位 x 30 日趨勢")
plt.xticks(fontsize=8); fig.tight_layout(); fig.savefig(OUT / "fig_regimes.png", dpi=150); plt.close(fig)

fig, axes = plt.subplots(2, 1, figsize=(9, 5), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
axes[0].fill_between(dd.index, dd, 0, color="#c0392b", alpha=.4)
for k, v in ladder.items():
    axes[0].axhline(-v, ls="--", lw=.8, c="k")
    axes[0].text(dd.index[0], -v, {"warn": "警示 5%", "halve": "減半 10%", "stop": "停止 15%", "flat": "平倉 20%"}[k], fontsize=7, va="bottom")
axes[0].set_title("圖 6　回撤與停損階梯門檻（7 bp 淨值，無 overlay）"); axes[0].set_ylabel("回撤")
axes[1].plot(roll_beta, c="#1f4e9c", lw=1); axes[1].axhline(0, c="k", lw=.6); axes[1].set_ylabel("60 日 BTC beta")
fig.tight_layout(); fig.savefig(OUT / "fig_drawdown.png", dpi=150); plt.close(fig)

res = dict(chosen=chosen, var_cvar_95=tail, drawdown=dd_anat, beta_hac=beta, stress=stress,
           regime_slices=slices.to_dict("records"), ladder_days_breached=trig, ladder_first_breach=first_trig)
(OUT / "risk.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
pd.DataFrame({"dd": dd, "roll_beta": roll_beta}).reset_index(names="date").to_parquet(OUT / "risk_daily.parquet", index=False)
print(json.dumps(res, indent=1, ensure_ascii=False, default=float)[:2500])
