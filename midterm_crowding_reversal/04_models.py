"""Step 4: rule -> Ridge -> LightGBM over 16 walk-forward folds; paired comparison, SHAP, conformal.

Adoption rule (protocol.md): a tier is used only if its daily-IC gain over the tier below has a
HAC CI lower bound > 0; otherwise the simpler tier is kept.
Outputs: wf_predictions.parquet, model_comparison.json, fig_ic_by_fold.png, fig_shap.png
"""

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap

from src.config import OUT
from src.cv import make_folds
from src.ledger import log_run
from src.metrics import daily_ic, ic_summary, newey_west
from src.models import ALPHAS, LGB_GRID, fit_fold

D = pd.read_parquet(OUT / "model_panel.parquet")
tri = json.loads((OUT / "triage.json").read_text(encoding="utf-8"))
feats = tri["model_features"]
folds = make_folds()

preds, infos, shap_rows, shap_vals, shap_X, skipped = [], [], [], [], [], []
for fold in folds.itertuples():
    n_train_days = D.loc[(D["date"] <= fold.train_end) & D["y"].notna(), "date"].nunique()
    if n_train_days < 120:   # too little tradable history to fit and inner-validate
        skipped.append(dict(fold=fold.fold, train_days=int(n_train_days)))
        print(f"fold {fold.fold} skipped: {n_train_days} tradable training days", flush=True)
        continue
    r = fit_fold(D, feats, fold)
    preds.append(r["pred"]); infos.append(r["info"])
    sv = shap.TreeExplainer(r["gbm"]).shap_values(r["Xv"])
    shap_rows.append(dict(fold=fold.fold, **dict(zip(feats, np.abs(sv).mean(0)))))
    shap_vals.append(sv); shap_X.append(r["Xv"].to_numpy())
    print(f"fold {fold.fold:2d} {fold.val_start.date()} alpha={r['info']['ridge_alpha']:g} "
          f"lgbm={r['info']['lgbm_params']} iters={r['info']['lgbm_iters']}", flush=True)

P = pd.concat(preds).merge(D[["date", "symbol", "y"]], on=["date", "symbol"], how="left")
P.to_parquet(OUT / "wf_predictions.parquet", index=False)

ic = {m: daily_ic(P, m, "y") for m in ["rule", "ridge", "lgbm"]}
summary = {m: ic_summary(s, folds) for m, s in ic.items()}
paired = {}
for a, b in [("ridge", "rule"), ("lgbm", "ridge"), ("lgbm", "rule")]:
    d = (ic[a] - ic[b]).dropna()
    nw = newey_west(d)
    paired[f"{a}-{b}"] = dict(d_ic=nw["mean"], lo=nw["lo"], hi=nw["hi"])
chosen = "rule"
if paired["ridge-rule"]["lo"] > 0:
    chosen = "ridge"
    if paired["lgbm-ridge"]["lo"] > 0:
        chosen = "lgbm"
elif paired["lgbm-rule"]["lo"] > 0 and paired["lgbm-ridge"]["lo"] > 0:
    chosen = "lgbm"

by_fold = []
for f in folds.itertuples():
    row = dict(fold=f.fold, val_start=str(f.val_start.date()))
    for m, s in ic.items():
        nw = newey_west(s[(s.index >= f.val_start) & (s.index <= f.val_end)])
        row |= {f"{m}_ic": nw["mean"], f"{m}_lo": nw["lo"], f"{m}_hi": nw["hi"]}
    by_fold.append(row)
bf = pd.DataFrame(by_fold)
bf.to_csv(OUT / "wf_ic_by_fold.csv", index=False)

