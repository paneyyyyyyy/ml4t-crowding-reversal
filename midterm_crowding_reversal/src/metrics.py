"""IC, Newey-West CIs, Sharpe as an estimate, Deflated Sharpe, minimum track record."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, norm, skew, spearmanr

from src.config import PERIODS


def daily_ic(df: pd.DataFrame, score: str, y: str = "y") -> pd.Series:
    """Spearman IC per date (Pearson on within-date ranks); dates with < 5 names dropped."""
    d = df[["date", score, y]].dropna()
    g = d.groupby("date")
    a = g[score].rank()
    b = g[y].rank()
    a = a - a.groupby(d["date"]).transform("mean")
    b = b - b.groupby(d["date"]).transform("mean")
    num = (a * b).groupby(d["date"]).sum()
    den = np.sqrt((a * a).groupby(d["date"]).sum() * (b * b).groupby(d["date"]).sum())
    n = g.size()
    ic = (num / den.replace(0, np.nan))[n >= 5]
    return ic.dropna()


def newey_west(x, lags: int | None = None) -> dict:
    """Mean, HAC s.e. and 95% CI (Bartlett kernel)."""
    x = np.asarray(pd.Series(x).dropna(), dtype=float)
    n = len(x)
    if n < 3:
        return dict(mean=np.nan, se=np.nan, lo=np.nan, hi=np.nan, t=np.nan, n=n)
    if lags is None:
        lags = int(np.floor(4 * (n / 100) ** (2 / 9)))
    m = x.mean()
    e = x - m
    s = e @ e / n
    for k in range(1, lags + 1):
        s += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    se = np.sqrt(s / n)
    return dict(mean=m, se=se, lo=m - 1.96 * se, hi=m + 1.96 * se, t=m / se if se else np.nan, n=n)


def ic_summary(ic: pd.Series, folds: pd.DataFrame | None = None) -> dict:
    nw = newey_west(ic)
    out = dict(ic=nw["mean"], lo=nw["lo"], hi=nw["hi"], t=nw["t"], n_days=nw["n"],
               icir=ic.mean() / ic.std() * np.sqrt(PERIODS) if ic.std() else np.nan,
               hit=float((ic > 0).mean()))
    if folds is not None:
        fm = [ic[(ic.index >= f.val_start) & (ic.index <= f.val_end)].mean() for f in folds.itertuples()]
        out["pos_fold_share"] = float(np.mean([m > 0 for m in fm if not np.isnan(m)]))
    return out


def sharpe_ci(r: pd.Series, periods: int = PERIODS) -> tuple[float, float, float]:
    r = r.dropna()
    if r.std() == 0 or len(r) < 3:
        return np.nan, np.nan, np.nan
    sr = r.mean() / r.std() * np.sqrt(periods)
    T = len(r) / periods
    se = np.sqrt((1 + sr ** 2 / 2) / T)
    return sr, sr - 1.96 * se, sr + 1.96 * se


def deflated_sharpe(r: pd.Series, n_trials: int, sr_trials_std: float) -> dict:
    r = r.dropna()
    sr = r.mean() / r.std()  # per period
    g = 0.5772156649
    n = max(n_trials, 2)
    e_max = sr_trials_std * ((1 - g) * norm.ppf(1 - 1 / n) + g * norm.ppf(1 - 1 / (n * np.e)))
    s, k = skew(r), kurtosis(r, fisher=False)
    z = (sr - e_max) * np.sqrt(len(r) - 1) / np.sqrt(1 - s * sr + (k - 1) / 4 * sr ** 2)
    return dict(dsr=float(norm.cdf(z)), sr_daily=float(sr), sr0_daily=float(e_max), n_trials=n_trials)


def min_track_record_years(sr_annual: float, alpha: float = 0.05, power: float = 0.80) -> float:
    if not sr_annual or sr_annual <= 0:
        return float("inf")
    return ((norm.ppf(1 - alpha) + norm.ppf(power)) / sr_annual) ** 2


def perf(r: pd.Series, turnover: pd.Series | None = None) -> dict:
    r = r.dropna()
    eq = (1 + r).cumprod()
    dd = eq / eq.cummax() - 1
    sr, lo, hi = sharpe_ci(r)
    out = dict(ann_ret=float(r.mean() * PERIODS), vol=float(r.std() * np.sqrt(PERIODS)), sharpe=sr,
               sharpe_lo=lo, sharpe_hi=hi, max_dd=float(dd.min()), total=float(eq.iloc[-1] - 1), days=len(r))
    if turnover is not None:
        t = turnover.reindex(r.index).fillna(0)
        out["ann_turnover"] = float(t.mean() * PERIODS)
        out["avg_hold_days"] = float(2 / t.mean()) if t.mean() else np.nan
    return out
