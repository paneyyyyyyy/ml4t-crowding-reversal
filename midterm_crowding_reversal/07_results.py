"""Step 7: headline table (validation column; holdout column filled by 08_holdout.py), figure 2
(rolling 90-day IC), and the Ch.20 outcome classification.

Outputs: results.json, fig_rolling_ic.png
"""

import json

import matplotlib.pyplot as plt
import pandas as pd

from src.config import OUT
from src.metrics import daily_ic

J = lambda n: json.loads((OUT / n).read_text(encoding="utf-8"))  # noqa: E731
mc, bt, rk = J("model_comparison.json"), J("backtest.json"), J("risk.json")
chosen = bt["chosen"]
P = pd.read_parquet(OUT / "wf_predictions.parquet")
ic = daily_ic(P, chosen, "y")
roll = ic.rolling(90, min_periods=60).mean()

fig, ax = plt.subplots(figsize=(9, 3.4))
ax.plot(roll, c="#1f4e9c"); ax.axhline(0, c="k", lw=.8)
ax.axhline(ic.mean(), c="gray", ls="--", lw=.8, label=f"全期平均 {ic.mean():+.3f}")
ax.fill_between(roll.index, roll, 0, where=roll < 0, color="#c0392b", alpha=.3)
ax.set_title(f"圖 2　滾動 90 天 IC（{chosen}）"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "fig_rolling_ic.png", dpi=150); plt.close(fig)
pd.DataFrame({"date": roll.index, "roll_ic": roll.values, "ic": ic.reindex(roll.index).values}).to_parquet(
    OUT / "rolling_ic.parquet", index=False)

s, t = mc["summary"][chosen], bt["table"]
ci0 = s["lo"] <= 0 <= s["hi"]
gross_pos, net_pos = t[chosen]["gross_sharpe"] > 0, t[chosen]["sharpe"] > 0
if ci0:
    pattern = "始終無法確定（IC 信賴區間包含 0）"
elif gross_pos and not net_pos:
    pattern = "只有在成本前為正（扣成本後消失）"
elif net_pos:
    pattern = "驗證期維持（待 holdout 確認）"
else:
    pattern = "衰退或翻號"
summary = dict(
    chosen=chosen,
    signal=dict(ic=s["ic"], lo=s["lo"], hi=s["hi"], icir=s["icir"], pos_fold_share=s.get("pos_fold_share")),
    portfolio=dict(gross_sharpe=t[chosen]["gross_sharpe"], max_dd=t[chosen]["max_dd"],
                   ann_turnover=t[chosen]["ann_turnover"], bench_ew_sharpe=t["ew_long"]["sharpe"],
                   rule_sharpe=t["rule"]["sharpe"]),
    cost=dict(net_sharpe=t[chosen]["sharpe"], lo=t[chosen]["sharpe_lo"], hi=t[chosen]["sharpe_hi"],
              breakeven_bps=bt["breakeven_bps"], zone=bt["breakeven_zone"]),
    risk=dict(overlay_sharpe=t[f"{chosen}_overlay"]["sharpe"], overlay_mdd=t[f"{chosen}_overlay"]["max_dd"]),
    inference=dict(dsr=bt["dsr"]["dsr"], n_trials=bt["n_trials"], mtrl_years=bt["min_track_record_years"]),
    pattern_validation=pattern, falsified=bt["falsified"], worst_regime=min(rk["regime_slices"], key=lambda r: r["sharpe"]),
)
(OUT / "results.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
print(json.dumps(summary, indent=1, ensure_ascii=False, default=float))
