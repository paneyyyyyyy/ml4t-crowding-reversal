"""The 12 candidate features, each known at the 00:00 UTC decision time of date d.

Calendar day D's bars are those with open time in [D 00:00, D+1 00:00); they have all closed
by D+1 00:00. So the decision on d may use day D = d-1 and earlier (prices, volume, premium)
and funding settlements stamped <= d 00:00 (which includes the 00:00 settlement on d).
Every feature row carries ``available_at``, the latest event time it used.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MARKET_LEVEL = ["btc_rvol_tercile", "funding_dispersion"]   # same value for every symbol on a day


def daily_bars(hourly: pd.DataFrame) -> pd.DataFrame:
    h = hourly.assign(day=hourly["timestamp"].dt.normalize())
    d = h.sort_values("timestamp").groupby(["symbol", "day"]).agg(
        close=("close", "last"), quote_volume=("quote_volume", "sum"), n_bars=("close", "size"),
        last_bar=("timestamp", "max")).reset_index()
    # the decision that may first use day D is D+1
    d["date"] = d["day"] + pd.Timedelta(days=1)
    return d


def daily_premium(prem: pd.DataFrame) -> pd.DataFrame:
    p = prem.assign(day=prem["timestamp"].dt.normalize())
    d = p.groupby(["symbol", "day"]).agg(premium_mean_1d=("premium_index_close", "mean")).reset_index()
    d["date"] = d["day"] + pd.Timedelta(days=1)
    return d[["date", "symbol", "premium_mean_1d"]]


def daily_funding(funding: pd.DataFrame) -> pd.DataFrame:
    """Settlements in (d-1 00:00, d 00:00] summed onto decision d, plus the last settled value."""
    f = funding.sort_values("timestamp").copy()
    f["date"] = (f["timestamp"] - pd.Timedelta(microseconds=1)).dt.normalize() + pd.Timedelta(days=1)
    g = f.groupby(["symbol", "date"]).agg(funding_day=("funding_rate", "sum"),
                                         funding_last=("funding_rate", "last"),
                                         funding_last_time=("timestamp", "max"),
                                         interval_h=("funding_interval_hours", "last")).reset_index()
    return g


def _streak(s: pd.Series) -> pd.Series:
    sign = np.sign(s.fillna(0.0)).to_numpy()
    out = np.zeros(len(sign))
    for i, v in enumerate(sign):
        out[i] = (out[i - 1] + v if i and np.sign(out[i - 1]) == v and v != 0 else v)
    return pd.Series(np.clip(out, -30, 30), index=s.index)


def build_features(hourly: pd.DataFrame, prem: pd.DataFrame, funding: pd.DataFrame) -> pd.DataFrame:
    bars = daily_bars(hourly)
    df = (bars.merge(daily_premium(prem), on=["date", "symbol"], how="left")
              .merge(daily_funding(funding), on=["date", "symbol"], how="left")
              .sort_values(["symbol", "date"]).reset_index(drop=True))
    g = df.groupby("symbol", group_keys=False)
    df["logret"] = g["close"].apply(lambda s: np.log(s / s.shift(1)))
    g = df.groupby("symbol", group_keys=False)

    f_mean = g["funding_day"].apply(lambda s: s.rolling(30, min_periods=20).mean())
    f_std = g["funding_day"].apply(lambda s: s.rolling(30, min_periods=20).std())
    df["funding_z_30d"] = (df["funding_day"] - f_mean) / f_std.replace(0, np.nan)
    df["funding_streak"] = g["funding_day"].apply(_streak)
    df["premium_chg_1d"] = g["premium_mean_1d"].diff()
    df["rev_1d"] = df["logret"]
    df["rvol_7d"] = g["logret"].apply(lambda s: s.rolling(7, min_periods=6).std())
    df["rvol_20d"] = g["logret"].apply(lambda s: s.rolling(20, min_periods=15).std())  # allocator only
    df["mom_7d"] =g["logret"].apply(lambda s: s.rolling(7, min_periods=6).sum()) / (df["rvol_7d"] * np.sqrt(7))
    qv7 = g["quote_volume"].apply(lambda s: s.rolling(7, min_periods=6).mean())
    qv30 = g["quote_volume"].apply(lambda s: s.rolling(30, min_periods=20).mean())
    qv30s = g["quote_volume"].apply(lambda s: s.rolling(30, min_periods=20).std())
    df["vol_z_7d"] = (qv7 - qv30) / qv30s.replace(0, np.nan)
    df["adv_30d"] = qv30

    btc = df[df["symbol"] == "BTCUSDT"].set_index("date")["logret"].rename("btc_ret")
    df = df.merge(btc, left_on="date", right_index=True, how="left")
    df["corr_btc_30d"] = (df.groupby("symbol", group_keys=False)
                            .apply(lambda x: x["logret"].rolling(30, min_periods=20).corr(x["btc_ret"])))
    # BTC 30d vol tercile; thresholds from an expanding window of BTC vol known before d
    bv = btc.rolling(30, min_periods=20).std() * np.sqrt(365)
    hist = bv.shift(1)
    lo = hist.expanding(min_periods=90).quantile(1 / 3)
    hi = hist.expanding(min_periods=90).quantile(2 / 3)
    terc = pd.Series(np.where(bv <= lo, 0, np.where(bv <= hi, 1, 2)), index=bv.index).where(lo.notna())
    df = df.merge(pd.DataFrame({"btc_rvol_tercile": terc, "btc_rvol_30d": bv}),
                  left_on="date", right_index=True, how="left")
    df["funding_dispersion"] = df.groupby("date")["funding_day"].transform("std")

    first_bar = hourly.groupby("symbol")["timestamp"].min().rename("first_bar")
    df = df.merge(first_bar, left_on="symbol", right_index=True)
    df["listing_days"] = (df["date"] - df["first_bar"]).dt.days
    df["decision_ts"] = df["date"]
    # latest event each row used: price/premium bars close by d 00:00, funding at its stamp
    df["available_at"] = df[["last_bar", "funding_last_time"]].max(axis=1)
    df.loc[df["last_bar"].notna(), "available_at"] = np.maximum(
        df["last_bar"] + pd.Timedelta(hours=1), df["funding_last_time"].fillna(df["last_bar"]))
    df["funding_delay_h"] = (df["decision_ts"] - df["funding_last_time"]).dt.total_seconds() / 3600
    return df


def rank_cs(df: pd.DataFrame, cols: list[str], mask: pd.Series) -> pd.DataFrame:
    """Per-day rank to [-0.5, 0.5] among tradable names; uses only that day's cross-section."""
    out = df[cols].where(mask)
    r = out.groupby(df["date"]).rank(method="average")
    n = out.notna().groupby(df["date"]).transform("sum")
    return (r - 1) / (n - 1).replace(0, np.nan) - 0.5


def model_matrix(panel: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    """Symbol-varying features ranked; market-level ones passed through (centred tercile)."""
    mask = panel["tradable"]
    sym = [c for c in features if c not in MARKET_LEVEL]
    X = rank_cs(panel, sym, mask)
    if "btc_rvol_tercile" in features:
        X["btc_rvol_tercile"] = (panel["btc_rvol_tercile"] - 1) / 2
    if "funding_dispersion" in features:
        X["funding_dispersion"] = np.log(panel["funding_dispersion"].clip(lower=1e-6))
    return X[features]
