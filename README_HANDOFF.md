# Group 7 擁擠反轉策略 · 交接說明

這包是 ML4T 期中「加密永續合約擁擠反轉」的完整研究:程式、設定、研究帳本、所有結果、原始資料,以及期末要做的事。
接手的人請**先讀完這份**再跑任何程式。

---

## 1. 資料夾結構

```
Group7_crowding_reversal_handoff/
├─ README_HANDOFF.md              ← 這份
├─ docs/                          ← 老師的 guideline、期末指南、老師回饋、期末計畫書
├─ data/crypto/market/            ← 原始資料(2020-01 ~ 2025-12,Binance 公開資料)
│    perps_1h.parquet             每小時 K 線
│    premium_index_1h.parquet     每小時溢價指數
│    funding_rate.parquet         實際資金費結算
└─ midterm_crowding_reversal/     ← 主程式
     setup.yaml                   v1 交易設定(2026-10-26 凍結)
     run_log.csv                  研究帳本(每次試驗一列)
     requirements.txt             套件版本
     run_all.py                   依序跑 build_panel → 02 → 07(不含 holdout)
     data/download_binance.py     重新下載原始資料
     data/build_panel.py          原始資料 → 每日面板
     02_data.py                   PIT 檢查、資料品質
     03_labels_features.py        標籤、12 個特徵、triage
     04_models.py                 規則 → Ridge → LightGBM(walk-forward 16 季)
     05_backtest.py               回測、成本掃描、損益兩平
     06_risk.py                   風險、停損、壓力測試、市場狀態切片
     07_results.py                總表
     08_holdout.py                2025 holdout ── 已跑過一次,禁止再跑
     src/                         共用函式(config、features、labels、models、cv、backtest、metrics、pit、ledger)
     outputs/                     v1 所有結果(json / csv / parquet / 圖)
     v2/                          v2(每週 + 緩衝帶)程式與結果、2026/01–10 資料
     app/                         Crowding Terminal 網頁系統(Streamlit)
     report/                      期中報告、簡報、講義、期末計畫書
```

`midterm_crowding_reversal` 和 `data` **必須放在同一層**:程式用 `midterm_crowding_reversal` 的上一層去找 `data/crypto/market/`。

---

## 2. 安裝環境

我們用 Anaconda,Python 3.11.7。**版本要照 `requirements.txt` 固定**,否則會壞:

- numpy 要 1.26.3、pandas 2.1.4、scipy 1.11.4。直接 `pip install shap` 會把 numpy 升到 2.x,整個壞掉。
- lightgbm 要 4.5.0(4.7 在 Windows + numpy 1.26 會當掉)。
- shap 0.46.0、polars 1.9.0 建議用 `--no-deps` 安裝。

```
pip install -r midterm_crowding_reversal/requirements.txt
```

如果要做 LSTM:原本的電腦已經有 torch 2.1.2(CPU 版)。新裝 torch 時要注意不要把 numpy 升級。

---

## 3. ⚠️ 絕對不能做的事(違反的話期末總分上限 60)

| 不能做 | 原因 |
|---|---|
| 執行 `08_holdout.py` | 2025 holdout 在 2026-10-27 已經打開過一次(`outputs/HOLDOUT_OPENED.lock`)。程式會擋,但不要刪鎖定檔去繞過 |
| 執行 `v2/oos_2026.py run` | 2026/01–10 在 2026-11-03 已經跑過一次(`v2/V2_OOS_2026.lock`) |
| 期末規格凍結前,下載或查看 **2026-11-01 之後**的資料 | 那是期末唯一乾淨的 holdout 候選(見 docs 裡的期末計畫書第 2 節) |
| 用 2025 或 2026/01–10 的結果來挑選期末設定 | 這兩段已經看過,只能當參考,不能當選擇依據 |

---

## 4. 直接在這個資料夾跑 `run_all.py` 會改到帳本

`02`–`07` 每跑一次都會在 `run_log.csv` 新增幾列「試驗」。Deflated Sharpe 用的試驗次數是從帳本加總的,所以**重跑會讓期中的數字跟著改變**。

- **只是想確認能不能重現**:先把整個資料夾複製一份,在複本裡跑,跑完比對 `outputs/results.json`。
- **正式的新實驗**:新開 `v3/` 資料夾寫程式,沿用 `src/` 的函式和 `data/processed/panel.parquet`。每一次實驗都要用 `src/ledger.py` 的 `log_run()` 記進帳本(修 bug 不算試驗)。

期中最後的數字(跟簡報一致):驗證期 IC +0.059、扣成本淨 Sharpe −0.27、損益兩平 3.5 bp、年換手 387×、2025 年淨 Sharpe −1.96、29 次試驗(v1)。v2 再加 14 次,累計 43 次。

---

## 5. 期末要做什麼

完整內容在 `docs/Group7_期末策略重設計與實驗計畫.docx`。摘要如下:

1. **先確認 holdout**:用 2026-11-01 到一個事先寫死的結束日。信件草稿在計畫書第 2 節。
2. **實驗(只用 2021–2024)**:
   - A 訊號:標籤 1 天 / 7 天 × 規則、Ridge、LightGBM、**LSTM**,比 IC + Newey–West 信賴區間
   - B1 方向:多空 / 只做多 / 只做空 / 做空擁擠幣 + 做多 BTC/ETH 對沖
   - B2 幣種:19 檔 / 日均量 ≥ 1 億 / 成交量前 10 檔
   - B3 持有:每天 / 每週 / 每週 + 緩衝帶
   - B4 權重:等權 / 反波動
3. **每一步的選擇規則先寫進 `protocol_v3.md` 並 commit**,再開始跑。
4. 選完後凍結 `setup_v3.yaml`,之後才下載 holdout 資料。從頭到尾完整跑一次,holdout 只跑一次。
5. 報告依期末指南:正文 12–15 頁、五個必備項目、必備圖。

---

## 6. 重新下載原始資料(如果 data 資料夾遺失)

```
cd midterm_crowding_reversal
python data/download_binance.py
```

資料來源是 https://data.binance.vision(公開,不需要 API key)。下載紀錄在 `midterm_crowding_reversal/data/download_manifest.json`:2026-10-26 下載,19 檔,K 線 866,484 列。

---

## 7. 已知問題

- **倖存者偏差**:19 檔都是現在還在交易的幣,沒有 LUNA、FTT。結果偏樂觀,報告裡已揭露。
- **MKRUSDT** 在 2026 年已下市,沒有資料,選幣規則會自動排除。
- **v2 的平手問題**:約 15% 的週一有多檔幣的 7 天資金費完全相同,排序沒有規定平手順序,不同電腦結果可能差約 ±0.03 Sharpe。v3 的程式要在排序時加上固定的平手規則(例如再依代號排序)。
- 整個資料夾**還沒有放進 git**。期末要交 repo 連結,也要靠 git commit 證明「規格在看 holdout 之前就凍結了」。建議接手後第一件事就是建 GitHub repo 並 commit(大型 parquet 不用放,README 說明怎麼重新下載即可)。