fig, axes = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
for ax, m, lab in zip(axes, ["rule", "ridge", "lgbm"], ["規則 -funding_z_30d", "Ridge", "LightGBM"]):
    ax.bar(bf["fold"], bf[f"{m}_ic"], color=np.where(bf[f"{m}_ic"] > 0, "#1f4e9c", "#c0392b"))
    ax.errorbar(bf["fold"], bf[f"{m}_ic"], yerr=[bf[f"{m}_ic"] - bf[f"{m}_lo"], bf[f"{m}_hi"] - bf[f"{m}_ic"]],
                fmt="none", ecolor="gray", lw=1)
    s = summary[m]
    ax.axhline(s["ic"], c="k", ls="--", lw=1)
    ax.axhspan(s["lo"], s["hi"], color="gray", alpha=.15)
    ax.axhline(0, c="k", lw=.6); ax.set_title(f"{lab}\nIC {s['ic']:+.3f} [{s['lo']:+.3f}, {s['hi']:+.3f}]")
    ax.set_xlabel("fold（2021Q1-2024Q4）"); ax.set_xticks(range(1, 17, 3))
axes[0].set_ylabel("每日 IC 平均（每 fold，HAC 95%）")
fig.tight_layout(); fig.savefig(OUT / "fig_ic_by_fold.png", dpi=150); plt.close(fig)

SV, SX = np.vstack(shap_vals), np.vstack(shap_X)
shap_df = pd.DataFrame(shap_rows)
direction = {f: float(np.corrcoef(SX[:, i], SV[:, i])[0, 1]) if SX[:, i].std() > 0 else np.nan for i, f in enumerate(feats)}
top_by_fold = shap_df.set_index("fold")[feats].idxmax(axis=1).tolist()
plt.figure()
shap.summary_plot(SV, SX, feature_names=feats, show=False, max_display=len(feats))
plt.title("LightGBM SHAP（16 個驗證 fold 合併；描述性，非因果）", fontsize=10)
plt.tight_layout(); plt.savefig(OUT / "fig_shap.png", dpi=150); plt.close()
pd.DataFrame(SV, columns=feats).assign(**{f"x_{f}": SX[:, i] for i, f in enumerate(feats)}).sample(
    min(4000, len(SV)), random_state=0).to_parquet(OUT / "shap_sample.parquet", index=False)

conf = []
for inf in infos:
    for m, c in inf["conformal"].items():
        conf.append(dict(fold=inf["fold"], model=m, **c))
cdf = pd.DataFrame(conf)
res = dict(features=feats, summary=summary, paired=paired, chosen=chosen, skipped_folds=skipped,
           folds=[{k: v for k, v in i.items() if k not in ("ridge_inner_ic", "lgbm_inner_ic")} for i in infos],
           shap_mean_abs=shap_df[feats].mean().to_dict(), shap_direction=direction, shap_top_by_fold=top_by_fold,
           conformal=cdf.to_dict("records"),
           conformal_summary=cdf.groupby("model")["coverage"].agg(["mean", "min"]).to_dict("index"),
           conformal_low_folds=cdf[cdf["coverage"] < 0.8][["fold", "model", "coverage"]].to_dict("records"))
(OUT / "model_comparison.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float), encoding="utf-8")

W = "2021Q1-2024Q4 WF (16 folds)"
log_run("rule_baseline", "-funding_z_30d", {"score": "-funding_z_30d"}, W, "signal", summary["rule"], "baseline", n_configs=1)
log_run("ridge_alpha", "ridge", {"alphas": ALPHAS.tolist(), "selection": "inner val IC"}, W, "signal",
        summary["ridge"] | {"vs_rule": paired["ridge-rule"]}, "compare vs rule", n_configs=len(ALPHAS))
log_run("lgbm_params", "lightgbm", {"grid": LGB_GRID, "objective": "l1", "max_depth": 3}, W, "signal",
        summary["lgbm"] | {"vs_ridge": paired["lgbm-ridge"]}, f"compare vs ridge; adopted={chosen}", n_configs=len(LGB_GRID))
print(json.dumps({"summary": summary, "paired": paired, "chosen": chosen}, indent=1, default=float))
