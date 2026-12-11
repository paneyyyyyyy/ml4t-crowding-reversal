"""v3 shared code: universes, labels, walk-forward models (rule/Ridge/LightGBM/LSTM), backtest, ledger.

Every rule here is written in protocol_v3.md. Reuses v1's feature/label builders (src/) and the
panel built by data/build_panel.py.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

import lightgbm  # noqa: F401  (must be imported before torch: two OpenMP runtimes segfault on macOS)
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent
OUT = HERE / "outputs"
OUT.mkdir(exist_ok=True)
LEDGER = ROOT / "run_log.csv"

VAL0, VAL1 = pd.Timestamp("2021-01-01", tz="UTC"), pd.Timestamp("2024-12-31", tz="UTC")
HOLD0, HOLD1 = pd.Timestamp("2026-11-02", tz="UTC"), pd.Timestamp("2026-12-06", tz="UTC")
PERIODS = 365

FEATURES = ["funding_z_30d", "funding_last", "funding_streak", "premium_mean_1d", "premium_chg_1d",
            "rev_1d", "mom_7d", "vol_z_7d", "rvol_7d", "btc_rvol_tercile", "funding_dispersion", "corr_btc_30d"]
MARKET_LEVEL = ["btc_rvol_tercile", "funding_dispersion"]
HEDGE = ["BTCUSDT", "ETHUSDT"]


# ----------------------------------------------------------------------------------------- data
def prepare(panel: pd.DataFrame) -> pd.DataFrame:
    """Add F7/P7, universes, labels y1/y7, cost tier and ranked features. Uses only data <= d."""
    p = panel.sort_values(["symbol", "date"]).reset_index(drop=True).copy()
    g = p.groupby("symbol", group_keys=False)
    p["F7"] = g["funding_day"].apply(lambda s: s.rolling(7, min_periods=5).mean())
    p["F7_n"] = g["funding_day"].apply(lambda s: s.notna().rolling(7, min_periods=1).sum())
    p["P7"] = g["premium_mean_1d"].apply(lambda s: s.rolling(7, min_periods=5).mean())
    core = p[["funding_z_30d", "rev_1d", "rvol_7d", "rvol_20d"]].notna().all(axis=1)
    p["u_all"] = ((p["listing_days"] >= 90) & (p["adv_30d"] >= 20e6) & (p["F7_n"] >= 5) & p["P7"].notna()
                  & p["px_exec"].notna() & p["px_exec_next"].notna() & core)
    p["u100"] = p["u_all"] & (p["adv_30d"] >= 100e6)
    adv_rank = p["adv_30d"].where(p["u_all"]).groupby(p["date"]).rank(ascending=False, method="first")
    p["top10"] = p["u_all"] & (adv_rank <= 10)
    p["cost_bps"] = np.select([p["adv_30d"] >= 300e6, p["adv_30d"] >= 100e6], [7.0, 10.0], 15.0)
    # labels: 01:00 open -> 01:00 open, funding included (same as the backtest fill rule)
    p["l1"] = np.log(p["px_exec_next"] / p["px_exec"]) - p["funding_hold"].fillna(0)
    g = p.groupby("symbol", group_keys=False)
    # 7-day label: sum of l1 over d..d+6, all seven must exist and be consecutive calendar days
    def fwd7(s: pd.Series) -> pd.Series:
        return s[::-1].rolling(7, min_periods=7).sum()[::-1]
    p["l7"] = g["l1"].apply(fwd7)
    nxt = g["date"].shift(-6)
    p.loc[(nxt - p["date"]).dt.days != 6, "l7"] = np.nan
    p = p.sort_values(["date", "symbol"]).reset_index(drop=True)
    for h in ("1", "7"):
        y = p[f"l{h}"].where(p["u_all"])
        p[f"y{h}"] = y - y.groupby(p["date"]).transform("mean")
    # ranked model matrix within U_ALL (per-day cross-section only => nothing fitted)
    sym = [c for c in FEATURES if c not in MARKET_LEVEL]
    x = p[sym].where(p["u_all"])
    r = x.groupby(p["date"]).rank(method="average")
    n = x.notna().groupby(p["date"]).transform("sum")
    R = (r - 1) / (n - 1).replace(0, np.nan) - 0.5
    for c in sym:
        p[f"x_{c}"] = R[c]
    p["x_btc_rvol_tercile"] = (p["btc_rvol_tercile"] - 1) / 2
    p["x_funding_dispersion"] = np.log(p["funding_dispersion"].clip(lower=1e-6))
    p["rule"] = -p["F7"]
    return p


XCOLS = [f"x_{c}" for c in FEATURES]


def load_research() -> pd.DataFrame:
    """2020-2024 only (the research panel never contains a 2025+ row)."""
    p = pd.read_parquet(ROOT / "data" / "processed" / "panel.parquet")
    assert p["date"].max() < pd.Timestamp("2025-01-01", tz="UTC"), "seen/holdout rows in research panel"
    return prepare(p)


# -------------------------------------------------------------------------------------- metrics
def nw(x, lags: int | None = None) -> dict:
    x = np.asarray(pd.Series(x).dropna(), float)
    n = len(x)
    if n < 3:
        return dict(mean=float(np.mean(x)) if n else np.nan, se=np.nan, lo=np.nan, hi=np.nan, t=np.nan, n=n)
    if lags is None:
        lags = int(np.floor(4 * (n / 100) ** (2 / 9)))
    m = x.mean(); e = x - m; s = e @ e / n
    for k in range(1, min(lags, n - 1) + 1):
        s += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    se = np.sqrt(max(s, 0) / n)
    return dict(mean=float(m), se=float(se), lo=float(m - 1.96 * se), hi=float(m + 1.96 * se),
                t=float(m / se) if se else np.nan, n=n)


def ic_series(df: pd.DataFrame, score: str, y: str, mask: str = "u_all", mondays: bool = False) -> pd.Series:
    d = df[df[mask] & df[score].notna() & df[y].notna()][["date", score, y]]
    if mondays:
        d = d[d["date"].dt.dayofweek == 0]
    g = d.groupby("date")
    a = g[score].rank(); b = g[y].rank()
    a = a - a.groupby(d["date"]).transform("mean"); b = b - b.groupby(d["date"]).transform("mean")
    num = (a * b).groupby(d["date"]).sum()
    den = np.sqrt((a * a).groupby(d["date"]).sum() * (b * b).groupby(d["date"]).sum())
    ic = (num / den.replace(0, np.nan))[g.size() >= 5]
    return ic.dropna()


def sharpe_ci(r: pd.Series) -> tuple[float, float, float]:
    r = r.dropna()
    if len(r) < 3 or r.std() == 0:
        return np.nan, np.nan, np.nan
    sr = r.mean() / r.std() * np.sqrt(PERIODS)
    se = np.sqrt((1 + sr ** 2 / 2) / (len(r) / PERIODS))
    return float(sr), float(sr - 1.96 * se), float(sr + 1.96 * se)


def perf(bt: pd.DataFrame, net_col: str = "net") -> dict:
    r = bt[net_col].dropna()
    eq = (1 + r).cumprod()
    sr, lo, hi = sharpe_ci(r)
    gsr = sharpe_ci(bt["gross"])[0]
    out = dict(net_sharpe=sr, net_lo=lo, net_hi=hi, gross_sharpe=gsr,
               ann_net=float(r.mean() * PERIODS), ann_gross=float(bt["gross"].mean() * PERIODS),
               vol=float(r.std() * np.sqrt(PERIODS)), max_dd=float((eq / eq.cummax() - 1).min()),
               total_net=float(eq.iloc[-1] - 1), days=int(len(r)))
    if "cost" in bt:
        tv = bt["turnover"].sum()
        out.update(ann_cost=float(bt["cost"].mean() * PERIODS), ann_turnover=float(bt["turnover"].mean() * PERIODS),
                   breakeven_bps=float(bt["gross"].sum() / tv * 1e4) if tv else np.nan,
                   avg_cost_bps=float(bt["cost"].sum() / tv * 1e4) if tv else np.nan,
                   ann_long=float(bt["long_leg"].mean() * PERIODS), ann_short=float(bt["short_leg"].mean() * PERIODS),
                   ann_price=float(bt["price"].mean() * PERIODS), ann_funding=float(bt["funding"].mean() * PERIODS),
                   days_in_market=float((bt["n"] > 0).mean()))
    return out


def halves(bt: pd.DataFrame) -> tuple[float, float]:
    a = bt[bt.index < pd.Timestamp("2023-01-01", tz="UTC")]
    b = bt[bt.index >= pd.Timestamp("2023-01-01", tz="UTC")]
    return sharpe_ci(a["net"])[0], sharpe_ci(b["net"])[0]


def deflated_sharpe(r: pd.Series, n_trials: int, sr_std_daily: float) -> dict:
    from scipy.stats import kurtosis, norm, skew
    r = r.dropna(); sr = r.mean() / r.std(); gm = 0.5772156649; n = max(n_trials, 2)
    e = sr_std_daily * ((1 - gm) * norm.ppf(1 - 1 / n) + gm * norm.ppf(1 - 1 / (n * np.e)))
    z = (sr - e) * np.sqrt(len(r) - 1) / np.sqrt(1 - skew(r) * sr + (kurtosis(r, fisher=False) - 1) / 4 * sr ** 2)
    return dict(dsr=float(norm.cdf(z)), sr_ann=float(sr * np.sqrt(PERIODS)), sr0_ann=float(e * np.sqrt(PERIODS)),
                n_trials=int(n), sr_std_ann=float(sr_std_daily * np.sqrt(PERIODS)))


# ------------------------------------------------------------------------------------ walk-forward
def folds(first: str = "2021-01-01", last: str = "2024-12-31") -> list[tuple[str, pd.Timestamp, pd.Timestamp]]:
    starts = pd.date_range(first, last, freq="QS", tz="UTC")
    out = []
    for s in starts:
        e = min(s + pd.offsets.QuarterEnd(0), pd.Timestamp(last, tz="UTC"))
        out.append((f"{s.year}Q{s.quarter}", s, e))
    return out


def train_end(val_start: pd.Timestamp, h: int) -> pd.Timestamp:
    """Last decision date whose h-day label ends before val_start 01:00, minus a further purge day."""
    return val_start - pd.Timedelta(days=h + 1)


def inner_split(dates: pd.Series, h: int, frac: float = 0.2):
    d = pd.DatetimeIndex(sorted(pd.Series(dates).unique()))
    cut = d[int(len(d) * (1 - frac))]
    return cut - pd.Timedelta(days=h + 1), cut


def _mean_ic(dates, pred, y) -> float:
    d = pd.DataFrame({"date": np.asarray(dates), "p": np.asarray(pred), "y": np.asarray(y), "u_all": True})
    ic = ic_series(d, "p", "y")
    return float(ic.mean()) if len(ic) else -np.inf


ALPHAS = np.logspace(-3, 4, 8)
LGB_GRID = [dict(num_leaves=a, min_child_samples=b, feature_fraction=c)
            for a, b, c in itertools.product([7, 15], [100, 300], [0.6, 1.0])]


def _lgb(params: dict, n_est: int = 1000):
    import lightgbm as lgb
    return lgb.LGBMRegressor(objective="l1", max_depth=3, learning_rate=0.03, n_estimators=n_est, subsample=0.8,
                             subsample_freq=1, bagging_seed=7, feature_fraction_seed=7, random_state=7,
                             verbose=-1, n_jobs=4, **params)


def fit_ridge(tr, inn_fit, inn, y):
    from sklearn.linear_model import Ridge
    sc = {a: _mean_ic(inn["date"], Ridge(alpha=a).fit(inn_fit[XCOLS].fillna(0), inn_fit[y]).predict(inn[XCOLS].fillna(0)),
                      inn[y]) for a in ALPHAS}
    a = max(sc, key=sc.get)
    return Ridge(alpha=a).fit(tr[XCOLS].fillna(0), tr[y]), dict(alpha=float(a))


def fit_lgbm(tr, inn_fit, inn, y):
    import lightgbm as lgb
    sc, it = {}, {}
    for i, prm in enumerate(LGB_GRID):
        m = _lgb(prm).fit(inn_fit[XCOLS].fillna(0), inn_fit[y], eval_set=[(inn[XCOLS].fillna(0), inn[y])],
                          eval_metric="l1", callbacks=[lgb.early_stopping(50, verbose=False)])
        it[i] = max(int(m.best_iteration_ or 1), 10)
        sc[i] = _mean_ic(inn["date"], m.predict(inn[XCOLS].fillna(0), num_iteration=m.best_iteration_), inn[y])
    b = max(sc, key=sc.get)
    return _lgb(LGB_GRID[b], it[b]).fit(tr[XCOLS].fillna(0), tr[y]), dict(grid=int(b), iters=it[b], **LGB_GRID[b])


# ---- LSTM: sequences of the last 30 days of ranked features per coin, one shared network
SEQ = 30


def build_sequences(p: pd.DataFrame) -> tuple[np.ndarray, pd.DataFrame]:
    """Return X[n, SEQ, 12] for every row of p (sorted by date, symbol) using that coin's rows <= d."""
    q = p[["date", "symbol"] + XCOLS].copy()
    q[XCOLS] = q[XCOLS].fillna(0.0)
    X = np.zeros((len(q), SEQ, len(XCOLS)), dtype=np.float32)
    q["_i"] = np.arange(len(q))
    for _, g in q.sort_values("date").groupby("symbol"):
        idx = g["_i"].to_numpy(); arr = g[XCOLS].to_numpy(np.float32)
        days = ((g["date"] - g["date"].iloc[0]).dt.days).to_numpy()
        full = np.zeros((days[-1] + 1, len(XCOLS)), np.float32); full[days] = arr  # missing day => zeros
        pad = np.vstack([np.zeros((SEQ - 1, len(XCOLS)), np.float32), full])
        for j, dd in enumerate(days):
            X[idx[j]] = pad[dd:dd + SEQ]
    return X, q


