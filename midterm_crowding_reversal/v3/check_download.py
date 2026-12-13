"""Cross-check of the holdout download method on already-seen dates (data check, not a trial).

The holdout used daily archives (klines, premium index) and the public REST API (funding) for 2026-12-01..07,
because the archive publishes funding only as monthly files. Here the same two methods are applied to
2026-10-29..31, which are in the October monthly files downloaded on 2026-11-03 (v2/data_2026/raw), and the
two sources are compared row by row. No return statistic is computed.

    python midterm_crowding_reversal/v3/check_download.py   -> v3/outputs/download_check.json
"""
from __future__ import annotations

import importlib.util
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("dh", HERE / "download_holdout.py")
dh = importlib.util.module_from_spec(spec); spec.loader.exec_module(dh)
dl = dh.dl
DAYS = ["2026-10-29", "2026-10-30", "2026-10-31"]
T0, T1 = pd.Timestamp("2026-10-29", tz="UTC"), pd.Timestamp("2026-10-31 23:59", tz="UTC")
MONTHLY = HERE.parent / "v2" / "data_2026" / "raw"


def funding_api(symbol: str):
    r = requests.get("https://fapi.binance.com/fapi/v1/fundingRate",
                     params=dict(symbol=symbol, startTime=int(T0.timestamp() * 1000), endTime=int(T1.timestamp() * 1000), limit=1000), timeout=60)
    if r.status_code != 200 or not r.json():
        return None
    d = pd.DataFrame(r.json())
    d["timestamp"] = pd.to_datetime(d["fundingTime"], unit="ms", utc=True).dt.floor("h")
    d["funding_rate"] = d["fundingRate"].astype(float)
    return d[["timestamp", "symbol", "funding_rate"]]


def compare(a: pd.DataFrame, b: pd.DataFrame, cols: list[str]) -> dict:
    for d in (a, b):
        d["timestamp"] = pd.to_datetime(d["timestamp"], utc=True).astype("datetime64[ns, UTC]")
    a = a[(a.timestamp >= T0) & (a.timestamp <= T1)]
    b = b[(b.timestamp >= T0) & (b.timestamp <= T1)]
    m = a.merge(b, on=["timestamp", "symbol"], how="outer", suffixes=("_new", "_monthly"), indicator=True)
    both = m[m["_merge"] == "both"]
    diff = {c: float((both[f"{c}_new"] - both[f"{c}_monthly"]).abs().max()) if len(both) else None for c in cols}
    return dict(rows_new=len(a), rows_monthly=len(b), matched=len(both), only_new=int((m["_merge"] == "left_only").sum()),
                only_monthly=int((m["_merge"] == "right_only").sum()), max_abs_diff=diff,
                symbols=int(both.symbol.nunique()))


def monthly_gaps() -> dict:
    days = set(pd.date_range("2026-01-01", "2026-10-31", tz="UTC").date)
    out = {}
    for f in ["perps_1h", "premium_index_1h", "funding_rate"]:
        t = pd.to_datetime(pd.read_parquet(MONTHLY / f"{f}.parquet").timestamp, utc=True)
        out[f] = sorted(str(d) for d in days - set(t.dt.date))
    return out


def holdout_inputs() -> list:
    """Top-10 by 30-day ADV and the rule's 2 longs / 2 shorts on each holdout Monday, with and without the
    2026-10-28 klines missing from the monthly file. Uses volumes and funding only (no returns)."""
    ts = lambda d: d.assign(timestamp=pd.to_datetime(d.timestamp, utc=True).astype("datetime64[ns, UTC]"))
    k, h = ts(pd.read_parquet(MONTHLY / "perps_1h.parquet")), ts(pd.read_parquet(HERE / "data_holdout" / "raw" / "perps_1h.parquet"))
    with ThreadPoolExecutor(max_workers=12) as pool:
        fill = ts(dl.to_frame("klines", [x for x in pool.map(lambda s: dh.fetch_daily("klines", s, "2026-10-28"), dl.SYMBOLS) if x is not None]))
    f = pd.concat([pd.read_parquet(MONTHLY / "funding_rate.parquet"), pd.read_parquet(HERE / "data_holdout" / "raw" / "funding_rate.parquet")])
    f["timestamp"] = pd.to_datetime(f.timestamp, utc=True)

    def adv(kl):
        d = kl.assign(day=kl.timestamp.dt.normalize()).groupby(["symbol", "day"]).quote_volume.sum().reset_index()
        d["date"] = d.day + pd.Timedelta(days=1); d = d.sort_values(["symbol", "date"])
        d["adv"] = d.groupby("symbol").quote_volume.transform(lambda s: s.rolling(30, min_periods=20).mean())
        return d.set_index(["date", "symbol"]).adv
    a0, a1 = adv(pd.concat([k, h])), adv(pd.concat([k, h, fill]))
    fd = f.assign(date=(f.timestamp - pd.Timedelta(microseconds=1)).dt.normalize() + pd.Timedelta(days=1)).groupby(["symbol", "date"]).funding_rate.sum()
    rows = []
    for mon in pd.date_range("2026-11-02", "2026-11-30", freq="7D", tz="UTC"):
        f7 = fd[fd.index.get_level_values("date") <= mon].groupby("symbol").apply(lambda s: s.tail(7).mean())
        pick = lambda t: (sorted(f7.reindex(t).sort_values(kind="stable").index[:2]), sorted(f7.reindex(t).sort_values(kind="stable").index[-2:]))
        t0, t1 = a0.xs(mon, level="date").nlargest(10).index, a1.xs(mon, level="date").nlargest(10).index
        rows.append(dict(monday=str(mon.date()), top10_same=bool(set(t0) == set(t1)), positions_same=pick(t0) == pick(t1),
                         long=pick(t1)[0], short=pick(t1)[1]))
    return rows


def main():
    out = {"window": f"{DAYS[0]}..{DAYS[-1]} (already seen in v2's 2026 out-of-sample run)",
           "method_new": "daily archives (klines, premium) + REST API (funding), as used for the holdout",
           "method_reference": "monthly archives downloaded 2026-11-03 (v2/data_2026/raw)"}
    with ThreadPoolExecutor(max_workers=12) as pool:
        for kind, fname, cols in [("klines", "perps_1h.parquet", ["open", "high", "low", "close", "volume", "quote_volume"]),
                                  ("premium", "premium_index_1h.parquet", [f"premium_index_{c}" for c in ["open", "high", "low", "close"]])]:
            frames = [x for x in pool.map(lambda t: dh.fetch_daily(kind, *t), [(s, d) for s in dl.SYMBOLS for d in DAYS]) if x is not None]
            new = dl.to_frame(kind, frames)
            out[kind] = compare(new, pd.read_parquet(MONTHLY / fname), cols)
        api = [x for x in pool.map(funding_api, dl.SYMBOLS) if x is not None]
    out["funding"] = compare(pd.concat(api, ignore_index=True), pd.read_parquet(MONTHLY / "funding_rate.parquet"), ["funding_rate"])
    out["overlap_identical"] = bool(all(all((x or 0) < 1e-12 for x in out[k]["max_abs_diff"].values()) for k in ("klines", "premium", "funding")))
    out["monthly_gaps_2026"] = monthly_gaps()
    out["holdout_inputs_with_gap_filled"] = holdout_inputs()
    (HERE / "outputs" / "download_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    sys.exit(main())
