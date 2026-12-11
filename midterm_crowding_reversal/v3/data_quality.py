"""Data-quality and point-in-time checks for the v3 raw sources (no return statistic is computed).

    python midterm_crowding_reversal/v3/data_quality.py   -> v3/outputs/final/data_quality.json
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.pop("V3_DRYRUN", None)
import final  # noqa: E402
import lib  # noqa: E402
import pandas as pd  # noqa: E402

SRC = {"2020-01..2025-12": lib.REPO / "data" / "crypto" / "market",
       "2026-01..2026-10": lib.ROOT / "v2" / "data_2026" / "raw",
       "holdout 2026-11-01..2026-12-07 01:00": lib.HERE / "data_holdout" / "raw"}


def raw_checks(folder: Path) -> dict:
    k = pd.read_parquet(folder / "perps_1h.parquet"); pr = pd.read_parquet(folder / "premium_index_1h.parquet")
    f = pd.read_parquet(folder / "funding_rate.parquet")
    out = dict(rows_klines=len(k), rows_premium=len(pr), rows_funding=len(f), symbols=int(k.symbol.nunique()),
               dup_klines=int(k.duplicated(["timestamp", "symbol"]).sum()), dup_premium=int(pr.duplicated(["timestamp", "symbol"]).sum()),
               dup_funding=int(f.duplicated(["timestamp", "symbol"]).sum()),
               ohlc_violations=int(((k.high < k[["open", "close"]].max(axis=1)) | (k.low > k[["open", "close"]].min(axis=1))).sum()),
               non_positive=int((k[["open", "high", "low", "close"]] <= 0).any(axis=1).sum()))
    miss = {}
    for s, g in k.groupby("symbol"):
        t = pd.to_datetime(g.timestamp, utc=True)
        full = pd.date_range(t.min(), t.max(), freq="h")
        miss[s] = int(len(full) - t.nunique())
    out["missing_hourly_bars"] = {s: v for s, v in miss.items() if v}
    vol0 = k.groupby("symbol").quote_volume.sum()
    out["zero_volume_symbols"] = [s for s, v in vol0.items() if v == 0]
    out["funding_symbols"] = int(f.symbol.nunique())
    if "funding_interval_hours" in f:
        out["funding_interval_counts"] = {str(int(a)): int(b) for a, b in f.funding_interval_hours.value_counts().items()}
    return out


def main():
    res = {name: raw_checks(path) for name, path in SRC.items()}
    panel = final.build_full_panel()
    p = lib.prepare(panel)
    # point in time: every feature row's latest input event must be at or before the decision time
    late = (p["available_at"] > p["decision_ts"]).sum()
    hold = p[(p.date >= lib.HOLD0) & (p.date <= lib.HOLD1)]
    res["pit"] = dict(rows=len(p), available_after_decision=int(late), max_funding_delay_h=float(p["funding_delay_h"].max()),
                      min_funding_delay_h=float(p["funding_delay_h"].min()))
    res["universe_per_day"] = {per: {u: float(p[(p.date >= a) & (p.date <= b)].groupby("date")[u].sum().mean())
                                     for u in ["u_all", "u100", "top10"]}
                               for per, (a, b) in final.PERIODS.items()}
    res["holdout_panel"] = dict(days=int(hold.date.nunique()), rows=len(hold),
                                missing_exec=int(hold[hold.u_all].px_exec_next.isna().sum()),
                                top10_names=sorted(hold[hold.top10].symbol.unique().tolist()),
                                settlements_per_day=hold.groupby("symbol").n_settlements.mean().round(2).to_dict())
    lib.jdump(res, lib.OUT / "final" / "data_quality.json")
    print(json.dumps(res, indent=1, default=str)[:4000])


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
