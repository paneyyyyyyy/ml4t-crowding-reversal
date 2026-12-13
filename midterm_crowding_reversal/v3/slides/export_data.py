"""Export every number the final slides use (from v3/outputs) into slides/deck_data.json."""
import json
from pathlib import Path
import pandas as pd

V3 = Path(__file__).resolve().parents[1]
F = V3 / "outputs" / "final"
R = json.loads((F / "final.json").read_text(encoding="utf-8"))
RJ = json.loads((V3 / "outputs" / "research.json").read_text(encoding="utf-8"))
IM = json.loads((F / "ic_by_model.json").read_text())
PER = ["val", "y2025", "y2026", "holdout"]


def weekly_eq(nm):
    s = pd.concat([pd.read_parquet(F / f"bt_{nm}_{p}.parquet") for p in PER])["net"]
    eq = (1 + s).cumprod().resample("W-SUN").last()
    return [round(float(x), 4) for x in eq], [d.strftime("%Y-%m-%d") for d in eq.index]


def hold_eq(nm):
    s = pd.read_parquet(F / f"bt_{nm}_holdout.parquet")["net"]
    return [round(float(x), 4) for x in (1 + s).cumprod()], [d.strftime("%m/%d") for d in s.index]


out = dict(perf=R["perf"], ic=R["ic"], risk=R["risk"], overlay=R["overlay"], dsr=R["dsr"], cost=R["cost_sweep"],
           go=R["go"], outcome=R["outcome"], n_trials=R["n_trials"], min_trl=R["min_trl_years"],
           A={h: {m: {k: RJ["A"][h]["stats"][m][k] for k in ["ic", "lo", "hi"]} for m in ["rule", "ridge", "lgbm", "lstm"]} for h in ["h1", "h7"]},
           adopted={h: RJ["A"][h]["adopted"] for h in ["h1", "h7"]},
           B={k: {c: {kk: m[kk] for kk in ["net_sharpe", "h1_sharpe", "h2_sharpe", "ann_turnover", "breakeven_bps"]} for c, m in v["results"].items()} | {"_pick": v["pick"]} for k, v in RJ["B"].items()},
           ic_models=IM, eq={}, hold={})
for nm in ["v3", "ml", "ew", "btc"]:
    out["eq"][nm], out["eq_dates"] = weekly_eq(nm)
    out["hold"][nm], out["hold_dates"] = hold_eq(nm)
b = pd.read_parquet(F / "bt_v3_holdout.parquet")
out["hold_weeks"] = [dict(mon=d.strftime("%m/%d"), names=b.loc[d, "names"]) for d in b.index[b.index.dayofweek == 0]]
out["ablation"] = json.loads((V3 / "outputs" / "ablation.json").read_text(encoding="utf-8"))
out["dsr_group"] = json.loads((V3 / "outputs" / "dsr_group.json").read_text(encoding="utf-8"))
(Path(__file__).parent / "deck_data.json").write_text(json.dumps(out, indent=0, default=float), encoding="utf-8")
print("ok", len(out["eq_dates"]), len(out["hold_dates"]))
