# 加密永續合約擁擠度反轉（Crypto Perps Crowding Reversal）

ML4T 期中專題。每天 00:00 UTC 用資金費率與溢價替 19 檔 Binance USDT 永續合約打擁擠度分數，
01:00 開盤做空最擁擠 3 檔、做多最不擁擠 3 檔，持有 24 小時；報酬含實際收付的資金費，扣每邊 7 bp。

## 研究紀律

- `setup.yaml`（交易設定 v1）與 `protocol.md`（驗證協定）在下載任何資料前凍結（2026-10-26）。
- `run_log.csv`：每次看結果都記一筆；Deflated Sharpe 的試驗數由它計算。
- 2025 年是封存 holdout：研究程式讀不到；`08_holdout.py` 寫 lock 檔後只能跑一次，且需負責人同意。

## 重現

```bash
# 1. 資料（repo 根目錄；Binance 公開資料庫，免 API key）
python midterm_crowding_reversal/data/download_binance.py
# 2. 研究步驟（不含 holdout）
cd midterm_crowding_reversal
python run_all.py
# 3. 封存期，只跑一次
python 08_holdout.py --i-have-approval
# 4. 報告（HTML / PDF / Word）與儀表板
python build_report.py
streamlit run app/streamlit_app.py
python app/live_signal.py   # 報告前一天存即時快取
```

資料來源與下載日期記在 `data/download_manifest.json`。

## 檔案

| 檔案 | 用途 |
|---|---|
| `data/download_binance.py` | 1h K 棒、1h 溢價指數、資金費實際結算紀錄 |
| `data/build_panel.py` | 每日 (date, symbol) 面板；封存列另存 `data/processed/sealed/` |
| `src/config.py` | 讀 setup、`research_only()` holdout 守門員、lock |
| `src/labels.py` / `src/features.py` | 含資金費的標籤；12 個特徵（每個帶 available_at） |
| `src/pit.py` | 從 Ch.02 `14_point_in_time_validation` 複製的 `PITValidator` |
| `src/cv.py` | 16 個季度 walk-forward fold，purge 1 天 |
| `src/models.py` | 規則 → Ridge → LightGBM，巢狀調參，conformal |
| `src/backtest.py` | 多 3 空 3 回測、損益兩平、波動目標與停損階梯 |
| `src/metrics.py` | IC、Newey-West、Sharpe CI、DSR、最短紀錄長度 |
| `src/ledger.py` | 寫 `run_log.csv` |
| `02_data.py` … `07_results.py` | 各階段（資料/PIT、triage、模型、回測、風險、總表） |
| `08_holdout.py` | 封存期一次性評估 |
| `build_report.py` | 從 `outputs/` 產生報告 |
| `app/streamlit_app.py` | 7 頁儀表板（只讀 `outputs/`） |

課本建議用 notebook；這裡用 `.py` 腳本，方便從根目錄一次重跑，也和 `midterm_etf_momentum` 一致。
`CROWD_SANDBOX=<資料夾>` 可把所有輸入輸出導到別處，用合成資料測程式而不碰真正的帳本。

## 交易系統前端（Crowding Terminal）

```bash
cd midterm_crowding_reversal
streamlit run app/terminal.py      # Windows 也可以直接雙擊 run_terminal.bat
```

9 頁：市場總覽（篩選表、擁擠度熱力圖）、K 線與比較（1H/4H/1D/1W、MA、布林、資金費/擁擠度副圖、模型進出場標記）、
每日選股排行、回測實驗室（模型、每邊檔數、配置、成本、期間、波動目標、停損階梯）、即時訊號、模型診斷、風險監控、
2025 封存驗證、策略規格。只讀已存的資料與 `outputs/`，不訓練模型；回測預設值與報告數字一致。
程式在 `app/terminal.py`（頁面）與 `app/terminal_core.py`（資料、回測、樣式）。舊的 `app/streamlit_app.py` 保留不動。
