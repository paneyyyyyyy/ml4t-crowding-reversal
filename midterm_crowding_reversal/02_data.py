"""Step 2: data quality report and the three-level PIT check (no returns are evaluated here).

Outputs: outputs/data_checks.json, outputs/pit_table.csv, fig_knowledge_delay.png,
fig_tradable_count.png, fig_first_listing.png
"""

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl

from data.build_panel import load_raw
from src.config import FEATURES, OUT, PROCESSED, SETUP, research_only
from src.ledger import log_run
from src.pit import LEAK_THRESHOLD, PITValidator

hourly, prem, fund = load_raw()
hourly, prem, fund = (research_only(d, "timestamp") for d in (hourly, prem, fund))
panel = research_only(pd.read_parquet(PROCESSED / "panel.parquet"))

# ---------- quality
dup = {n: int(d.duplicated(["timestamp", "symbol"]).sum()) for n, d in
       [("klines", hourly), ("premium", prem), ("funding", fund)]}
ohlc_bad = int(((hourly["high"] < hourly[["open", "close"]].max(axis=1)) |
                (hourly["low"] > hourly[["open", "close"]].min(axis=1))).sum())
nonpos = int((hourly[["open", "high", "low", "close"]] <= 0).any(axis=1).sum())
gaps = {}
for s, g in hourly.groupby("symbol"):
    full = pd.date_range(g["timestamp"].min(), g["timestamp"].max(), freq="h")
    gaps[s] = int(len(full) - g["timestamp"].nunique())
first = hourly.groupby("symbol")["timestamp"].min().dt.strftime("%Y-%m-%d").to_dict()
intervals = fund.groupby(["symbol", "funding_interval_hours"]).size().unstack(fill_value=0)
non8 = {s: int(r.drop(8, errors="ignore").sum()) for s, r in intervals.iterrows() if r.drop(8, errors="ignore").sum() > 0}
settle_per_day = panel.loc[panel["tradable"], "n_settlements"].value_counts().sort_index().to_dict()
missing_exec = int((panel["eligible"] & panel["px_exec"].isna()).sum())
ntrad = panel.groupby("date")["tradable"].sum()
flat_days = int((ntrad < 8).sum())

# ---------- PIT level 1: values
assert (panel["available_at"] <= panel["decision_ts"]).all(), "a feature uses information after 00:00 UTC"
delay = panel["funding_delay_h"].dropna()
neg_delay = int((delay < 0).sum())

# Ch.02 validator, per symbol on the daily panel; label return as the 'next price return'.
leak_rows = []
for s, g in panel.sort_values("date").groupby("symbol"):
    g = g.dropna(subset=["px_exec"]).copy()
    g["leaky_control"] = g["px_exec_next"] / g["px_exec"] - 1   # tomorrow's return: must be flagged
    v = PITValidator(pl.from_pandas(g[["date", "px_exec", "leaky_control"] + FEATURES].reset_index(drop=True)),
                     date_col="date")
    for c in FEATURES + ["leaky_control"]:
        r = v.check_future_leakage(c, price_col="px_exec", return_shaped=True)
        leak_rows.append(dict(symbol=s, **r))
    mono = v.check_monotonic_dates()
    gap = v.check_date_gaps()
    leak_rows.append(dict(symbol=s, feature="_dates", scale_invariant_corr=np.nan,
                          severity="mono" if mono["is_monotonic"] else "NOT_MONO", violation=mono["violation"],
                          gaps_over_5d=gap["gaps_above_threshold"]))
leak = pd.DataFrame(leak_rows)
by_feat = (leak[leak["feature"] != "_dates"].groupby("feature")["scale_invariant_corr"]
           .agg(lambda x: float(np.nanmax(np.abs(x)))).rename("max_abs_corr").reset_index())
by_feat["flagged"] = by_feat["max_abs_corr"] > LEAK_THRESHOLD
dates_ok = bool((~leak.loc[leak["feature"] == "_dates", "violation"].astype(bool)).all())