def lstm_trainer(seed: int = 7):
    import torch
    torch.manual_seed(seed); np.random.seed(seed)
    torch.set_num_threads(1)  # one OpenMP runtime per process: torch threads + LightGBM threads deadlock on macOS

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = torch.nn.LSTM(len(XCOLS), 16, num_layers=1, batch_first=True)
            self.drop = torch.nn.Dropout(0.1)
            self.head = torch.nn.Linear(16, 1)

        def forward(self, x):
            o, _ = self.lstm(x)
            return self.head(self.drop(o[:, -1])).squeeze(-1)

    def train(X, y, Xv=None, yv=None, dv=None, epochs=30):
        torch.manual_seed(seed)
        net = Net(); opt = torch.optim.Adam(net.parameters(), lr=1e-3)
        Xt = torch.from_numpy(X); yt = torch.from_numpy((y * 100).astype(np.float32))
        best, best_ep, best_state, bad = -np.inf, 1, None, 0
        g = torch.Generator().manual_seed(seed)
        for ep in range(1, epochs + 1):
            net.train()
            perm = torch.randperm(len(Xt), generator=g)
            for i in range(0, len(Xt), 512):
                b = perm[i:i + 512]
                opt.zero_grad(); loss = torch.nn.functional.mse_loss(net(Xt[b]), yt[b]); loss.backward(); opt.step()
            if Xv is None:
                continue
            net.eval()
            with torch.no_grad():
                pv = net(torch.from_numpy(Xv)).numpy()
            s = _mean_ic(dv, pv, yv)
            if s > best + 1e-6:
                best, best_ep, bad = s, ep, 0
                best_state = {k: v.clone() for k, v in net.state_dict().items()}
            else:
                bad += 1
                if bad >= 5:
                    break
        if best_state is not None:
            net.load_state_dict(best_state)
        return net, best_ep

    return train, Net


