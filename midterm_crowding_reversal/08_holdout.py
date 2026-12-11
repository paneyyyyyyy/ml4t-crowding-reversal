"""Step 8: open the 2025 holdout ONCE, with the frozen spec, and only with the owner's approval.

    python 08_holdout.py --i-have-approval

Writes the lock file before reading the sealed rows; a second run is refused. Models are
refit on all research data through 2024-12-30 (purge 1 day) with the hyper-parameters each
tier chose on its last fold; nothing is re-tuned. Outputs: holdout.json, fig_holdout.png.
"""

import json
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import backtest as B
from src.config import COST_BPS, FEATURES, OUT, PROCESSED, open_holdout_once
from src.features import model_matrix
from src.labels import demean_label
from src.ledger import log_run
from src.metrics import daily_ic, ic_summary, perf
from src.models import _lgb, LGB_GRID  # noqa: F401
from sklearn.linear_model import Ridge

if "--i-have-approval" not in sys.argv:
    raise SystemExit("Holdout is sealed. Run with --i-have-approval only after the owner says to open it.")

mc = json.loads((OUT / "model_comparison.json").read_text(encoding="utf-8"))
chosen, feats = mc["chosen"], mc["features"]
last = mc["folds"][-1]

stamp = open_holdout_once()
research = pd.read_parquet(PROCESSED / "panel.parquet")
sealed = pd.read_parquet(PROCESSED / "sealed" / "panel_holdout.parquet")
full = pd.concat([research, sealed], ignore_index=True)
full["y"] = demean_label(full, full["tradable"])
X = model_matrix(full, FEATURES)
D = pd.concat([full[["date", "symbol", "y", "tradable", "ret_long_simple", "ret_price", "funding_hold", "rvol_20d",
                     "funding_z_30d"]].rename(columns={"funding_z_30d": "funding_z_30d_raw"}), X], axis=1)
D = D[D["tradable"]]
hs = pd.Timestamp("2025-01-01", tz="UTC")
tr = D[(D["date"] <= hs - pd.Timedelta(days=2)) & D["y"].notna()]
ho = D[D["date"] >= hs].copy()

ridge = Ridge(alpha=last["ridge_alpha"]).fit(tr[feats].fillna(0), tr["y"])
gbm = _lgb(last["lgbm_params"], last["lgbm_iters"]).fit(tr[feats].fillna(0), tr["y"])
ho["rule"] = -ho["funding_z_30d_raw"]
ho["ridge"] = ridge.predict(ho[feats].fillna(0))
ho["lgbm"] = gbm.predict(ho[feats].fillna(0))

ics = {m: ic_summary(daily_ic(ho, m, "y")) for m in ["rule", "ridge", "lgbm"]}
runs = {m: B.run(ho, m, COST_BPS) for m in ["rule", "ridge", "lgbm"]}
table = {m: perf(r["net"], r["turnover"]) | {"gross_sharpe": perf(r["gross"])["sharpe"],
                                             "breakeven_bps": B.breakeven_bps(r)} for m, r in runs.items()}
ov = B.apply_overlays(runs[chosen], COST_BPS)
table[f"{chosen}_overlay"] = perf(ov["net"])
dates = runs[chosen].index
ew = ho.groupby("date")["ret_long_simple"].mean().reindex(dates).fillna(0)
table["ew_long"] = perf(ew)
table["btc_long"] = perf(ho[ho["symbol"] == "BTCUSDT"].set_index("date")["ret_long_simple"].reindex(dates).fillna(0))
confirm = bool(table[chosen]["sharpe"] > 0 and ics[chosen]["lo"] > 0)

fig, ax = plt.subplots(figsize=(9, 3.6))
for m, c in [("rule", "#1f4e9c"), ("ridge", "#2e8b57"), ("lgbm", "#e07020")]:
    ax.plot((1 + runs[m]["net"]).cumprod(), label=m + (" ★" if m == chosen else ""), color=c, lw=2 if m == chosen else 1)
ax.plot((1 + ew).cumprod(), label="等權做多", color="gray", lw=1)
ax.set_title(f"封存期 2025（只開一次：{stamp}）淨值"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "fig_holdout.png", dpi=150); plt.close(fig)

res = dict(opened_at=stamp, chosen=chosen, ic=ics, table=table, confirmatory_pass=confirm,
           window=[str(dates.min().date()), str(dates.max().date())], refit_params=last)
(OUT / "holdout.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
pd.DataFrame({f"{m}_net": runs[m]["net"] for m in runs} | {"ew_long": ew}).reset_index(names="date").to_parquet(
    OUT / "holdout_daily.parquet", index=False)
log_run("holdout", chosen, {"refit": "all research data, last-fold params"}, "2025 holdout", "holdout",
        {"ic": ics[chosen], "net_sharpe": table[chosen]["sharpe"], "confirm": confirm}, "single look; no further tuning",
        counts_as_trial=False, n_configs=0)
print(json.dumps({"ic": ics[chosen], "net": table[chosen], "confirm": confirm}, indent=1, default=float))
