"""Download 2026 Binance USDT-M monthly archives for the 19 symbols (same source/format as
../data/download_binance.py) into v2/data_2026/raw/. Nothing here computes a return.

    python v2/download_2026.py
"""
from __future__ import annotations
import importlib.util, json, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("dl", HERE.parent / "data" / "download_binance.py")
dl = importlib.util.module_from_spec(spec); spec.loader.exec_module(dl)

OUT = HERE / "data_2026" / "raw"
START, END = "2026-01", "2026-10"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    man = {"source": dl.BASE, "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "months": [START, END], "files": {}}
    for kind, fname in {"klines": "perps_1h.parquet", "premium": "premium_index_1h.parquet",
                        "funding": "funding_rate.parquet"}.items():
        tasks = [(s, m) for s in dl.SYMBOLS for m in dl.months(START, END)]
        with ThreadPoolExecutor(max_workers=12) as pool:
            res = list(pool.map(lambda t: (t, dl.fetch(kind, *t)), tasks))
        missing = [f"{s} {m}" for (s, m), d in res if d is None]
        out = dl.to_frame(kind, [d for _, d in res if d is not None])
        out.to_parquet(OUT / fname, index=False)
        man["files"][fname] = dict(rows=len(out), symbols=int(out.symbol.nunique()),
                                   first=str(out.timestamp.min()), last=str(out.timestamp.max()), missing=missing)
        print(kind, len(out), "rows", out.timestamp.min(), "->", out.timestamp.max(), "missing", len(missing), flush=True)
    (HERE / "data_2026" / "download_manifest_2026.json").write_text(json.dumps(man, indent=1))


if __name__ == "__main__":
    sys.exit(main())
