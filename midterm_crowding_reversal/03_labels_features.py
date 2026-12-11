"""Step 3: labels, feature table, five-gate triage, and DAG checks for the top three features.

Triage verdicts are reported; they do not drop features (the model inputs were fixed in
setup.yaml), except the pre-registered |rho| > 0.8 de-duplication, which uses no returns.
Outputs: outputs/triage.csv, triage.json, model_panel.parquet, heatmap.parquet, fig_triage_ic.png
"""

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm, spearmanr

from src.config import FEATURES, OUT, PROCESSED, SETUP, STATE_FEATURES, research_only
from src.cv import make_folds
from src.features import MARKET_LEVEL, model_matrix
from src.labels import demean_label
from src.ledger import log_run
from src.metrics import daily_ic, ic_summary, newey_west

panel = research_only(pd.read_parquet(PROCESSED / "panel.parquet"))
panel = panel.sort_values(["symbol", "date"]).reset_index(drop=True)
mask = panel["tradable"]
panel["y"] = demean_label(panel, mask)

# forward 3 and 7 day funding-adjusted returns for the IC decay check
g = panel.groupby("symbol")["ret_long"]
for h in (3, 7):
    fwd = sum(g.shift(-k) for k in range(h))
    panel[f"y{h}"] = (fwd - fwd.where(mask).groupby(panel["date"]).transform("mean")).where(mask)

X = model_matrix(panel, FEATURES)
D = pd.concat([panel[["date", "symbol", "y", "y3", "y7", "tradable", "ret_long",
                      "logret", "btc_ret", "funding_z_30d", "rvol_20d", "ret_long_simple", "btc_rvol_tercile"]].rename(
                          columns={"funding_z_30d": "funding_z_30d_raw", "btc_rvol_tercile": "btc_tercile_raw"}), X], axis=1)
D = D[D["tradable"]].copy()
folds = make_folds()
folds.to_csv(OUT / "folds.csv", index=False)

# ---------- pre-registered de-duplication (feature-feature only)
sym_feats = [c for c in FEATURES if c not in MARKET_LEVEL]
rho = D[sym_feats].corr(method="spearman")
dropped = []
for i, a in enumerate(sym_feats):
    for b in sym_feats[i + 1:]:
        if abs(rho.loc[a, b]) > 0.8 and b not in dropped and a not in dropped:
            dropped.append(b)
model_feats = [f for f in FEATURES if f not in dropped]

# ---------- triage
val = D[D["date"] >= folds["val_start"].min()]


def shifted_ic(feat, lag):
    s = D.pivot(index="date", columns="symbol", values=feat).shift(lag).stack().rename("fs")
    d = D.set_index(["date", "symbol"]).join(s).reset_index()
    return daily_ic(d, "fs", "y").mean()


rows, ics = [], {}
for f in FEATURES:
    if f in MARKET_LEVEL:
        rows.append(dict(feature=f, role="狀態", verdict="STATE", note="全市場同值，不做橫斷面 IC；用於狀態切片"))
        continue
    ic = daily_ic(val, f, "y")
    ics[f] = ic
    s = ic_summary(ic, folds)
    nw = newey_west(ic)
    p = 2 * (1 - norm.cdf(abs(nw["t"])))
    ic3, ic7 = daily_ic(val, f, "y3").mean(), daily_ic(val, f, "y7").mean()
    pl5, pl21 = shifted_ic(f, 5), shifted_ic(f, 21)
    # shape: quintile means, sign-aligned
    q = val[[f, "date", "y"]].dropna().copy()
    q["q"] = q.groupby("date")[f].rank(pct=True).mul(5).clip(upper=4.999).astype(int)
    qm = q.groupby("q")["y"].mean()
    mono = abs(spearmanr(qm.index, qm.values).correlation) >= 0.9
    # feasibility: top3/bottom3 by the feature, sign set by its IC
    sign = 1 if s["ic"] >= 0 else -1
    spreads, turns, prev = [], [], set()
    for dt, gg in val.groupby("date"):
        gg = gg.dropna(subset=[f]).sort_values(f)
        if len(gg) < 8:
            continue
        top, bot = gg.iloc[-3:], gg.iloc[:3]
        spreads.append(sign * (top["y"].mean() - bot["y"].mean()) / 2)
        cur = set(top["symbol"]) | {"-" + x for x in bot["symbol"]}
        turns.append(len(cur - prev) / 6)
        prev = cur
    spread_bp = float(np.mean(spreads) * 1e4)
    turnover = float(np.mean(turns))
    rows.append(dict(feature=f, role="訊號" if f in SETUP["features"]["signal"] else "狀態",
                     ic=s["ic"], lo=s["lo"], hi=s["hi"], t=s["t"], p=p, icir=s["icir"],
                     pos_fold_share=s["pos_fold_share"], ic_3d=ic3, ic_7d=ic7,
                     placebo_5d=pl5, placebo_21d=pl21, quintile_means_bp=(qm * 1e4).round(1).tolist(),
                     monotonic=bool(mono), spread_bp_per_day=spread_bp, daily_name_turnover=turnover,
                     dedup_dropped=f in dropped))
