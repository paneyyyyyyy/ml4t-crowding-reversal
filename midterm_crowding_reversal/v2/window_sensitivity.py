"""Sensitivity of the funding-crowding window (1/3/7/14/30 days). 7 was pre-declared; this does NOT reselect."""
import sys, json, numpy as np, pandas as pd
sys.argv = ["x", "research"]
exec(open("v2_strategy.py").read().split("if __name__")[0])
p = load(True)
g = p.sort_values(["symbol","date"]).groupby("symbol")["funding_day"]
out = {}
for n in [1, 3, 7, 14, 30]:
    p["SW"] = g.transform(lambda s: s.rolling(n, min_periods=max(1, int(np.ceil(0.7*n)))).mean())
    p["S1"] = p["SW"]
    ic = step0(p, VAL0, VAL1)["S1"]; ic25 = step0(p, OOS0, OOS1 - pd.Timedelta(days=7))["S1"]
    bv = simulate(p, "SW", "C2", "R", VAL0, VAL1); bo = simulate(p, "SW", "C2", "R", OOS0, OOS1)
    pv, po = perf(bv), perf(bo)
    out[n] = dict(ic=ic["mean"], lo=ic["lo"], hi=ic["hi"], by_year=ic["by_year"], ic25=ic25["mean"],
                  val_sharpe=pv["net_sharpe"], val_ann=pv["ann_net"], val_turn=pv["ann_turnover"], val_cost=pv["ann_cost"],
                  o25_sharpe=po["net_sharpe"], o25_ann=po["ann_net"])
    print(n, {k: (round(v,3) if isinstance(v,float) else {a:round(b,3) for a,b in v.items()}) for k,v in out[n].items()}, flush=True)
json.dump(out, open("window_sensitivity.json","w"), indent=1, default=float)
