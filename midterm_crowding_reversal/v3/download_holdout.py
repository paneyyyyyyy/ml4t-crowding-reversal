"""Download the v3 holdout raw data (protocol_v3.md section 0). Run ONLY after setup_v3.yaml is committed.

    python midterm_crowding_reversal/v3/download_holdout.py

Holdout decisions 2026-11-02 .. 2026-12-06, last exit 2026-12-07 01:00 UTC. Sources (all public, no key):
  * 2026-11 monthly archives (klines, premium index, funding)    data.binance.vision
  * 2026-12-01 .. 2026-12-07 daily archives (klines, premium)    data.binance.vision
  * funding settlements 2026-12-01 .. 2026-12-07 01:00           fapi.binance.com /fapi/v1/fundingRate
    (the archive publishes funding only as monthly files)
Writes v3/data_holdout/raw/*.parquet and a manifest. Nothing here computes a return.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yaml

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("dl", HERE.parent / "data" / "download_binance.py")
dl = importlib.util.module_from_spec(spec); spec.loader.exec_module(dl)
OUT = HERE / "data_holdout" / "raw"
DAILY = "https://data.binance.vision/data/futures/um/daily"
DAYS = [d.strftime("%Y-%m-%d") for d in pd.date_range("2026-12-01", "2026-12-07")]
F_END = pd.Timestamp("2026-12-07 01:00", tz="UTC")


def check_frozen():
    setup = yaml.safe_load((HERE / "setup_v3.yaml").read_text(encoding="utf-8"))
    assert setup.get("frozen_at"), "setup_v3.yaml is not frozen"
    dirty = subprocess.run(["git", "status", "--porcelain", "--", str(HERE / "setup_v3.yaml")],
                           capture_output=True, text=True, cwd=HERE).stdout.strip()
    assert not dirty, "setup_v3.yaml has uncommitted changes: commit the frozen spec first"


def fetch_daily(kind: str, symbol: str, day: str):
    sub = "klines" if kind == "klines" else "premiumIndexKlines"
    r = requests.get(f"{DAILY}/{sub}/{symbol}/1h/{symbol}-1h-{day}.zip", timeout=60)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    df = dl._read_zip(r.content, dl.KLINE_COLS); df["symbol"] = symbol
    return df


def fetch_funding_api(symbol: str) -> pd.DataFrame | None:
    t0 = int(pd.Timestamp("2026-12-01", tz="UTC").timestamp() * 1000)
    t1 = int(F_END.timestamp() * 1000)
    r = requests.get("https://fapi.binance.com/fapi/v1/fundingRate",
                     params=dict(symbol=symbol, startTime=t0, endTime=t1, limit=1000), timeout=60)
    if r.status_code != 200 or not r.json():
        return None
    d = pd.DataFrame(r.json())
    d["timestamp"] = pd.to_datetime(d["fundingTime"], unit="ms", utc=True).dt.floor("h")
    d["funding_rate"] = d["fundingRate"].astype(float)
    return d[["timestamp", "symbol", "funding_rate"]]


def main():
    check_frozen()
    OUT.mkdir(parents=True, exist_ok=True)
    man = {"downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "symbols": dl.SYMBOLS,
           "monthly": "2026-11", "daily": [DAYS[0], DAYS[-1]], "funding_api_end": str(F_END), "files": {}}
    with ThreadPoolExecutor(max_workers=12) as pool:
        for kind, fname in {"klines": "perps_1h.parquet", "premium": "premium_index_1h.parquet"}.items():
            mon = list(pool.map(lambda s: dl.fetch(kind, s, "2026-11"), dl.SYMBOLS))
            day = list(pool.map(lambda t: fetch_daily(kind, *t), [(s, d) for s in dl.SYMBOLS for d in DAYS]))
            out = dl.to_frame(kind, [x for x in mon + day if x is not None])
            out = out[out["timestamp"] <= F_END]
            out.to_parquet(OUT / fname, index=False)
            man["files"][fname] = dict(rows=len(out), symbols=int(out.symbol.nunique()), first=str(out.timestamp.min()),
                                       last=str(out.timestamp.max()))
            print(kind, len(out), out.timestamp.min(), "->", out.timestamp.max(), flush=True)
        mon = [x for x in pool.map(lambda s: dl.fetch("funding", s, "2026-11"), dl.SYMBOLS) if x is not None]
        f_nov = dl.to_frame("funding", mon)
        api = [x for x in pool.map(fetch_funding_api, dl.SYMBOLS) if x is not None]
    f_dec = pd.concat(api, ignore_index=True)
    # interval = hours since the coin's previous settlement (the archive's funding_interval_hours)
    f = pd.concat([f_nov, f_dec], ignore_index=True).drop_duplicates(["timestamp", "symbol"]).sort_values(["symbol", "timestamp"])
    gap = f.groupby("symbol")["timestamp"].diff().dt.total_seconds() / 3600
    f["funding_interval_hours"] = f["funding_interval_hours"].fillna(gap).fillna(8).astype(int)
    f = f[f["timestamp"] <= F_END][["timestamp", "symbol", "funding_interval_hours", "funding_rate"]]
    f.to_parquet(OUT / "funding_rate.parquet", index=False)
    man["files"]["funding_rate.parquet"] = dict(rows=len(f), symbols=int(f.symbol.nunique()), first=str(f.timestamp.min()),
                                                last=str(f.timestamp.max()), api_rows=len(f_dec))
    print("funding", len(f), f.timestamp.min(), "->", f.timestamp.max(), flush=True)
    (HERE / "data_holdout" / "download_manifest_holdout.json").write_text(json.dumps(man, indent=1))


if __name__ == "__main__":
    sys.exit(main())
