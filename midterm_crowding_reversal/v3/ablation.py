"""Post-holdout diagnostic: 12 features vs 10 (drop mom_7d and vol_z_7d, the two features the midterm triage
marked STOP). Validation 2021-2024 only; never reads a 2025+ row. Does NOT change the frozen v3 spec (the
deployed score is the rule -F7, which uses none of these features).

    python midterm_crowding_reversal/v3/ablation.py   -> v3/outputs/ablation.json

Same walk-forward, labels, models and IC definitions as research.py (experiment A). The F12 run is repeated
here and compared with research.py's saved predictions as a reproducibility check.
Logs 6 trials (Ridge, LightGBM, LSTM x 1-day, 7-day; the rule uses no features) to run_log.csv after the run.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

DROP = ["x_mom_7d", "x_vol_z_7d"]
F12 = list(lib.XCOLS)
F10 = [c for c in F12 if c not in DROP]
ML = ["ridge", "lgbm", "lstm"]


def run(p: pd.DataFrame, cols: list[str], h: int) -> pd.DataFrame:
    lib.XCOLS = cols  # model fitting and sequence building read this module global
    X, _ = lib.build_sequences(p)
    pred, _, _ = lib.walk_forward(p, h, lib.folds(), models=tuple(ML), X_seq=X)
    return pred


def main():
    p = lib.load_research()
    out = {"drop": [c[2:] for c in DROP], "window": "2021Q1-2024Q4 walk-forward (16 folds)",
           "note": "post-holdout diagnostic; does not change the frozen v3 spec", "results": {}, "repro_f12": {}}
    for h in (1, 7):
        y = f"y{h}"
        pf12, pf10 = run(p, F12, h), run(p, F10, h)
        saved = pd.read_parquet(lib.OUT / f"wf_pred_h{h}.parquet")
        key = ["date", "symbol"]
        for m in ML:
            a = pf12[key + [m]].merge(saved[key + [m]], on=key, suffixes=("", "_saved"))
            out["repro_f12"][f"h{h}_{m}"] = float(np.nanmax(np.abs(a[m] - a[m + "_saved"])))
            d12 = pf12[key + [m]].merge(p[key + ["u_all", y]], on=key)
            d10 = pf10[key + [m]].merge(p[key + ["u_all", y]], on=key)
            ic12 = lib.ic_series(d12, m, y, mondays=(h == 7))
            ic10 = lib.ic_series(d10, m, y, mondays=(h == 7))
            s12, s10, sd = lib.nw(ic12), lib.nw(ic10), lib.nw((ic12 - ic10).dropna())
            out["results"][f"h{h}_{m}"] = dict(ic_f12=s12["mean"], lo_f12=s12["lo"], hi_f12=s12["hi"],
                                               ic_f10=s10["mean"], lo_f10=s10["lo"], hi_f10=s10["hi"],
                                               d_ic=sd["mean"], d_lo=sd["lo"], d_hi=sd["hi"], n=sd["n"])
            print(f"h={h} {m:5s} F12 {s12['mean']:+.4f}  F10 {s10['mean']:+.4f}  F12-F10 {sd['mean']:+.4f} "
                  f"[{sd['lo']:+.4f}, {sd['hi']:+.4f}]  repro max|diff| {out['repro_f12'][f'h{h}_{m}']:.2e}", flush=True)
    lib.XCOLS = F12
    for k, r in out["results"].items():
        h, m = k.split("_")
        lib.log_run("v3_posthoc_ablation", f"y{h[1]}_{m}_F12_vs_F10", dict(label=f"y{h[1]}", model=m, drop=out["drop"]),
                    "2021Q1-2024Q4 WF (16 folds)", "signal", r, "diagnostic only; frozen spec unchanged", True, 1,
                    note="run after the holdout was opened; validation data only")
    # DSR of the frozen strategy's validation returns with the updated trial count
    rj = json.loads((lib.OUT / "research.json").read_text(encoding="utf-8"))
    sr_std = float(np.std(np.array(list(rj["candidates_sr_ann"].values())) / np.sqrt(365), ddof=1))
    bt = pd.read_parquet(lib.OUT / "final" / "bt_v3_val.parquet")
    n = lib.n_trials()
    out["dsr_after"] = lib.deflated_sharpe(bt["net"], n, sr_std)
    out["dsr_after_conservative"] = lib.deflated_sharpe(bt["net"], n + 2 * (8 + 8 - 2), sr_std)
    lib.jdump(out, lib.OUT / "ablation.json")
    print("trials now", n, "DSR", round(out["dsr_after"]["dsr"], 3), "conservative", round(out["dsr_after_conservative"]["dsr"], 3))


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