def walk_forward(p: pd.DataFrame, h: int, fold_list, models=("ridge", "lgbm", "lstm"),
                 X_seq: np.ndarray | None = None, keep_models: bool = False) -> tuple[pd.DataFrame, list, dict]:
    """Out-of-sample predictions for every row in each fold's validation window."""
    import torch
    y = f"y{h}"
    preds, infos, last_models = [], [], {}
    if "lstm" in models and X_seq is None:
        X_seq, _ = build_sequences(p)
    for name, vs, ve in fold_list:
        te = train_end(vs, h)
        tr = p[(p["date"] <= te) & p["u_all"] & p[y].notna()]
        va_mask = (p["date"] >= vs) & (p["date"] <= ve) & p["u_all"]
        va = p[va_mask]
        in_end, in_start = inner_split(tr["date"], h)
        inn_fit, inn = tr[tr["date"] <= in_end], tr[tr["date"] >= in_start]
        out = va[["date", "symbol"]].copy(); out["fold"] = name; out["rule"] = va["rule"].to_numpy()
        info = dict(fold=name, train_end=str(te.date()), n_train=len(tr), n_val=len(va))
        if "ridge" in models:
            m, i = fit_ridge(tr, inn_fit, inn, y); out["ridge"] = m.predict(va[XCOLS].fillna(0)); info["ridge"] = i
            last_models["ridge"] = m
        if "lgbm" in models:
            m, i = fit_lgbm(tr, inn_fit, inn, y); out["lgbm"] = m.predict(va[XCOLS].fillna(0)); info["lgbm"] = i
            last_models["lgbm"] = m
        if "lstm" in models:
            train, _ = lstm_trainer()
            itr = tr.index.to_numpy(); ifit = inn_fit.index.to_numpy(); iin = inn.index.to_numpy()
            _, ep = train(X_seq[ifit], inn_fit[y].to_numpy(), X_seq[iin], inn[y].to_numpy(), inn["date"].to_numpy())
            net, _ = train(X_seq[itr], tr[y].to_numpy(), epochs=ep)
            net.eval()
            with torch.no_grad():
                out["lstm"] = net(torch.from_numpy(X_seq[va.index.to_numpy()])).numpy()
            info["lstm"] = dict(epochs=int(ep))
            last_models["lstm"] = net
        preds.append(out); infos.append(info)
        print(f"  h={h} {name} train<= {te.date()} n_train={len(tr)} {json.dumps({k: v for k, v in info.items() if k in models})}", flush=True)
    return pd.concat(preds, ignore_index=True), infos, (last_models if keep_models else {})


