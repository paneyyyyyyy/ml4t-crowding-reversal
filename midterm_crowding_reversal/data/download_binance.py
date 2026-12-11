"""Download Binance USDT-M perpetual data from the public archive (no API key).

Source: https://data.binance.vision (the same archive the textbook's downloaders use).
Writes into the textbook data store so ``data.load_crypto_perps`` can read it too:

    data/crypto/market/perps_1h.parquet          1h OHLCV klines
    data/crypto/market/premium_index_1h.parquet  1h premium index klines
    data/crypto/market/funding_rate.parquet      every official funding settlement

Usage (from the repo root):
    python midterm_crowding_reversal/data/download_binance.py
"""

from __future__ import annotations

import io
import json
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yaml

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
REPO = PROJ.parent
OUT_DIR = REPO / "data" / "crypto" / "market"
BASE = "https://data.binance.vision/data/futures/um/monthly"
KLINE_COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
              "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore"]

SETUP = yaml.safe_load((PROJ / "setup.yaml").read_text(encoding="utf-8"))
SYMBOLS = SETUP["universe"]["symbols"]
START, END = "2020-01", "2025-12"


def months(start: str, end: str) -> list[str]:
    return [p.strftime("%Y-%m") for p in pd.period_range(start, end, freq="M")]


def _read_zip(content: bytes, names: list[str] | None) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        raw = z.read(z.namelist()[0])
    first = raw.split(b"\n", 1)[0]
    has_header = any(c.isalpha() for c in first.decode(errors="ignore"))
    if names is None:
        return pd.read_csv(io.BytesIO(raw))
    return pd.read_csv(io.BytesIO(raw), header=0 if has_header else None, names=names)


def fetch(kind: str, symbol: str, month: str) -> pd.DataFrame | None:
    if kind == "funding":
        url = f"{BASE}/fundingRate/{symbol}/{symbol}-fundingRate-{month}.zip"
    else:
        sub = "klines" if kind == "klines" else "premiumIndexKlines"
        url = f"{BASE}/{sub}/{symbol}/1h/{symbol}-1h-{month}.zip"
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=60)
            break
        except requests.RequestException:
            if attempt == 3:
                raise
    if r.status_code == 404:
        return None
    r.raise_for_status()
    df = _read_zip(r.content, None if kind == "funding" else KLINE_COLS)
    df["symbol"] = symbol
    return df


def to_frame(kind: str, frames: list[pd.DataFrame]) -> pd.DataFrame:
    df = pd.concat(frames, ignore_index=True)
    if kind == "funding":
        df["timestamp"] = pd.to_datetime(df["calc_time"], unit="ms", utc=True).dt.floor("h")
        df["funding_rate"] = df["last_funding_rate"].astype(float)
        df["funding_interval_hours"] = df["funding_interval_hours"].astype(int)
        df = df[["timestamp", "symbol", "funding_interval_hours", "funding_rate"]]
    else:
        ot = pd.to_numeric(df["open_time"])
        # Binance switched some archives to microseconds in 2025
        ot = ot.where(ot < 1e14, ot // 1000)
        df["timestamp"] = pd.to_datetime(ot, unit="ms", utc=True)
        cols = ["open", "high", "low", "close", "volume", "quote_volume"]
        if kind == "premium":
            df = df.rename(columns={c: f"premium_index_{c}" for c in ["open", "high", "low", "close"]})
            cols = [f"premium_index_{c}" for c in ["open", "high", "low", "close"]]
        df[cols] = df[cols].astype(float)
        df = df[["timestamp", "symbol", *cols]]
    return (df.drop_duplicates(["timestamp", "symbol"])
              .sort_values(["symbol", "timestamp"]).reset_index(drop=True))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    targets = {"klines": "perps_1h.parquet", "premium": "premium_index_1h.parquet",
               "funding": "funding_rate.parquet"}
    manifest = {"source": BASE, "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "symbols": SYMBOLS, "months": [START, END], "files": {}}
    for kind, fname in targets.items():
        tasks = [(s, m) for s in SYMBOLS for m in months(START, END)]
        frames, missing = [], 0
        print(f"[{kind}] {len(tasks)} monthly archives", flush=True)
        with ThreadPoolExecutor(max_workers=12) as pool:
            futs = {pool.submit(fetch, kind, s, m): (s, m) for s, m in tasks}
            for i, f in enumerate(as_completed(futs), 1):
                df = f.result()
                if df is None:
                    missing += 1
                else:
                    frames.append(df)
                if i % 200 == 0 or i == len(tasks):
                    print(f"  {i}/{len(tasks)} done, {missing} not listed", flush=True)
        out = to_frame(kind, frames)
        out.to_parquet(OUT_DIR / fname, index=False)
        manifest["files"][fname] = {"rows": int(len(out)), "symbols": int(out["symbol"].nunique()),
                                    "first": str(out["timestamp"].min()), "last": str(out["timestamp"].max()),
                                    "unlisted_months": missing}
        print(f"  saved {len(out):,} rows -> {OUT_DIR / fname}", flush=True)
    (PROJ / "data" / "download_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("done", flush=True)


if __name__ == "__main__":
    sys.exit(main())
