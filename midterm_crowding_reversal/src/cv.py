"""Walk-forward folds: 16 calendar quarters 2021Q1-2024Q4, expanding train, 1-day purge.

The label of decision date t ends at t+1 01:00, so the last training date must be at least
one day before the validation start; with purge_days=1 the train set ends at val_start - 2d.
"""

from __future__ import annotations

import pandas as pd

from src.config import SETUP

V = SETUP["validation"]


def make_folds(first_val: str = V["first_val"], last_val: str = V["last_val"],
               purge_days: int = V["purge_days"]) -> pd.DataFrame:
    starts = pd.date_range(first_val, last_val, freq="QS", tz="UTC")
    rows = []
    for i, s in enumerate(starts, 1):
        e = min(s + pd.offsets.QuarterEnd(0), pd.Timestamp(last_val, tz="UTC"))
        rows.append(dict(fold=i, train_start=pd.Timestamp("2020-01-01", tz="UTC"),
                         train_end=s - pd.Timedelta(days=purge_days + 1), val_start=s, val_end=e))
    return pd.DataFrame(rows)


def inner_split(train_dates: pd.Series, frac: float = 0.2):
    """Last 20% of a training window's dates is the inner validation set (with the same purge)."""
    d = pd.DatetimeIndex(sorted(train_dates.unique()))
    cut = d[int(len(d) * (1 - frac))]
    return cut - pd.Timedelta(days=V["purge_days"] + 1), cut