# -------------------------------------------------------------------------------------- backtest
def _side_weights(names: list[str], day: pd.DataFrame, total: float, weighting: str) -> pd.Series:
    if not names:
        return pd.Series(dtype=float)
    if weighting == "inv_vol":
        w = 1 / day.loc[names, "rvol_20d"].clip(lower=1e-4)
        w = w / w.sum() * total
        cap = 2 * total / len(names)
        for _ in range(20):
            over = w > cap + 1e-12
            if not over.any():
                break
            ex = (w[over] - cap).sum(); w[over] = cap; free = ~over
            w[free] += ex * w[free] / w[free].sum()
        return w
    return pd.Series(total / len(names), index=names)


def simulate(p: pd.DataFrame, score: str, d0, d1, direction="LS", universe="u100", holding="band",
             weighting="equal", k: int | None = None, cost_mult: float = 1.0) -> pd.DataFrame:
    """Daily P&L of one configuration. ``p`` must hold the column ``score`` (higher = better)."""
    k = k or (2 if universe == "top10" else 3)
    band = k + 2
    P = p[(p["date"] >= d0) & (p["date"] <= d1)]
    by = {d: g.set_index("symbol") for d, g in P.groupby("date")}
    w = pd.Series(dtype=float); rows = []
    for d in sorted(by):
        day = by[d]
        reb = holding == "daily" or d.dayofweek == 0
        turn = cost = 0.0
        if reb:
            e = day[day[universe] & day[score].notna()].reset_index()
            e = e.sort_values([score, "symbol"], ascending=[False, True])  # best first; ties by symbol
            best, worst = list(e["symbol"]), list(e["symbol"])[::-1]
            tgt = pd.Series(dtype=float)
            if len(e) >= 2 * k + 2:
                if direction == "SH":
                    worst = [s for s in worst if s not in HEDGE]
                if holding == "band":
                    held_l = [s for s in w.index if w[s] > 0 and s in best[:band] and s not in HEDGE]
                    held_s = [s for s in w.index if w[s] < 0 and s in worst[:band]]
                    longs = (held_l + [s for s in best if s not in held_l])[:k]
                    shorts = (held_s + [s for s in worst if s not in held_s])[:k]
                else:
                    longs, shorts = best[:k], worst[:k]
                if direction == "LS":
                    tgt = pd.concat([_side_weights(longs, day, 0.5, weighting), -_side_weights(shorts, day, 0.5, weighting)])
                elif direction == "LO":
                    tgt = _side_weights(longs, day, 1.0, weighting)
                elif direction == "SO":
                    tgt = -_side_weights(shorts, day, 1.0, weighting)
                elif direction == "SH":
                    hedge = [s for s in HEDGE if s in day.index and pd.notna(day.loc[s, "px_exec_next"])]
                    tgt = pd.concat([-_side_weights(shorts, day, 0.5, weighting),
                                     pd.Series(0.5 / max(len(hedge), 1), index=hedge)])
                tgt = tgt.groupby(level=0).sum()
            idx = w.index.union(tgt.index)
            dw = (tgt.reindex(idx).fillna(0) - w.reindex(idx).fillna(0)).abs()
            cb = day["cost_bps"].reindex(idx).fillna(15.0) * cost_mult
            turn = float(dw.sum()); cost = float((dw * cb).sum() / 1e4)
            w = tgt[tgt != 0]
        r = day["ret_long_simple"].reindex(w.index).fillna(0)
        rp = day["ret_price"].reindex(w.index).fillna(0)
        fh = day["funding_hold"].reindex(w.index).fillna(0)
        gross = float((w * r).sum())
        rows.append(dict(date=d, gross=gross, price=float((w * rp).sum()), funding=float(-(w * fh).sum()),
                         long_leg=float((w.clip(lower=0) * r).sum()), short_leg=float((w.clip(upper=0) * r).sum()),
                         cost=cost, turnover=turn, net=gross - cost, n=int((w != 0).sum()),
                         names=",".join(f"{s}:{v:+.3f}" for s, v in w.items())))
        den = 1 + float((w * rp).sum())
        w = w * (1 + rp) / (den if den else 1)
    return pd.DataFrame(rows).set_index("date")