pit = pd.DataFrame([
    dict(level="數值", check="所有特徵 available_at <= 00:00 UTC；資金費只用已結算值；Ch.02 PITValidator 洩漏檢查",
         result="PASS" if (neg_delay == 0 and not by_feat.loc[by_feat.feature != "leaky_control", "flagged"].any()
                           and by_feat.loc[by_feat.feature == "leaky_control", "flagged"].all()) else "FAIL",
         note=f"資金費知識延遲 {delay.min():.0f}–{delay.max():.0f} 小時，負值 {neg_delay} 筆；對照組(明日報酬)被抓到="
              f"{bool(by_feat.loc[by_feat.feature == 'leaky_control', 'flagged'].all())}"),
    dict(level="股票池", check="合格條件只用 t 之前資料；包含已下市幣種",
         result="FAIL（揭露）", note="上市天數與 30 日成交額只用 t 之前；但資料只有存續合約（無 LUNA、FTT 等），報酬偏高"),
    dict(level="代號", check="合約更名、重新上市（如 1000SHIB）",
         result="N/A", note="19 檔皆為原始代號，無 1000x 或更名；逐一檢查 symbol 清單"),
    dict(level="日期", check="PITValidator 日期單調、缺口 > 5 天", result="PASS" if dates_ok else "FAIL",
         note=f"每檔缺 1h K 棒合計 {sum(gaps.values())} 根；缺棒當天不交易"),
])
pit.to_csv(OUT / "pit_table.csv", index=False, encoding="utf-8-sig")
by_feat.to_csv(OUT / "pit_leakage_by_feature.csv", index=False)

# ---------- figures
fig, ax = plt.subplots(figsize=(7, 3.2))
ax.hist(delay, bins=np.arange(-0.5, 9, 1), color="#1f4e9c")
ax.set_xlabel("決策時點 - 最後一次資金費結算時間（小時）"); ax.set_ylabel("筆數")
ax.set_title("知識延遲：資金費都在決策前已結算（負值＝洩漏）")
fig.tight_layout(); fig.savefig(OUT / "fig_knowledge_delay.png", dpi=150); plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 3.2))
ntrad.plot(ax=ax, color="#1f4e9c"); ax.axhline(8, ls="--", c="r", lw=1, label="最少 8 檔才交易")
ax.set_ylabel("可交易檔數"); ax.set_title("每日可交易檔數（上市滿 60 天、30 日均成交額 >= 2,000 萬 USDT）"); ax.legend()
fig.tight_layout(); fig.savefig(OUT / "fig_tradable_count.png", dpi=150); plt.close(fig)

checks = dict(rows_hourly=len(hourly), rows_premium=len(prem), rows_funding=len(fund),
              panel_rows=len(panel), symbols=int(panel["symbol"].nunique()),
              panel_first=str(panel["date"].min().date()), panel_last=str(panel["date"].max().date()),
              duplicates=dup, ohlc_violations=ohlc_bad, non_positive_prices=nonpos,
              missing_hourly_bars=gaps, first_bar=first, non_8h_settlements=non8,
              settlements_per_holding_day=settle_per_day, eligible_missing_exec_bar=missing_exec,
              days_fewer_than_8_tradable=flat_days, first_tradable_day=str(ntrad[ntrad >= 8].index.min().date()),
              tradable_min_max=[int(ntrad.min()), int(ntrad.max())],
              tradable_mean_2021_2024=float(ntrad[ntrad.index >= "2021-01-01"].mean()),
              funding_delay_h=[float(delay.min()), float(delay.max())], negative_delay=neg_delay,
              pit_dates_ok=dates_ok, leak_threshold=LEAK_THRESHOLD,
              leakage=by_feat.to_dict("records"), panel_hash=(PROCESSED / "panel_hash.txt").read_text())
(OUT / "data_checks.json").write_text(json.dumps(checks, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
log_run("data", "pit_and_quality", {"eligibility": SETUP["universe"]}, "2020-2024", "data",
        {"pit": pit["result"].tolist(), "flat_days": flat_days}, "PROCEED", counts_as_trial=False, n_configs=0,
        note="data checks only, no return statistic")
print(pit.to_string()); print(json.dumps({k: checks[k] for k in ["panel_rows", "first_tradable_day", "tradable_min_max", "non_8h_settlements"]}, default=str))
