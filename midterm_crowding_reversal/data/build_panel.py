"""Build the daily (date, symbol) panel from the raw Binance files.

    python midterm_crowding_reversal/data/build_panel.py

Writes data/processed/panel.parquet (research rows only, date < 2025-01-01) and seals the
holdout rows in data/processed/sealed/panel_holdout.parquet, which only 08_holdout.py reads.
Nothing here computes or prints a return statistic.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import HOLDOUT_START, PROCESSED, RAW, SETUP  # noqa: E402
from src.features import build_features  # noqa: E402
from src.labels import add_labels, exec_prices, funding_hold  # noqa: E402


def load_raw():
    syms = SETUP["universe"]["symbols"]
    hourly = pd.read_parquet(RAW["klines_1h"])
    prem = pd.read_parquet(RAW["premium_1h"])
    fund = pd.read_parquet(RAW["funding"])
    out = []
    for d in (hourly, prem, fund):
        d = d[d["symbol"].isin(syms)].copy()
        d["timestamp"] = pd.to_datetime(d["timestamp"], utc=True)
        out.append(d.sort_values(["symbol", "timestamp"]).reset_index(drop=True))
    return out


def build() -> pd.DataFrame:
    hourly, prem, fund = load_raw()
    feats = build_features(hourly, prem, fund)
    px = exec_prices(hourly)
    fh = funding_hold(fund)
    panel = feats.merge(px, on=["date", "symbol"], how="left").merge(fh, on=["date", "symbol"], how="left")
    panel = add_labels(panel)
    u = SETUP["universe"]
    panel["eligible"] = (panel["listing_days"] >= u["min_listing_days"]) & (panel["adv_30d"] >= u["min_adv_usdt"])
    # the rule needs funding; other features missing early (e.g. premium archive history) are
    # treated as neutral (rank 0) by the models rather than blocking the day
    feats_ok = panel[["funding_z_30d", "rev_1d", "rvol_7d", "rvol_20d"]].notna().all(axis=1)
    panel["tradable"] = panel["eligible"] & panel["px_exec"].notna() & panel["px_exec_next"].notna() & feats_ok
    panel["n_tradable"] = panel.groupby("date")["tradable"].transform("sum")
    return panel.sort_values(["date", "symbol"]).reset_index(drop=True)


def main() -> None:
    panel = build()
    research = panel[panel["date"] < HOLDOUT_START]
    sealed = panel[panel["date"] >= HOLDOUT_START]
    research.to_parquet(PROCESSED / "panel.parquet", index=False)
    (PROCESSED / "sealed").mkdir(exist_ok=True)
    sealed.to_parquet(PROCESSED / "sealed" / "panel_holdout.parquet", index=False)
    h = hashlib.sha256(pd.util.hash_pandas_object(research.drop(columns=[]), index=False).values.tobytes()).hexdigest()[:12]
    (PROCESSED / "panel_hash.txt").write_text(h, encoding="utf-8")
    print(f"research panel {len(research):,} rows, {research['date'].min().date()}..{research['date'].max().date()}, hash {h}")
    print(f"sealed holdout rows: {len(sealed):,} (not inspected)")


if __name__ == "__main__":
    main()