def passive_ew(p: pd.DataFrame, d0, d1, universe="u_all", cost_mult=1.0) -> pd.DataFrame:
    """Equal-weight long of the whole universe, rebalanced every Monday, gross 1.0, funding and costs."""
    return _ew(p, d0, d1, universe, cost_mult)


def _ew(p, d0, d1, universe, cost_mult):
    P = p[(p["date"] >= d0) & (p["date"] <= d1)]
    by = {d: g.set_index("symbol") for d, g in P.groupby("date")}
    w = pd.Series(dtype=float); rows = []
    for d in sorted(by):
        day = by[d]; turn = cost = 0.0
        if d.dayofweek == 0 or w.empty:
            names = list(day.index[day[universe]])
            tgt = pd.Series(1.0 / len(names), index=names) if names else pd.Series(dtype=float)
            idx = w.index.union(tgt.index)
            dw = (tgt.reindex(idx).fillna(0) - w.reindex(idx).fillna(0)).abs()
            turn = float(dw.sum()); cost = float((dw * day["cost_bps"].reindex(idx).fillna(15.0) * cost_mult).sum() / 1e4)
            w = tgt
        r = day["ret_long_simple"].reindex(w.index).fillna(0); rp = day["ret_price"].reindex(w.index).fillna(0)
        gross = float((w * r).sum())
        rows.append(dict(date=d, gross=gross, price=float((w * rp).sum()), funding=gross - float((w * rp).sum()),
                         long_leg=gross, short_leg=0.0, cost=cost, turnover=turn, net=gross - cost, n=len(w), names=""))
        den = 1 + float((w * rp).sum()); w = w * (1 + rp) / (den if den else 1)
    return pd.DataFrame(rows).set_index("date")


