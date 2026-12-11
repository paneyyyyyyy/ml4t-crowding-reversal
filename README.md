# Group 7 · Crypto perpetuals crowding reversal (ML4T final)

Final report: [`midterm_crowding_reversal/report/final/Group7_ML4T_Final_Report.pdf`](midterm_crowding_reversal/report/final/Group7_ML4T_Final_Report.pdf)

The final spec (v3) ranks Binance USDT-M perpetuals by their 7-day mean funding rate. Each Monday it goes long the 2 least crowded and short the 2 most crowded of the 10 most liquid coins, and holds for a week.
It was chosen on 2021–2024 only by the rules in [`v3/protocol_v3.md`](midterm_crowding_reversal/v3/protocol_v3.md), frozen in
[`v3/setup_v3.yaml`](midterm_crowding_reversal/v3/setup_v3.yaml) (git tag `v3-frozen`), and tested once on the holdout
2026-11-02 … 2026-12-06. Verdict: **No-Go**. Holdout net Sharpe was +1.77, but the IC was −0.004 with a 95% CI of [−0.21, +0.21], and the validation Deflated Sharpe was 0.19 with 61 trials.

## Layout

```
README.md                     this file
README_HANDOFF.md             midterm hand-off notes (v1, v2)
docs/                         course guides, teacher feedback, final experiment plan
data/crypto/market/           raw Binance archives 2020-01..2025-12 (parquet, not in git: rebuild below)
midterm_crowding_reversal/
  setup.yaml, 02_..08_*.py    v1 (midterm, daily LightGBM), src/ shared feature/label code
  v2/                         v2 (weekly + band), 2026-01..10 data downloader
  v3/                         FINAL: protocol, lib, research, setup_v3.yaml, holdout downloader, final run, figures, report
  run_log.csv                 research ledger (v1 + v2 backfill + v3), source of the DSR trial count
  report/final/               final report (PDF + HTML)
```

## Rebuild everything from the repository root

Python 3.11. Install the pinned versions. LightGBM must be imported before torch on macOS; `v3/lib.py` does this.

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r midterm_crowding_reversal/v3/requirements_v3.txt
```

1. Raw data. All sources are public, so no API key is needed:

```bash
python midterm_crowding_reversal/data/download_binance.py      # 2020-01 .. 2025-12  -> data/crypto/market/
python midterm_crowding_reversal/v2/download_2026.py           # 2026-01 .. 2026-10  -> v2/data_2026/raw/
python midterm_crowding_reversal/v3/download_holdout.py        # 2026-11-01 .. 2026-12-07 01:00 -> v3/data_holdout/raw/
```

2. Research panel (2020–2024 only):

```bash
python midterm_crowding_reversal/data/build_panel.py
```

3. Experiments A and B (2021–2024). This appends ledger rows, so run it in a copy of the repository to reproduce:

```bash
python midterm_crowding_reversal/v3/research.py                # -> v3/outputs/research.json
```

4. Headline table, holdout and seen periods. The single official run is already locked (`v3/outputs/V3_HOLDOUT.lock`). To reproduce every number without touching the lock, run the dry-run mode in a copy, or delete the lock in that copy only:

```bash
python midterm_crowding_reversal/v3/final.py                   # -> v3/outputs/final/final.json (headline table)
python midterm_crowding_reversal/v3/data_quality.py            # -> v3/outputs/final/data_quality.json
python midterm_crowding_reversal/v3/make_figures.py            # -> v3/outputs/figs/*.png
python midterm_crowding_reversal/v3/build_report.py            # -> report/final/Group7_ML4T_Final_Report.{html,pdf}
```

The headline table is section 7 of the report; its numbers are under `perf`, `ic`, `overlay`, `dsr` in `v3/outputs/final/final.json`.
`V3_DRYRUN=1 python midterm_crowding_reversal/v3/final.py` exercises the same code on already-seen data (fake holdout 2026-10-05..25) without a lock or ledger row.

## Research discipline

- `v3/protocol_v3.md` was committed (b1125ef) before any v3 return was computed. `setup_v3.yaml` was committed and tagged (`v3-frozen`, 70a8399) before the holdout data was downloaded.
- The holdout was run once. A first attempt crashed while building the panel (mixed timestamp resolutions), before any statistic was computed. It is recorded in `v3/outputs/V3_HOLDOUT_attempt1_crashed.lock` and `final_log_attempt1.txt` and disclosed in report section 2.
- Never rerun v1's `08_holdout.py` or `v2/oos_2026.py run`; their lock files record the midterm looks.
- Known bias: the sample contains only the 19 surviving coins (no LUNA, FTT).

## Slides

`python midterm_crowding_reversal/v3/slides/export_data.py` then `node midterm_crowding_reversal/v3/slides/build_deck.js midterm_crowding_reversal/report/final/Group7_ML4T_Final_Presentation.pptx` (needs `npm install pptxgenjs`). 12 slides, speaker notes in Chinese.
