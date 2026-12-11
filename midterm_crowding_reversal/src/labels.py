"""Execution prices and the funding-adjusted 24h label.

Decision date d means the signal is computed at d 00:00 UTC. The trade fills at the open of
the 01:00 bar on d and exits at the open of the 01:00 bar on d+1. Funding paid while holding
is the sum of the actual settlements in (d 01:00, d+1 01:00], never "3 per day".
Sign: funding > 0 means longs pay shorts, so a long earns price return minus funding.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def exec_prices(hourly: pd.DataFrame) -> pd.DataFrame:
    h = hourly[hourly["timestamp"].dt.hour == 1]
    px = h.assign(date=h["timestamp"].dt.normalize())[["date", "symbol", "open"]]
    px = px.rename(columns={"open": "px_exec"}).sort_values(["symbol", "date"])
    nxt = px.assign(date=px["date"] - pd.Timedelta(days=1)).rename(columns={"px_exec": "px_exec_next"})
    return px.merge(nxt, on=["date", "symbol"], how="left")


def funding_hold(funding: pd.DataFrame) -> pd.DataFrame:
    """Sum of settlements in (d 01:00, d+1 01:00], keyed by decision date d."""
    f = funding.copy()
    # a settlement at T belongs to the holding window that started at the last 01:00 strictly before T
    f["date"] = (f["timestamp"] - pd.Timedelta(hours=1, microseconds=1)).dt.normalize()
    out = f.groupby(["date", "symbol"]).agg(funding_hold=("funding_rate", "sum"),
                                            n_settlements=("funding_rate", "size")).reset_index()
    return out


def add_labels(panel: pd.DataFrame) -> pd.DataFrame:
    p = panel.copy()
    p["funding_hold"] = p["funding_hold"].fillna(0.0)
    p["ret_price"] = p["px_exec_next"] / p["px_exec"] - 1
    p["ret_long_simple"] = p["ret_price"] - p["funding_hold"]           # for the backtest
    p["ret_long"] = np.log(p["px_exec_next"] / p["px_exec"]) - p["funding_hold"]  # model label
    return p


def demean_label(p: pd.DataFrame, mask: pd.Series) -> pd.Series:
    """Cross-sectional demeaned label among the names tradable that day."""
    y = p["ret_long"].where(mask)
    return y - y.groupby(p["date"]).transform("mean")
