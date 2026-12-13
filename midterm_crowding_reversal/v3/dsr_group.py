"""Deflated Sharpe of the frozen v3 strategy with the group-level trial count.

A teammate built a separate v3 version (not submitted; its code is not in this repo). Its report draft
(2026-12-13) records 94 v3 trials on the same 2021-2024 validation data (experiment A 82, experiment B 12).
Those were searches by the same group on the same data, so they are added here as a sensitivity.
The 94 is taken from that draft and could not be verified.

    python midterm_crowding_reversal/v3/dsr_group.py   -> v3/outputs/dsr_group.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PARALLEL_TRIALS = 94          # from the teammate's report draft of 2026-12-13 (A 82 + B 12), unverified
OUR_GRID_EXTRA = 2 * (8 + 8 - 2)  # our conservative count: every Ridge alpha and LightGBM grid point of experiment A


def main():
    rj = json.loads((lib.OUT / "research.json").read_text(encoding="utf-8"))
    sr_std = float(np.std(np.array(list(rj["candidates_sr_ann"].values())) / np.sqrt(365), ddof=1))
    val = pd.read_parquet(lib.OUT / "final" / "bt_v3_val.parquet")["net"]
    hold = pd.read_parquet(lib.OUT / "final" / "bt_v3_holdout.parquet")["net"]
    n_ledger = lib.n_trials()
    counts = {"ledger": n_ledger, "group": n_ledger + PARALLEL_TRIALS, "group_conservative": n_ledger + PARALLEL_TRIALS + OUR_GRID_EXTRA}
    out = {"parallel_trials": PARALLEL_TRIALS, "source": "teammate's report draft 2026-12-13 (unverified)",
           "counts": counts,
           "val": {k: lib.deflated_sharpe(val, n, sr_std) for k, n in counts.items()},
           "holdout": {k: lib.deflated_sharpe(hold, n, sr_std) for k, n in counts.items()}}
    lib.jdump(out, lib.OUT / "dsr_group.json")
    for k in counts:
        print(k, counts[k], "val DSR", round(out["val"][k]["dsr"], 3), "SR0", round(out["val"][k]["sr0_ann"], 2),
              "| holdout DSR", round(out["holdout"][k]["dsr"], 3))


if __name__ == "__main__":
    main()