def btc_hold(p, d0, d1) -> pd.DataFrame:
    b = p[(p["symbol"] == "BTCUSDT") & (p["date"] >= d0) & (p["date"] <= d1)].set_index("date")
    r = b["ret_long_simple"].fillna(0)
    out = pd.DataFrame(dict(gross=r, price=b["ret_price"].fillna(0), funding=r - b["ret_price"].fillna(0),
                            long_leg=r, short_leg=0.0, cost=0.0, turnover=0.0, net=r, n=1, names="BTCUSDT"))
    out.iloc[0, out.columns.get_loc("cost")] = 7e-4; out.iloc[0, out.columns.get_loc("turnover")] = 1.0
    out["net"] = out["gross"] - out["cost"]
    return out


def overlay(bt: pd.DataFrame, vol_target=0.20, halve=0.10, stop=0.15) -> pd.DataFrame:
    """v1 risk overlay: 20% vol target and drawdown ladder, both from returns through t-1 only."""
    base = bt["net"]; vols = base.rolling(20, min_periods=10).std().shift(1) * np.sqrt(PERIODS)
    scale = np.ones(len(bt)); eq = peak = 1.0
    for i in range(len(bt)):
        dd = eq / peak - 1; s = 1.0
        if not np.isnan(vols.iloc[i]) and vols.iloc[i] > 0:
            s = min(1.0, vol_target / vols.iloc[i])
        if dd <= -stop:
            s = 0.0
        elif dd <= -halve:
            s *= 0.5
        scale[i] = s; eq *= 1 + base.iloc[i]; peak = max(peak, eq)
    sc = pd.Series(scale, index=bt.index)
    out = bt.copy(); out["scale"] = sc
    avg_bps = (bt["cost"].sum() / bt["turnover"].sum()) if bt["turnover"].sum() else 0.0
    extra = sc.diff().abs().fillna(0) * (bt["n"] > 0) * avg_bps
    for c in ["gross", "price", "funding", "long_leg", "short_leg"]:
        out[c] = sc * bt[c]
    out["cost"] = sc * bt["cost"] + extra
    out["turnover"] = sc * bt["turnover"] + sc.diff().abs().fillna(0) * (bt["n"] > 0)
    out["net"] = out["gross"] - out["cost"]
    return out


