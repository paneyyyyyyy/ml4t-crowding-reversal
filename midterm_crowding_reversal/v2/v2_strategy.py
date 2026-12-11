"""v2 low-turnover crowding strategy. See protocol_v2.md (frozen before any v2 return was computed).

python v2_strategy.py research   -> Step 0 signal IC + 8 candidates on 2021-2024, selection, writes v2_research.json
python v2_strategy.py oos        -> frozen choice on 2025 (re-used holdout), writes v2_oos.json
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import norm, skew, kurtosis

HERE = Path(__file__).resolve().parent
DATA = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "data"
VAL0, VAL1 = pd.Timestamp("2021-01-01", tz="UTC"), pd.Timestamp("2024-12-31", tz="UTC")
OOS0, OOS1 = pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2025-12-31", tz="UTC")
K, BAND = 3, 5
N_V1 = 29


def load(include_holdout: bool) -> pd.DataFrame:
    p = pd.read_parquet(DATA / "panel.parquet")
    if include_holdout:
        p = pd.concat([p, pd.read_parquet(DATA / "panel_holdout.parquet")], ignore_index=True)
    p = p.sort_values(["symbol", "date"]).reset_index(drop=True)
    g = p.groupby("symbol", group_keys=False)
    roll = lambda col, n, mp, f="mean": g[col].apply(lambda s: getattr(s.rolling(n, min_periods=mp), f)())
    p["F7"] = roll("funding_day", 7, 5)
    p["F7_n"] = g["funding_day"].apply(lambda s: s.notna().rolling(7, min_periods=1).sum())
    p["P7"] = roll("premium_mean_1d", 7, 5)
    g = p.groupby("symbol", group_keys=False)
    m90 = g["F7"].apply(lambda s: s.rolling(90, min_periods=60).mean())
    s90 = g["F7"].apply(lambda s: s.rolling(90, min_periods=60).std())
    p["S3"] = (p["F7"] - m90) / s90.replace(0, np.nan)
    qv7 = g["quote_volume"].apply(lambda s: s.rolling(7, min_periods=6).mean())
    qv30 = g["quote_volume"].apply(lambda s: s.rolling(30, min_periods=20).mean())
    p["S4"] = np.log(qv7 / qv30) * np.sign(p["F7"])
    p["S5"] = g["logret"].apply(lambda s: s.rolling(7, min_periods=6).sum())
    p["S1"], p["S2"] = p["F7"], p["P7"]
    p["elig"] = ((p["listing_days"] >= 90) & (p["adv_30d"] >= 100e6) & (p["F7_n"] >= 5) & p["P7"].notna()
                 & p["px_exec"].notna() & p["px_exec_next"].notna())
    def xr(c):
        x = p[c].where(p["elig"])
        r = x.groupby(p["date"]).rank(); n = x.notna().groupby(p["date"]).transform("sum")
        return (r - 1) / (n - 1).replace(0, np.nan) - 0.5
    p["S6"] = (xr("F7") + xr("P7")) / 2
    p["cost_bps"] = np.where(p["adv_30d"] >= 300e6, 7.0, 10.0)
    # forward 7-day funding-adjusted return (for Step-0 IC only)
    p["one"] = 1 + p["ret_long_simple"]
    g = p.groupby("symbol", group_keys=False)
    p["fwd7"] = g["one"].apply(lambda s: s[::-1].rolling(7, min_periods=7).apply(np.prod, raw=True)[::-1]) - 1
    return p.sort_values(["date", "symbol"]).reset_index(drop=True)


def nw(x):
    x = np.asarray(pd.Series(x).dropna(), float); n = len(x); m = x.mean(); e = x - m
    L = int(np.floor(4 * (n / 100) ** (2 / 9))); s = e @ e / n
    for k in range(1, L + 1): s += 2 * (1 - k / (L + 1)) * (e[k:] @ e[:-k]) / n
    se = np.sqrt(s / n); return dict(mean=m, lo=m - 1.96 * se, hi=m + 1.96 * se, t=m / se, n=n)


def step0(p, d0, d1):
    mon = p[(p.date.dt.dayofweek == 0) & (p.date >= d0) & (p.date <= d1) & p.elig & p.fwd7.notna()]
    out = {}
    for s in ["S1", "S2", "S3", "S4", "S5", "S6"]:
        d = mon[["date", s, "fwd7"]].dropna()
        ic = d.groupby("date").apply(lambda x: -x[s].rank().corr(x["fwd7"].rank()) if len(x) >= 6 else np.nan).dropna()
        r = nw(ic); r["hit"] = float((ic > 0).mean())
        r["by_year"] = {int(y): float(v) for y, v in ic.groupby(ic.index.year).mean().items()}
        out[s] = r
    return out


def gates(p):
    """Daily market-level gates known at d: crowding spread (extreme) and BTC vol regime."""
    def spread(x, score):
        x = x[x.elig].dropna(subset=[score]).sort_values(score)
        return x["F7"].iloc[-K:].mean() - x["F7"].iloc[:K].mean() if len(x) >= 2 * K + 2 else np.nan
    return spread


def simulate(p, score, design, direction, d0, d1, rebalance="weekly"):
    sign = 1 if direction == "R" else -1          # R: short high score
    P = p[(p.date >= d0) & (p.date <= d1)]
    dates = sorted(P.date.unique())
    by = {d: g.set_index("symbol") for d, g in P.groupby("date")}
    # extreme-crowding gate, expanding 70th pct of the spread up to d-1 (uses full pre-d history)
    sp = {}
    for d, g in p[p.date <= d1].groupby("date"):
        x = g[g.elig].dropna(subset=[score]).sort_values(score)
        sp[d] = x["F7"].iloc[-K:].mean() - x["F7"].iloc[:K].mean() if len(x) >= 2 * K + 2 else np.nan
    sp = pd.Series(sp).sort_index()
    thr = sp.shift(1).expanding(min_periods=180).quantile(0.70)
    w = pd.Series(dtype=float); rows = []
    for d in dates:
        day = by[d]; cost = 0.0; turn = 0.0
        is_reb = (d.dayofweek == 0) if rebalance == "weekly" else True
        if is_reb:
            e = day[day.elig].dropna(subset=[score]).sort_values(score)
            on = len(e) >= 2 * K + 2
            if design == "C3": on = on and pd.notna(thr.get(d)) and sp.get(d) > thr.get(d)
            if design == "C4": on = on and day["btc_rvol_tercile"].dropna().eq(2).any()
            tgt = pd.Series(dtype=float)
            if on:
                hi_side = list(e.index[-K:]); lo_side = list(e.index[:K])
                if design in ("C2", "C3", "C4"):
                    top5, bot5 = set(e.index[-BAND:]), set(e.index[:BAND])
                    held_hi = [s for s in w.index if w[s] * sign < 0 and s in top5]
                    held_lo = [s for s in w.index if w[s] * sign > 0 and s in bot5]
                    hi_side = (held_hi + [s for s in e.index[::-1] if s not in held_hi])[:K]
                    lo_side = (held_lo + [s for s in e.index if s not in held_lo])[:K]
                tgt = pd.concat([pd.Series(-sign * 0.5 / K, index=hi_side), pd.Series(sign * 0.5 / K, index=lo_side)])
            idx = w.index.union(tgt.index)
            dw = (tgt.reindex(idx).fillna(0) - w.reindex(idx).fillna(0)).abs()
            cb = day["cost_bps"].reindex(idx).fillna(10.0)
            turn = float(dw.sum()); cost = float((dw * cb).sum() / 1e4)
            w = tgt[tgt != 0]
        r = day["ret_long_simple"].reindex(w.index).fillna(0); rp = day["ret_price"].reindex(w.index).fillna(0)
        fh = day["funding_hold"].reindex(w.index).fillna(0)
        gross = float((w * r).sum())
        rows.append(dict(date=d, gross=gross, price=float((w * rp).sum()), funding=float(-(w * fh).sum()),
                         long_leg=float((w.clip(lower=0) * r).sum()), short_leg=float((w.clip(upper=0) * r).sum()),
                         cost=cost, turnover=turn, net=gross - cost, n=int((w != 0).sum())))
        w = w * (1 + rp) / (1 + float((w * rp).sum()))
    return pd.DataFrame(rows).set_index("date")


def perf(bt):
    r = bt["net"]; eq = (1 + r).cumprod(); sr = r.mean() / r.std() * np.sqrt(365) if r.std() else np.nan
    g = bt["gross"].sum()
    return dict(net_sharpe=float(sr), gross_sharpe=float(bt.gross.mean() / bt.gross.std() * np.sqrt(365)) if bt.gross.std() else np.nan,
                ann_net=float(r.mean() * 365), ann_gross=float(bt.gross.mean() * 365), ann_cost=float(bt.cost.mean() * 365),
                ann_price=float(bt.price.mean() * 365), ann_funding=float(bt.funding.mean() * 365),
                ann_long=float(bt.long_leg.mean() * 365), ann_short=float(bt.short_leg.mean() * 365),
                cost_share_of_gross=float(bt.cost.sum() / g) if g > 0 else None,
                total_net=float(eq.iloc[-1] - 1), max_dd=float((eq / eq.cummax() - 1).min()),
                ann_turnover=float(bt.turnover.mean() * 365), days_in_market=float((bt.n > 0).mean()),
                breakeven_bps=float(g / bt.turnover.sum() * 1e4) if bt.turnover.sum() else None)


def dsr(r, n_trials, sr_std_daily):
    r = r.dropna(); sr = r.mean() / r.std(); gm = 0.5772156649; n = max(n_trials, 2)
    e = sr_std_daily * ((1 - gm) * norm.ppf(1 - 1 / n) + gm * norm.ppf(1 - 1 / (n * np.e)))
    z = (sr - e) * np.sqrt(len(r) - 1) / np.sqrt(1 - skew(r) * sr + (kurtosis(r, fisher=False) - 1) / 4 * sr ** 2)
    return dict(dsr=float(norm.cdf(z)), sr_ann=float(sr * np.sqrt(365)), sr0_ann=float(e * np.sqrt(365)), n_trials=n)


def research():
    p = load(False)
    s0 = step0(p, VAL0, VAL1)
    ok = {k: v for k, v in s0.items() if v["lo"] > 0}
    sig = max(ok, key=lambda k: ok[k]["mean"]) if ok else "S6"
    res = {"step0": s0, "signal": sig, "signal_rule": "best IC with CI lo>0" if ok else "default S6 (none passed)"}
    cands, bts = {}, {}
    for des in ["C1", "C2", "C3", "C4"]:
        for dr in ["R", "F"]:
            bt = simulate(p, sig, des, dr, VAL0, VAL1); name = f"{des}-{dr}"; bts[name] = bt
            c = perf(bt)
            c["h1_sharpe"] = perf(bt[bt.index < "2023-01-01"])["net_sharpe"]
            c["h2_sharpe"] = perf(bt[bt.index >= "2023-01-01"])["net_sharpe"]
            c["by_year"] = {int(y): perf(b) for y, b in bt.groupby(bt.index.year)}
            cands[name] = c
    best = max(cands, key=lambda k: cands[k]["net_sharpe"])
    srs = np.array([bts[k]["net"].mean() / bts[k]["net"].std() for k in bts])
    n_tr = N_V1 + 6 + 8
    d = dsr(bts[best]["net"], n_tr, float(np.std(srs, ddof=1)))
    wf = {}
    for Y in [2022, 2023, 2024]:
        pick = max(bts, key=lambda k: (lambda b: b.net.mean() / b.net.std())(bts[k][bts[k].index.year < Y]))
        b = bts[pick][bts[pick].index.year == Y]
        wf[Y] = dict(pick=pick, net_sharpe=perf(b)["net_sharpe"], ann_net=perf(b)["ann_net"])
    wf_ret = pd.concat([bts[wf[Y]["pick"]][bts[wf[Y]["pick"]].index.year == Y] for Y in wf])
    ref = simulate(p, sig, "C1", "R", VAL0, VAL1, rebalance="daily")
    go = cands[best]["net_sharpe"] > 0 and d["dsr"] > 0.5 and cands[best]["h1_sharpe"] > 0 and cands[best]["h2_sharpe"] > 0
    res.update(candidates=cands, chosen=best, dsr=d, walk_forward=wf, walk_forward_all=perf(wf_ret),
               daily_reference=perf(ref), go=bool(go))
    (HERE / "v2_research.json").write_text(json.dumps(res, indent=1, default=float))
    for k, b in bts.items(): b.to_parquet(HERE / f"bt_val_{k}.parquet")
    ref.to_parquet(HERE / "bt_val_daily_reference.parquet")
    return res


def oos():
    res = json.loads((HERE / "v2_research.json").read_text())
    lock = HERE / "V2_OOS_RUN.lock"
    if lock.exists(): raise SystemExit("v2 OOS already run: " + lock.read_text())
    lock.write_text(pd.Timestamp.now(tz="UTC").isoformat())
    p = load(True)
    des, dr = res["chosen"].split("-")
    bt = simulate(p, res["signal"], des, dr, OOS0, OOS1)
    bt.to_parquet(HERE / "bt_oos_2025.parquet")
    s0 = step0(p, OOS0, OOS1 - pd.Timedelta(days=7))
    out = dict(note="2025 was opened for v1 on 2026-10-27; this is a re-used, no-longer-clean holdout",
               chosen=res["chosen"], signal=res["signal"], perf_2025=perf(bt),
               signal_ic_2025={k: {kk: v[kk] for kk in ("mean", "lo", "hi")} for k, v in s0.items()})
    (HERE / "v2_oos.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    print(json.dumps(research() if sys.argv[1] == "research" else oos(), indent=1, default=float)[:6000])
