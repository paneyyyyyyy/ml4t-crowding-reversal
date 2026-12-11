"""Research ledger: one row in run_log.csv for every look at results that could change a choice.

Bug fixes are not trials. ``n_configs`` is how many configurations the row tried (a Ridge
alpha sweep is 8), and the Deflated Sharpe uses the sum of ``n_configs`` over rows that
count as trials.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime

import pandas as pd

from src.config import LOG_PATH, SETUP, data_snapshot, git_commit, setup_hash

LOG = LOG_PATH
HEADER = ["run_id", "datetime", "git_commit", "data_snapshot", "setup_version", "setup_sha",
          "trial_family", "trial", "params", "window", "gate", "metrics", "decision",
          "counts_as_trial", "n_configs", "note"]


def log_run(trial_family: str, trial: str, params: dict, window: str, gate: str, metrics: dict,
            decision: str, counts_as_trial: bool = True, n_configs: int = 1, note: str = "") -> str:
    if not LOG.exists():
        LOG.write_text(",".join(HEADER) + "\n", encoding="utf-8")
    with LOG.open(encoding="utf-8") as f:
        n = sum(1 for _ in f) - 1
    run_id = f"R{n + 1:03d}"
    row = dict(run_id=run_id, datetime=datetime.now().isoformat(timespec="seconds"),
               git_commit=git_commit(), data_snapshot=data_snapshot(),
               setup_version=SETUP["setup_version"], setup_sha=setup_hash(),
               trial_family=trial_family, trial=trial, params=json.dumps(params, ensure_ascii=False),
               window=window, gate=gate, metrics=json.dumps(metrics, ensure_ascii=False, default=float),
               decision=decision, counts_as_trial=counts_as_trial, n_configs=n_configs, note=note)
    with LOG.open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=HEADER).writerow(row)
    return run_id


def n_trials() -> int:
    df = pd.read_csv(LOG)
    df = df[df["counts_as_trial"].astype(str) == "True"]
    return int(df["n_configs"].sum())