def beta_to_btc(r: pd.Series, p: pd.DataFrame) -> dict:
    b = p[p["symbol"] == "BTCUSDT"].set_index("date")["ret_long_simple"].reindex(r.index)
    d = pd.DataFrame({"r": r, "b": b}).dropna()
    if len(d) < 5:
        return dict(beta=np.nan, lo=np.nan, hi=np.nan)
    import statsmodels.api as sm
    m = sm.OLS(d["r"], sm.add_constant(d["b"])).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    lo, hi = m.conf_int().loc["b"]
    return dict(beta=float(m.params["b"]), lo=float(lo), hi=float(hi))


# ---------------------------------------------------------------------------------------- ledger
HEADER = ["run_id", "datetime", "git_commit", "data_snapshot", "setup_version", "setup_sha", "trial_family",
          "trial", "params", "window", "gate", "metrics", "decision", "counts_as_trial", "n_configs", "note"]


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True).strip()
    except Exception:
        return "unknown"


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12] if path.exists() else "none"


def log_run(trial_family, trial, params, window, gate, metrics, decision, counts_as_trial=True, n_configs=1,
            note="", setup_version="v3", setup_file: Path | None = None, when: str | None = None) -> str:
    with LEDGER.open(encoding="utf-8") as f:
        n = sum(1 for _ in f) - 1
    rid = f"R{n + 1:03d}"
    row = dict(run_id=rid, datetime=when or datetime.now().isoformat(timespec="seconds"), git_commit=git_commit(),
               data_snapshot=file_sha(ROOT / "data" / "processed" / "panel.parquet"), setup_version=setup_version,
               setup_sha=file_sha(setup_file or HERE / "protocol_v3.md"), trial_family=trial_family, trial=trial,
               params=json.dumps(params, ensure_ascii=False, default=str), window=window, gate=gate,
               metrics=json.dumps(metrics, ensure_ascii=False, default=float), decision=decision,
               counts_as_trial=counts_as_trial, n_configs=n_configs, note=note)
    with LEDGER.open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=HEADER).writerow(row)
    return rid


def n_trials() -> int:
    df = pd.read_csv(LEDGER)
    return int(df.loc[df["counts_as_trial"].astype(str) == "True", "n_configs"].sum())


def jdump(obj, path: Path):
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o)),
                    encoding="utf-8")