tri = pd.DataFrame(rows)
sig = tri["verdict"].isna() if "verdict" in tri else pd.Series(True, index=tri.index)
t = tri[sig].copy()
# Benjamini-Hochberg over the features that got a p-value
order = t["p"].rank(method="first")
m = len(t)
bh = (t["p"] * m / order).sort_values(ascending=False).cummin().reindex(t.index).clip(upper=1)
t["bh_q"] = bh
cost_rt = 2 * SETUP["costs"]["per_side_bps"]
gate1 = (t["placebo_5d"].abs() < t["ic"].abs() / 2) & (t["placebo_21d"].abs() < t["ic"].abs() / 2)
gate2 = ~((t["lo"] <= 0) & (t["hi"] >= 0))
gate3 = t["monotonic"]
gate4 = t["spread_bp_per_day"] > 2 * cost_rt * t["daily_name_turnover"]
gate5 = t["bh_q"] < 0.05
t["g1_correct"], t["g2_relation"], t["g3_shape"], t["g4_feasible"], t["g5_multiple"] = gate1, gate2, gate3, gate4, gate5
allpass = gate1 & gate2 & gate3 & gate4 & gate5
t["verdict"] = np.where(allpass, "PROCEED", np.where(~gate2 & ~gate5, "STOP", "REVISE"))
tri = pd.concat([t, tri[~sig]], ignore_index=True)
tri.to_csv(OUT / "triage.csv", index=False, encoding="utf-8-sig")

# ---------- DAG checks for the top three by |t|
top3 = t.reindex(t["t"].abs().sort_values(ascending=False).index)["feature"].head(3).tolist()
beta = (D.sort_values("date").groupby("symbol", group_keys=False)
          .apply(lambda x: x["logret"].rolling(30, min_periods=20).cov(x["btc_ret"]) /
                 x["btc_ret"].rolling(30, min_periods=20).var()))
D["beta_30d"] = beta
btc_hold = D[D["symbol"] == "BTCUSDT"].set_index("date")["ret_long"]
D["y_bc"] = D["ret_long"] - D["beta_30d"] * D["date"].map(btc_hold)
D["y_bc"] = D["y_bc"] - D.groupby("date")["y_bc"].transform("mean")
dag = []
for f in top3:
    v = D[D["date"] >= folds["val_start"].min()]
    bc = daily_ic(v, f, "y_bc").mean()
    by_reg = {int(k): float(daily_ic(gg, f, "y").mean()) for k, gg in v.dropna(subset=["btc_tercile_raw"]).groupby("btc_tercile_raw")}
    row = t.set_index("feature").loc[f]
    dag.append(dict(feature=f, ic=row["ic"], placebo_5d=row["placebo_5d"], placebo_21d=row["placebo_21d"],
                    ic_btc_beta_controlled=bc, ic_by_btc_vol_tercile=by_reg,
                    same_sign_all_regimes=len({np.sign(x) for x in by_reg.values()}) == 1,
                    event_alignment="N/A（非事件型特徵）"))

# ---------- figure: daily IC with HAC CI per feature
fig, ax = plt.subplots(figsize=(8, 4))
tt = t.sort_values("ic")
ax.barh(tt["feature"], tt["ic"], xerr=[tt["ic"] - tt["lo"], tt["hi"] - tt["ic"]], color="#1f4e9c", alpha=.8)
ax.axvline(0, c="k", lw=.8); ax.set_xlabel("驗證期每日 Spearman IC（Newey-West 95% CI）")
ax.set_title("特徵篩選：單一特徵的預測力")
fig.tight_layout(); fig.savefig(OUT / "fig_triage_ic.png", dpi=150); plt.close(fig)

# ---------- saved inputs for the next steps and the dashboard
D.to_parquet(OUT / "model_panel.parquet", index=False)
panel.loc[panel["tradable"], ["date", "symbol", "funding_z_30d", "funding_day", "premium_mean_1d"]].to_parquet(
    OUT / "heatmap.parquet", index=False)
res = dict(model_features=model_feats, dedup_dropped=dropped, dedup_rho=rho.round(3).to_dict(), top3=top3, dag=dag,
           n_val_days=int(val["date"].nunique()), label_overlap="1 天標籤、每日決策，不重疊",
           triage=tri.to_dict("records"))
(OUT / "triage.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
log_run("feature_set", "triage_12", {"features": FEATURES, "state": STATE_FEATURES, "gates": 5,
                                     "label": "24h 01:00->01:00 incl. funding"},
        "2021-2024 validation", "signal",
        {r["feature"]: round(r["ic"], 4) for r in t.to_dict("records")} | {"verdicts": t.set_index("feature")["verdict"].to_dict()},
        "report verdicts; model inputs fixed by setup (dedup only)", counts_as_trial=True, n_configs=len(t))
print(t[["feature", "ic", "lo", "hi", "bh_q", "placebo_5d", "placebo_21d", "verdict"]].to_string())
print("dropped:", dropped, "top3:", top3)
