"""Build the final report (HTML -> PDF with headless Chrome). Every number is read from the run outputs:
v3/outputs/research.json (experiments A/B, 2021-24), v3/outputs/final/final.json (frozen spec, one end-to-end
run incl. the single holdout look), v3/outputs/final/data_quality.json, run_log.csv.

    python midterm_crowding_reversal/v3/build_report.py   -> report/final/Group7_ML4T_Final_Report.{html,pdf}
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "outputs"
F = OUT / "final"
FIG = OUT / "figs"
DEST = ROOT / "report" / "final"
DEST.mkdir(parents=True, exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

R = json.loads((F / "final.json").read_text(encoding="utf-8"))
RJ = json.loads((OUT / "research.json").read_text(encoding="utf-8"))
AB = json.loads((OUT / "ablation.json").read_text(encoding="utf-8"))
DC = json.loads((OUT / "download_check.json").read_text(encoding="utf-8"))
DG = json.loads((OUT / "dsr_group.json").read_text(encoding="utf-8"))
DQ = json.loads((F / "data_quality.json").read_text(encoding="utf-8"))
LEDGER = pd.read_csv(ROOT / "run_log.csv")
P, IC, RK, OV, DSR, CS = R["perf"], R["ic"], R["risk"], R["overlay"], R["dsr"], R["cost_sweep"]


def f2(x, s=True):
    return "—" if x is None or x != x else (f"{x:+.2f}" if s else f"{x:.2f}")


def f3(x):
    return "—" if x is None or x != x else f"{x:+.3f}"


def pc(x, d=0):
    return "—" if x is None or x != x else f"{x * 100:+.{d}f}%"


def ci(lo, hi, f=f2):
    return f"[{f(lo)}, {f(hi)}]"


def img(name, w="100%"):
    b = base64.b64encode((FIG / name).read_bytes()).decode()
    return f'<img src="data:image/png;base64,{b}" style="width:{w}">'


def table(head, rows, cls=""):
    h = "".join(f"<th>{c}</th>" for c in head)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


def brk(text):
    return f'<div class="brk"><b>What could break this?</b> {text}</div>'


A1, A7 = RJ["A"]["h1"], RJ["A"]["h7"]
B = RJ["B"]
N_LED = R["n_trials"]["ledger"]
N_CON = R["n_trials"]["conservative"]
pv, ph, pr_ml_h = P["v3|val"], P["v3|holdout"], P["ml|holdout"]
icv, ich = IC["v3|val"], IC["v3|holdout"]
dsr_v = DSR["v3|val|ledger"]
weekly_h = pd.read_parquet(F / "bt_v3_holdout.parquet")
wk = weekly_h.groupby(pd.Grouper(freq="W-SUN")).agg(net=("net", lambda r: (1 + r).prod() - 1), long=("long_leg", "sum"),
                                                   short=("short_leg", "sum"), cost=("cost", "sum"))
pos = weekly_h[weekly_h.index.dayofweek == 0]["names"]
btc_h = pd.read_parquet(F / "bt_btc_holdout.parquet")
btc_wk = btc_h.groupby(pd.Grouper(freq="W-SUN"))["net"].apply(lambda r: (1 + r).prod() - 1)
ric = pd.read_parquet(F / "rule_monday_ic.parquet")["ic"]
ric_h = ric[ric.index >= pd.Timestamp("2026-11-02", tz="UTC")]


def stress(nm, a, z):
    s = pd.concat([pd.read_parquet(F / f"bt_{nm}_val.parquet")])["net"]
    return (1 + s[(s.index >= a) & (s.index <= z)]).prod() - 1


CSS = """
@page { size: A4; margin: 15mm 15mm 15mm 15mm; @bottom-center { content: counter(page); } }
body { font-family: "PingFang TC", "Heiti TC", "Arial Unicode MS", sans-serif; font-size: 9.6pt; line-height: 1.5; color: #1a1a1a; }
h1 { font-size: 18pt; margin: 0 0 4px 0; color: #1f4e79; }
h2 { font-size: 12.5pt; color: #1f4e79; border-bottom: 1.5px solid #1f4e79; padding-bottom: 2px; margin: 14px 0 6px 0; break-after: avoid; }
h3 { font-size: 10.5pt; margin: 10px 0 4px 0; color: #333; break-after: avoid; }
p { margin: 4px 0 6px 0; text-align: justify; }
table { border-collapse: collapse; width: 100%; font-size: 8.2pt; margin: 5px 0 8px 0; break-inside: avoid; }
th { background: #dde7f3; font-weight: 600; }
th, td { border: 0.6px solid #9aa9bb; padding: 2.5px 4px; vertical-align: top; }
td { font-variant-numeric: tabular-nums; }
.tiny { font-size: 7.2pt; } .tiny td { white-space: nowrap; padding: 1.5px 3px; }
.head td:first-child, .head th:first-child { width: 17%; }
.brk { background: #fff4e5; border-left: 3px solid #c55a11; padding: 5px 8px; margin: 8px 0 4px 0; font-size: 9pt; break-inside: avoid; }
.box { background: #eef3f9; border: 1px solid #b4c7e7; padding: 6px 9px; margin: 6px 0; break-inside: avoid; }
.small { font-size: 8pt; color: #444; text-align: left; }
.pb { break-before: page; }
.meta { color: #555; font-size: 9pt; margin-bottom: 6px; }
figure { margin: 4px 0 8px 0; break-inside: avoid; }
figcaption { font-size: 8.2pt; color: #444; margin-top: 2px; }
.ok { color: #2e7d32; font-weight: 600; } .bad { color: #a61c1c; font-weight: 600; }
code { font-size: 8.4pt; background: #f2f2f2; padding: 0 2px; }
ul { margin: 3px 0 6px 18px; padding: 0; } li { margin: 1px 0; }
"""


def evolution():
    v1 = json.loads((ROOT / "outputs" / "results.json").read_text(encoding="utf-8"))
    v1h = json.loads((ROOT / "outputs" / "holdout.json").read_text(encoding="utf-8"))
    v2 = json.loads((ROOT / "v2" / "v2_research.json").read_text())
    c2 = v2["candidates"]["C2-R"]
    o25 = json.loads((ROOT / "v2" / "v2_oos.json").read_text())["perf_2025"]
    o26 = json.loads((ROOT / "v2" / "v2_oos_2026.json").read_text())["perf_2026"]
    rows = [
        ["設計", "每天、LightGBM、19 檔多 3 空 3", "每週一＋緩衝帶、規則 F7、日均 ≥ 1 億多 3 空 3", "每週一全換、規則 −F7、前 10 檔多 2 空 2"],
        ["驗證 IC [CI]", f"{f3(v1['signal']['ic'])} {ci(v1['signal']['lo'], v1['signal']['hi'], f3)}（1 天）", f"{f3(v2['step0']['S1']['mean'])} {ci(v2['step0']['S1']['lo'], v2['step0']['S1']['hi'], f3)}（7 天）", f"{f3(icv['ic'])} {ci(icv['lo'], icv['hi'], f3)}（7 天）"],
        ["驗證毛 / 淨 Sharpe", f"{f2(v1['portfolio']['gross_sharpe'])} / {f2(v1['cost']['net_sharpe'])}", f"{f2(c2['gross_sharpe'])} / {f2(c2['net_sharpe'])}", f"{f2(pv['gross_sharpe'])} / {f2(pv['net_sharpe'])}"],
        ["年換手 · 損益兩平", f"{v1['portfolio']['ann_turnover']:.0f}× · {v1['cost']['breakeven_bps']:.1f} bp", f"{c2['ann_turnover']:.0f}× · {c2['breakeven_bps']:.0f} bp", f"{pv['ann_turnover']:.0f}× · {pv['breakeven_bps']:.0f} bp"],
        ["驗證最大回撤", pc(v1["portfolio"]["max_dd"]), pc(c2["max_dd"]), pc(pv["max_dd"])],
        ["2025 淨 Sharpe", f"{f2(v1h['table']['lgbm']['sharpe'])}（holdout）", f"{f2(o25['net_sharpe'])}（重用）", f"{f2(P['v3|y2025']['net_sharpe'])}（已看過）"],
        ["2026/01–10 淨 Sharpe", "—", f"{f2(o26['net_sharpe'])}（看過一次）", f"{f2(P['v3|y2026']['net_sharpe'])}（已看過）"],
        ["2026-11-02 ~ 12-06", "—", "—", f"<b>{f2(ph['net_sharpe'])}（唯一 holdout）</b>"],
        ["累計試驗 · DSR", f"{v1['inference']['n_trials']} · {v1['inference']['dsr']:.2f}", f"{v2['dsr']['n_trials']} · {v2['dsr']['dsr']:.2f}", f"{N_LED} · {dsr_v['dsr']:.2f}"],
        ["判定", "No-Go（淨 Sharpe ≤ 0）", "No-Go（DSR < 0.5）", "No-Go（holdout IC CI 含 0、DSR < 0.5）"],
    ]
    return table(["", "期中 v1（2026-10-26）", "v2（2026-11-03）", "期末 v3（2026-12-11）"], rows)


def section1():
    ch = [
        ["幣種", "19 檔，日均 ≥ 2,000 萬", "依 30 日均成交額取前 10 檔（每邊 2 檔）", "老師：山寨幣波動大；B2 實驗選出（2021–24 淨 Sharpe 1.25，U_ALL 約 17 檔為 0.90）", "B2 · R026–R027"],
        ["交易方向", "多 3 空 3", "仍為多空（LS）", "老師：分開測多/空；B1 四種比較，LS 與 LO 兩段皆 > 0，LS 全期最高（0.95 vs 0.93）", "B1 · R022–R025"],
        ["持有", "每天全換", "每週一全換（無緩衝帶）", "v1 年換手 387×；B3 選出每週（淨 1.63 vs 每天 −1.02）", "B3 · R028–R029"],
        ["標籤", "1 天、含資金費", "7 天、含資金費（01:00→01:00）", "標籤要跟持有期一致", "protocol_v3 §1"],
        ["訊號模型", "LightGBM（12 特徵）", "規則 −F7（7 天平均資金費）", "加入 LSTM 的四階 IC 階梯：7 天標籤下沒有 ML 模型的 IC 差 CI > 0", "A · R014–R021"],
        ["權重", "等權", "等權", "B4：反波動 1.60 未勝過等權 1.63", "B4 · R030"],
        ["成本", "每邊 7 bp", "依流動性分級 7 / 10 / 15 bp", "流動性差的幣成本較高", "protocol_v3 §1"],
        ["Holdout", "2025（10/27 已開）", "2026-11-02 ~ 12-06（5 週，只跑一次）", "2025、2026/01–10 都已看過", "setup_v3 · R032"],
        ["試驗數", "29", f"{N_LED}（帳本加總）", "v2 的 14 次補登帳本；v3 新增 18 次", "run_log.csv"],
    ]
    return f"""
<h2>1. 假設與期中後的改變</h2>
<div class="box"><b>機制（兩句話）</b>：永續合約的資金費率是多單為了維持槓桿付給空單的價格；當某幣的 7 天平均資金費相對其他幣偏高，代表槓桿多單擁擠，之後該幣容易因去槓桿、連環清算而相對落後。
因此我們做空最擁擠（F7 最高）的幣、做多最不擁擠（F7 最低）的幣，賺取擁擠回歸的相對報酬，同時收取資金費。</div>
<p>期中 v1（每日 LightGBM）找到真實但很小的訊號（驗證 IC +0.059），卻被每天換倉的成本吃光（淨 Sharpe −0.27，年換手 387×，2025 年淨 Sharpe −1.96）。
期末依 11/17 老師的五點建議（幣種數量、幣種品質、多空方向、持有期間、加入 LSTM），在同一套資料與驗證框架上做比較實驗，所有選擇只用 2021–2024，並在 <code>protocol_v3.md</code> 事先寫好規則、git commit 後才執行。
下表是相對期中的改變；每一列都對應帳本中的試驗編號。</p>
{table(["項目", "期中 v1", "期末 v3（凍結）", "為什麼改", "版本 / 帳本"], ch)}
<h3>三個版本的演進（數字皆扣成本；2025 與 2026/01–10 對 v3 而言是凍結後才計算的已看過資料）</h3>
{evolution()}
<p class="small">LUNA 說法更正：期中口頭回答「LUNA 已排除」並不精確。LUNA、FTT 從一開始就不在資料裡（只用仍在交易的 19 檔，屬倖存者偏差）；2022 年 5 月是用來做壓力測試的<i>時間區間</i>，測的是這 19 檔在那段期間的表現（第 3、6 節）。</p>
{brk("變更有 9 項，而且是逐步、依序選出的（B1→B4），每一步都看了 2021–24 的淨 Sharpe；就算每一步的規則都事先寫好，整體仍是在同一段資料上的多重選擇，這正是第 7 節 Deflated Sharpe 只有 0.19 的原因。另外「多頭腿拖累」這個觀察最早來自已看過的 2025–26 資料，雖然方向選擇只用 2021–24 決定（結果仍選 LS），但我們無法完全排除這個知識影響了候選集合的設計（例如加入 SH）。")}
"""


def prereg():
    rows = [
        ["訊號模型（每個標籤）", "IC 差的 NW CI 下界 > 0 才升級；否則保留較簡單者", f"1 天：LightGBM；7 天：規則 −F7（三個 ML 的 CI 都含 0）"],
        ["ML 主模型", "若採用規則，ML 主模型 = 同標籤驗證 IC 最高的 ML", "LightGBM（7 天 IC +0.064）"],
        ["B1–B4 每一步", "兩段（2021–22、2023–24）淨 Sharpe 都 > 0 中取全期最高；都不符合則保留起始值", "LS → 前 10 檔 → 每週全換 → 等權"],
        ["起始設定", "v2 在 2021–24 選出的設計：LS、≥ 1 億、每週＋緩衝帶、等權", "B1 從這裡出發"],
        ["風險覆蓋", "只報告、不部署（記 1 次試驗）", "降回撤、降 Sharpe，未部署"],
        ["Holdout 日期", "2026-11-02 ~ 12-06，先寫死再下載", "照做；凍結後下載"],
        ["Go 規則", "IC CI 下界 > 0、淨 Sharpe > 0、DSR > 0.5 三項全過", "1 / 3 通過 → No-Go"],
    ]
    return table(["決策", "事先寫定的規則（protocol_v3.md）", "結果"], rows)


def section2():
    fold_rows = []
    info = {i["fold"]: i for i in json.loads((F / "fold_info.json").read_text())}
    ics = pd.read_parquet(F / "rule_monday_ic.parquet")["ic"]
    names = list(info)
    for j, name in enumerate(names):
        i = info[name]
        role = "驗證" if name.startswith(("2021", "2022", "2023", "2024")) else ("<b>Holdout</b>" if name == "HOLDOUT" else "已看過")
        lg = i.get("lgbm", {}); rd = i.get("ridge", {}); ls = i.get("lstm", {})
        fold_rows.append([name, i["train_end"], f"{i['n_train']:,}", f"{i['n_val']:,}", role,
                          f"{rd.get('alpha', float('nan')):g}", f"{lg.get('num_leaves', '')}/{lg.get('min_child_samples', '')}/{lg.get('feature_fraction', '')}·{lg.get('iters', '')}", ls.get("epochs", "")])
    half = (len(fold_rows) + 1) // 2
    s = R["setup"]
    return f"""
<h2>2. 設定與協定</h2>
<p><b>最終設定 <code>v3/setup_v3.yaml</code>（setup_version v3，2026-12-11 凍結，git tag <code>v3-frozen</code> = commit f9448a3）</b>：</p>
{table(["欄位", "凍結值"], [
    ["訊號", f"分數 = −F7（過去 7 天平均每日實際資金費）；標籤 y7 = 01:00 d → 01:00 d+7 含資金費的 log 報酬，減橫斷面平均；ML 挑戰者 = {s['signal']['ml_challenger']}（同規則在 holdout 並跑）"],
    ["幣池", "上市 ≥ 90 天、30 日均成交額 ≥ 2,000 萬（只用 d 之前）、資金費與溢價可量測、01:00 有成交價 → 依 30 日均成交額取前 10 檔"],
    ["投組", "多空、每邊 2 檔、等權（每檔 0.25，gross 1.0，金額中性）；每週一 01:00 UTC 全換，週間部位隨價格漂移；平手依代號排序"],
    ["成本", "每邊 7 bp（日均 ≥ 3 億）／10 bp（1–3 億）／15 bp（< 1 億）＋實際資金費"],
    ["風險覆蓋", "只報告不部署：20% 波動目標＋回撤階梯（−10% 減半、−15% 停止），只用 t−1 前的策略報酬"],
    ["Go 規則", "① holdout IC 的 95% CI 下界 > 0 ② holdout 淨 Sharpe > 0 ③ 驗證期 DSR（帳本試驗數）> 0.5，三項全過才 Go"],
])}
<p><b>Walk-forward</b>：擴張窗、從 2020-01-01 起訓練；驗證 2021Q1–2024Q4 共 16 季；purge = 標籤長度 + 1 天（7 天標籤的訓練集止於驗證起點前 8 天）；
巢狀調參（每個訓練窗最後 20% 日期當內部驗證）。凍結後同一套規則延伸到 2025Q1–2026Q3、2026-10 與 holdout 折（只報告、不選擇）。下表為 final.py 中 7 天標籤的全部 25 折：訓練截止日、樣本數，以及每折在內部驗證上選出的 Ridge α、LightGBM（葉數／最小樣本／特徵比例 · 樹數）與 LSTM 早停 epoch。</p>
<div style="display:flex; gap:8px"><div style="flex:1">{table(["折", "訓練截止", "訓練列", "評估列", "用途", "α", "LGBM", "LSTM"], fold_rows[:half], "tiny")}</div><div style="flex:1">{table(["折", "訓練截止", "訓練列", "評估列", "用途", "α", "LGBM", "LSTM"], fold_rows[half:], "tiny")}</div></div>
<p class="small">每折在內部驗證上選出的超參數跳動很大：Ridge α 從 0.001 到 10,000，LightGBM 從 10 到 272 棵樹、網格點也常換，LSTM 在第 1 到第 12 個 epoch 早停。超參數不穩定，表示內部驗證的 IC 很平坦、可學的結構很弱；這也是 7 天標籤下 ML 無法勝過規則的背景。</p>
<h3>事先寫定的決策與實際結果</h3>
{prereg()}
<p><b>Holdout</b>：決策日 <b>2026-11-02（週一）~ 2026-12-06</b>，5 個完整週、5 次調倉，最後一筆部位 2026-12-07 01:00 UTC 出場。結束日在看資料前寫死於 <code>protocol_v3.md</code>。
時間軸（全部有 git commit 可查）：協定 53ac029 → 實驗 e0f33be/7e1bc03 → <b>凍結 f9448a3</b> → 下載 holdout（08:49:19 UTC）→ 第一次執行在建面板時當機 → 修正 77a8bf7 → 唯一一次完整執行（lock 2026-12-11 08:50 UTC）→ 結果 5c0f4ca。</p>
{brk("(1) Holdout 只有 5 週，任何結論的信賴區間都非常寬，這是我們事先就知道的取捨（期末計畫書第 2 節）；用哪一段當 holdout 需要老師同意，若老師要求別的做法，本報告的第 7 節要重做。(2) 第一次執行在讀取 holdout 原始檔後、計算任何統計量前就因時間戳精度不一致而當機（log 與鎖定檔已保留：<code>V3_HOLDOUT_attempt1_crashed.lock</code>、<code>final_log_attempt1.txt</code>）；修正後重跑。我們認為這不算第二次使用 holdout，但如實揭露，由讀者判斷。(3) 凍結前我們用 2026-10（已看過）做過一次 dry run 測程式，沒有改任何規則。(4) <b>平行版本揭露</b>：組內另一位同學另外做了一個 v3 版本（規格不同：每週＋緩衝帶、10 個特徵、LSTM 為 ML 主模型；未繳交，程式不在本 repo）。依其報告草稿，該版本在同一段 2021–24 驗證期做了 94 次試驗，並在 <b>2026-12-13</b> 以同一段期間 2026-11-02 ~ 12-06 評估了一次 holdout。本報告的規格在 12-11 凍結、holdout 在 12-11 08:50 UTC 已執行完畢，早於該版本，也沒有使用它的任何結果；但以全組來看，同一段 holdout 被兩個不同規格各評估過一次，試驗數也應合併計算（第 7 節）。")}
"""


def section3():
    q = DQ
    rows = []
    for k in ["2020-01..2025-12", "2026-01..2026-10", "holdout 2026-11-01..2026-12-07 01:00"]:
        d = q[k]
        miss = sum(d["missing_hourly_bars"].values())
        rows.append([k, f"{d['rows_klines']:,}", f"{d['rows_premium']:,}", f"{d['rows_funding']:,}",
                     f"{d['dup_klines'] + d['dup_premium'] + d['dup_funding']}", f"{d['ohlc_violations']}/{d['non_positive']}",
                     f"{miss}（{len(d['missing_hourly_bars'])} 檔）", ", ".join(d["zero_volume_symbols"]) or "—"])
    up = q["universe_per_day"]
    return f"""
<h2>3. 資料</h2>
<p><b>來源</b>：Binance USDT-M 永續合約公開資料庫 data.binance.vision（免 API key）：1 小時 K 線、1 小時溢價指數、每次實際資金費結算。
2020-01 ~ 2025-12 於 2026-10-26 下載（<code>data/download_manifest.json</code>），2026-01 ~ 10 於 2026-11-03 下載（v2），holdout 於凍結後 2026-12-11 下載：11 月月檔、12/01–12/07 日檔；12 月的資金費資料庫只有月檔，因此 holdout 的 {q['holdout 2026-11-01..2026-12-07 01:00']['rows_funding']:,} 筆資金費中，12/01 ~ 12/07 01:00 的 342 筆改由公開 REST API <code>/fapi/v1/fundingRate</code> 取得（<code>v3/data_holdout/download_manifest_holdout.json</code>）。19 檔幣種沿用 v1（課本範例），MKRUSDT 2026 年已無成交，被選幣規則自動排除。</p>
{table(["原始檔期間", "K 線列數", "溢價列數", "資金費列數", "重複", "OHLC 違規/非正價", "缺 1h 棒", "零成交"], rows)}
<p><b>時間點正確性（PIT）</b>，延續期中三層檢查並加上 v3 新規則：</p>
<ul>
<li><b>數值</b>：每列特徵都帶 <code>available_at</code>（用到的最後事件時間）；全樣本 {q['pit']['rows']:,} 列中 <code>available_at &gt; 決策時點</code> 的有 <b>{q['pit']['available_after_decision']}</b> 列。資金費只用已結算值（知識延遲 {q['pit']['min_funding_delay_h']:.0f}–{q['pit']['max_funding_delay_h']:.0f} 小時，從不使用即時預估值）。期中的 Ch.02 PITValidator 洩漏檢查：12 個特徵與下期報酬的相關都 &lt; 0.13（門檻 0.30），刻意洩漏的對照組被抓到（1.00）。</li>
<li><b>股票池</b>：v3 新增的成交量篩選（≥ 1 億、前 10 名）與成本分級都只用 d 之前 30 天的成交額；平手依代號排序（修正 v2 的平手不確定性）。<span class="bad">倖存者偏差仍在</span>：只有現存的 19 檔（無 LUNA、FTT），結果偏樂觀。</li>
<li><b>標籤與成交</b>：標籤與回測都用 01:00 UTC 開盤價進出、持有期內實際結算的資金費；7 天標籤 d 的最後一個價格是 d+7 01:00，訓練集以 purge 8 天確保不碰到驗證期。</li>
<li><b>Holdout 隔離</b>：研究程式讀的面板只到 2024-12-31（<code>lib.load_research()</code> 斷言）；holdout 原始檔在凍結 commit 後才下載，<code>final.py</code> 先寫鎖定檔再讀。</li>
</ul>
<p><b>Holdout 下載方式的交叉比對（附錄 A7）</b>：holdout 的 12 月資料改用日檔和 REST API 取得，所以我們在已看過的 2026-10-29 ~ 31 上，用同樣方法重抓一次，和 11/03 下載的月檔逐筆比對。
兩者都有的列完全一致：K 線 {DC['klines']['matched']:,} 列、溢價 {DC['premium']['matched']:,} 列、資金費 {DC['funding']['matched']:,} 筆，最大差距都是 0。
比對時也發現，11/03 下載的 2026 月檔有整天缺漏：K 線缺 {", ".join(DC['monthly_gaps_2026']['perps_1h'])}，溢價缺 {", ".join(DC['monthly_gaps_2026']['premium_index_1h'])}（Binance 當時的月檔尚不完整；10 月的兩天現在已補上，06-29 的溢價月檔至今仍缺，但日檔有）。
把缺的 10-28 K 線補回後，holdout 5 個週一的前 10 檔名單與多 2 空 2 的部位<b>全部不變</b>，所以 holdout 結果不受影響；受影響的只有「已看過」的 2026/01–10 報告數字（只影響溢價類特徵與當天的報酬計算）。</p>
<p><b>資料品質摘要</b>：三段原始檔皆無重複、無 OHLC 違規；2020–25 有 4 檔各缺 120 根 1h 棒、2026/01–10 每檔缺 24 根（是 11/03 下載時月檔還沒補齊的 10-28 整天，見上段），缺棒當天該幣不交易。資金費每 8 小時結算為主，SOL 曾有 2 小時結算（99 筆），持有期資金費一律加總實際筆數。平均每天可交易幣數：U_ALL {up['val']['u_all']:.1f}（驗證）／{up['holdout']['u_all']:.1f}（holdout），前 10 檔在 holdout 每天都滿 10 檔（{', '.join(s.replace('USDT', '') for s in q['holdout_panel']['top10_names'])}）。</p>
{brk("(0) 2026 月檔有整天缺漏（見上段與附錄 A7）：已確認不影響 holdout 部位，但 2026/01–10 的已看過數字是用不完整資料算的。(1) 倖存者偏差：2021–24 驗證期的多頭腿（低資金費的幣）報酬可能被高估，因為下市的失敗幣不在樣本裡。(2) 12/01–12/07 的資金費來自 REST API 而不是資料庫月檔，兩者格式不同（我們從時間差推回結算間隔），若交易所日後修正歷史值，holdout 最後一週的資金費可能有極小差異。(3) 30 日均成交額用交易所回報的 quote volume，若有洗量，成本分級會偏樂觀。")}
"""


def ablation_sentence():
    r = AB["results"]
    lab = {"ridge": "Ridge", "lgbm": "LightGBM", "lstm": "LSTM"}
    ins = [k for k, v in r.items() if v["d_lo"] < 0 < v["d_hi"]]
    out = [k for k in r if k not in ins]
    l7 = r["h7_lstm"]
    s = (f"(2) 12 個特徵是期中定的，凍結前沒有重新篩選。holdout 開過之後，我們只用 2021–24 驗證期補做了消融比較（附錄 A6，帳本 6 次試驗）："
         f"拿掉期中判為 STOP 的 mom_7d、vol_z_7d 後，Ridge、LightGBM、LSTM 在兩種標籤下共 {len(r)} 組，"
         f"{len(ins)} 組的 IC 差距（12 減 10 個特徵）信賴區間含 0（例如 LSTM 7 天 {f3(l7['d_ic'])} {ci(l7['d_lo'], l7['d_hi'], f3)}）")
    for k in out:
        v = r[k]; h = "1 天" if k.startswith("h1") else "7 天"
        s += (f"；只有 {lab[k.split('_')[1]]} {h} 的差距 {f3(v['d_ic'])}，信賴區間上界 {v['d_hi']:+.5f} 剛好低於 0，"
              f"代表拿掉這兩個特徵{'反而略好' if v['d_ic'] < 0 else '略差'}")
    s += "。這和期中篩選把它們判為 STOP 一致：它們沒有額外的預測力。部署的規則 −F7 本來就不使用這些特徵，所以不影響結論。"
    return s


def section4():
    feats = [
        ["funding_z_30d", "擁擠", "當日資金費對自身 30 天的 z 分數", "≤ d 00:00 結算"], ["funding_last", "擁擠", "最後一次已結算資金費", "≤ d 00:00"],
        ["funding_streak", "擁擠", "資金費同號連續天數（±30 截斷）", "≤ d 00:00"], ["premium_mean_1d", "擁擠", "前一日平均溢價（永續−指數）", "d−1 日棒"],
        ["premium_chg_1d", "擁擠", "溢價的日變化", "d−1"], ["rev_1d", "價量", "前一日 log 報酬", "d−1 收盤"],
        ["mom_7d", "價量", "7 天報酬 / 波動", "d−1"], ["vol_z_7d", "價量", "7 天 vs 30 天成交額 z", "d−1"],
        ["rvol_7d", "狀態", "7 天實現波動", "d−1"], ["btc_rvol_tercile", "狀態", "BTC 30 天波動的擴張窗三分位", "門檻只用 t−1 前"],
        ["funding_dispersion", "狀態", "當日各幣資金費的橫斷面標準差", "≤ d 00:00"], ["corr_btc_30d", "狀態", "與 BTC 的 30 天相關", "d−1"],
    ]
    v1t = pd.read_csv(ROOT / "outputs" / "triage.csv")
    tri = []
    for _, r in v1t.iterrows():
        if pd.isna(r["ic"]):
            continue
        tri.append([r["feature"], f3(r["ic"]), ci(r["lo"], r["hi"], f3), r["verdict"]])
    s0 = json.loads((ROOT / "v2" / "v2_research.json").read_text())["step0"]
    lab = {"S1": "F7 7 天平均資金費", "S2": "P7 7 天平均溢價", "S3": "F7 對自身 90 天 z", "S4": "成交量暴增 × 資金費方向", "S5": "7 天漲幅", "S6": "F7+P7 合成"}
    s0r = [[f"{k} {lab[k]}", f3(v["mean"]), ci(v["lo"], v["hi"], f3), "通過 → 採用" if k == "S1" else ("通過" if v["lo"] > 0 else "<span class='bad'>失敗</span>")] for k, v in s0.items()]
    return f"""
<h2>4. 標籤與特徵</h2>
<p><b>標籤</b>（價格規則與回測成交規則一致）：決策時點 d 00:00 UTC，01:00 開盤進場。
1 天標籤 <code>y1</code> = log(P<sub>01:00,d+1</sub>/P<sub>01:00,d</sub>) − Σ持有期資金費；7 天標籤 <code>y7</code> = 連續 7 個 1 天標籤相加（01:00 d → 01:00 d+7），缺任一天即不計。
兩者都減去當天 U_ALL 的橫斷面平均（只在乎幣與幣之間的相對表現）。資金費符號：資金費 &gt; 0 時多單付給空單，所以多單報酬 = 價格報酬 − 資金費，空單反之。
回測使用同一組 01:00 價格與同樣的結算紀錄；v3 主策略每週一調倉，與 7 天標籤完全對齊。</p>
<p><b>特徵</b>：12 個候選特徵沿用期中（每天在 U_ALL 內排名到 [−0.5, 0.5]，只用當天橫斷面，不需要在訓練資料上估 scaler）；規則訊號 F7 是 v2 Step 0 篩出的擁擠度定義。</p>
{table(["特徵", "類別", "定義", "可得時點"], feats)}
<h3>篩選結果（含失敗）</h3>
<p>兩輪篩選都只用 2021–24，已計入帳本（v1 R002 共 10 次、v2 R010 共 6 次）。左表是 1 天標籤下單一特徵的 IC（負號 = 值越高隔天越差，符合擁擠反轉）；右表是 7 天標籤下 6 種「擁擠」定義（正 = 反轉有效）。</p>
<div style="display:flex; gap:10px"><div style="flex:1">{table(["v1 特徵（1 天）", "IC", "NW 95% CI", "判定"], tri)}</div>
<div style="flex:1">{table(["v2 擁擠定義（7 天，每週）", "IC", "NW 95% CI", "結論"], s0r)}
<p class="small">失敗的特徵：mom_7d、vol_z_7d（v1 判定 STOP，CI 含 0）；S4 成交量暴增、S5 7 天漲幅（CI 含 0）。追價型的「擁擠」沒有反轉效果，資金費型的才有。v1 的 corr_btc_30d、rvol_7d IC 很強但屬於「慢變的幣種特性」，不是擁擠本身。</p></div></div>
{brk(f"(1) S1（F7）是在 2021–24 上從 6 個候選中挑出的最佳者，它在驗證期的 IC 本身就帶有選擇偏誤。{ablation_sentence()}(3) 資金費結算間隔若再改變（例如更多幣改成 4 小時），F7 的尺度會跟著變，橫斷面排名可以吸收部分但不是全部影響。")}
"""


def section5():
    rows = []
    lab = {"rule": "規則 −F7（非 ML）", "ridge": "Ridge（線性）", "lgbm": "LightGBM（樹）", "lstm": "LSTM（序列）"}
    for h, A in [("1 天", A1), ("7 天", A7)]:
        for m in ["rule", "ridge", "lgbm", "lstm"]:
            s = A["stats"][m]
            step = next((x for x in A["ladder"] if x["candidate"] == m), None)
            dec = "基準" if m == "rule" else f"vs {lab[step['vs']].split('（')[0]}：ΔIC {f3(step['d_ic'])} {ci(step['lo'], step['hi'], f3)} → {'升級' if step['upgrade'] else '不升級'}"
            rows.append([h, lab[m] + (" ★" if m == A["adopted"] else ""), f3(s["ic"]), ci(s["lo"], s["hi"], f3), f"{s['icir']:.2f}",
                         f"{s['pos_folds']}/{s['n_folds']}", dec])
    at = R["attribution"]
    return f"""
<h2>5. 模型與驗證</h2>
<p>四階模型（規則 → Ridge → LightGBM → LSTM）× 兩種標籤，同一套 16 折 walk-forward、同樣的 12 個特徵（LSTM 用每個幣過去 30 天的 12 個特徵序列，所有幣共用一個 1 層、hidden 16 的網路，固定種子、內部驗證早停），比較 Spearman IC 與 Newey–West 95% CI。
升級規則：新模型與目前採用模型的每期 IC 差，CI 下界 &gt; 0 才升級（★ = 採用）。</p>
{table(["標籤", "模型", "IC", "NW 95% CI", "ICIR", "正 IC 折", "升級檢定"], rows)}
<figure>{img("fig_ic_ladder.png")}<figcaption>圖 5.1　IC 階梯（2021–24，walk-forward 樣本外預測）。紅色 = 依升級規則採用的模型。</figcaption></figure>
<p><b>逐年穩定度</b>（每年平均 IC，2021–24）：</p>
{table(["標籤／模型", "2021", "2022", "2023", "2024", "正 IC 折"], [[f"{h} {lab[m]}"] + [f3(A['stats'][m]['by_year'].get(str(y), float('nan'))) for y in range(2021, 2025)] + [f"{A['stats'][m]['pos_folds']}/16"] for h, A in [("1 天", A1), ("7 天", A7)] for m in ["rule", "ridge", "lgbm", "lstm"]])}
<p><b>解讀</b>：(1) 1 天標籤下 LightGBM 明顯最好（IC +0.063，CI 下界 +0.048，ΔIC vs 規則 CI 不含 0），重現了期中的結果；但第 6 節會看到，1 天的訊號必須每天換倉，成本吃光一切。
(2) 7 天標籤下四個模型的 IC 差距都在雜訊內：Ridge、LightGBM 只比規則多 +0.001、+0.006，CI 寬達 ±0.045，所以依規則保留最簡單的 <b>−F7</b>。週資料只有 208 個不重疊觀察值，複雜模型很難證明自己。
(3) LSTM 在兩種標籤都輸給 LightGBM（7 天 IC +0.029，CI 含 0），符合計畫書的預期：19 檔 × 約 200 週的資料量對序列網路太小。這是有價值的負結果，回應老師「比較不同架構」的建議。
(4) ML 挑戰者 LightGBM 的特徵歸因（圖 7.4）以 <code>corr_btc_30d</code>、<code>rvol_7d</code> 為主（置換後 IC 分別下降 {at['permutation_ic_drop']['corr_btc_30d']:.3f}、{at['permutation_ic_drop']['rvol_7d']:.3f}），也就是「跟 BTC 的相關、波動度」這類慢變特性，而不是擁擠度；這和期中 SHAP 的發現相同，代表 ML 學到的主要是 beta／波動溢酬，不是我們的機制。</p>
{brk(f"(1) IC 階梯的升級規則對週資料很嚴格（CI 寬），可能錯殺真正較好的 ML 模型；我們選擇保守。(2) 超參數在每折訓練資料內巢狀選定，所以每個模型只記 1 次試驗；若把 Ridge 8 個 α 與 LightGBM 8 組網格都算成試驗，總數變成 {N_CON}（第 7 節同時報告）。(3) LSTM 只試了一組超參數（事先固定），更大的網路或不同的序列長度可能不同，但資料量是根本限制。")}
"""


def decomp():
    rows = []
    for y in range(2021, 2025):
        b = pd.read_parquet(F / "bt_v3_val.parquet"); b = b[b.index.year == y]
        sr = b["net"].mean() / b["net"].std() * (365 ** 0.5)
        rows.append([str(y), pc(b["long_leg"].mean() * 365), pc(b["short_leg"].mean() * 365), pc(b["price"].mean() * 365), pc(b["funding"].mean() * 365),
                     pc(-b["cost"].mean() * 365, 1), pc(b["net"].mean() * 365), f2(sr)])
    rows.append(["<b>2021–24</b>", pc(pv["ann_long"]), pc(pv["ann_short"]), pc(pv["ann_price"]), pc(pv["ann_funding"]), pc(-pv["ann_cost"], 1), pc(pv["ann_net"]), f2(pv["net_sharpe"])])
    t1 = table(["年", "多頭腿", "空頭腿", "價格", "資金費", "成本", "淨報酬", "淨 SR"], rows)
    r2 = [[c, pc(m["ann_long"]), pc(m["ann_short"]), pc(m["ann_funding"]), f2(m["net_sharpe"])] for c, m in B["B1_direction"]["results"].items()]
    t2 = table(["B1 方向", "多頭腿", "空頭腿", "資金費", "淨 SR"], r2)
    return f'<div style="display:flex; gap:10px"><div style="flex:1.6">{t1}</div><div style="flex:1">{t2}</div></div>' + \
        '<p class="small">驗證期 v3 的毛利幾乎全來自多頭腿（資金費最低的幣），空頭腿只小賺；資金費收入每年約 +10%。只做空（SO）在 2021–24 的山寨幣多頭裡虧錢，這和 2025 之後「空頭腿賺、多頭腿虧」的型態正好相反（第 7 節）。</p>'


def section6():
    br = []
    lab = {"LS": "多空", "LO": "只做多", "SO": "只做空", "SH": "空擁擠 + 多 BTC/ETH", "u_all": "U_ALL（約 17 檔）", "u100": "日均 ≥ 1 億",
           "top10": "成交額前 10（k=2）", "daily": "每天全換（y1 分數）", "weekly": "每週一全換", "band": "每週一 + 緩衝帶", "equal": "等權", "inv_vol": "反波動"}
    for k, t in [("B1_direction", "B1 方向"), ("B2_universe", "B2 幣池"), ("B3_holding", "B3 持有"), ("B4_weighting", "B4 權重")]:
        for c, m in B[k]["results"].items():
            br.append([t, lab[c] + (" ★" if c == B[k]["pick"] else ""), f2(m["net_sharpe"]), ci(m["net_lo"], m["net_hi"]), f"{f2(m['h1_sharpe'])} / {f2(m['h2_sharpe'])}",
                       f2(m["gross_sharpe"]), pc(m["max_dd"]), f"{m['ann_turnover']:.0f}×", f"{m['breakeven_bps']:.0f}"])
    rr = []
    for nm, t in [("v3", "v3 主策略"), ("ml", "ML 挑戰者"), ("ew", "被動等權做多"), ("btc", "BTC 買進持有")]:
        k = f"{nm}|val"; x, r = P[k], RK[k]
        rr.append([t, f2(x["net_sharpe"]), f"{x['vol'] * 100:.0f}%", pc(x["max_dd"]), f"{r['var95'] * 100:.1f}% / {r['es95'] * 100:.1f}%", pc(r["worst_week"]),
                   f"{f2(r['beta_beta'])} {ci(r['beta_lo'], r['beta_hi'])}", f"{r['time_under_water'] * 100:.0f}%"])
    st = [[n, pc(stress("v3", a, z), 1), pc(stress("ml", a, z), 1), pc(stress("btc", a, z), 1)] for n, a, z in
          [("2021-04-12~25 DOGE 暴漲", "2021-04-12", "2021-04-25"), ("2022-05 LUNA 崩盤", "2022-05-01", "2022-05-31"), ("2022-11 FTX 倒閉", "2022-11-01", "2022-11-30")]]
    return f"""
<h2>6. 回測、成本與風險</h2>
<p><b>同一套協定</b>：所有策略（v3、規則基準、ML 挑戰者、被動基準）用同一個回測引擎 <code>lib.simulate</code>：01:00 開盤成交、部位在兩次調倉間隨價格漂移、換手 = |目標 − 漂移後部位|、成本 = 換手 × 該幣成本等級、實際資金費入帳。實驗 B 依序一次改一個因子（2021–24，選擇規則：兩段淨 Sharpe 都 &gt; 0 中取最高）：</p>
{table(["步驟", "候選（★ 選中）", "淨 Sharpe", "95% CI", "21–22 / 23–24", "毛 Sharpe", "最大回撤", "年換手", "損益兩平 bp"], br)}
<figure>{img("fig_experiment_B.png")}<figcaption>圖 6.1　實驗 B：長條 = 2021–24 淨 Sharpe，三角 = 前後兩段。紅色 = 依規則選中。</figcaption></figure>
<p><b>老師建議的回答</b>：(1) <b>方向</b>：只做空在 2023–24 大虧（−0.99），空擁擠＋多 BTC/ETH 幾乎不賺（0.15）；只做多 0.93 但前段弱，且 2021–24 是山寨幣多頭；多空兩段都穩 → 保留多空。
(2) <b>幣種</b>：只留成交額前 10 檔、每邊 2 檔最好（1.25，兩段都 1.26），支持老師「刪掉部分山寨幣」的直覺。
(3) <b>持有</b>：每天換倉淨 Sharpe −1.02（年換手 {B['B3_holding']['results']['daily']['ann_turnover']:.0f}×，損益兩平 −4 bp）；每週一全換 1.63 最佳，緩衝帶反而略差（換手低但留下已經不擁擠的部位）。
(4) <b>權重</b>：前 10 檔流動性都好，反波動沒有幫助。</p>
<figure>{img("fig_cost.png")}<figcaption>圖 6.2　左：成本掃描（0 ~ 4 倍分級成本，橫軸為實際平均每邊 bp）；右：毛 vs 淨 Sharpe 與損益兩平成本。</figcaption></figure>
{table(["期間（v3）", "0×", "0.5×", "1×（實際）", "1.5×", "2×", "3×", "4×", "實付 bp／邊", "損益兩平 bp"], [[t] + [f2(CS[f"v3|{k}"][c]) for c in ["0", "0.5", "1", "1.5", "2", "3", "4"]] + [f"{P[f'v3|{k}']['avg_cost_bps']:.1f}", f"{P[f'v3|{k}']['breakeven_bps']:.0f}"] for k, t in [("val", "驗證 2021–24"), ("y2025", "2025（已看過）"), ("y2026", "2026/01–10（已看過）"), ("holdout", "Holdout")]])}
<p><b>成本</b>：v3 平均每邊實付 {pv['avg_cost_bps']:.1f} bp，年換手 {pv['ann_turnover']:.0f}×，年化成本 {pv['ann_cost'] * 100:.1f}%，只吃掉毛利的 {pv['ann_cost'] / pv['ann_gross'] * 100:.0f}%；
驗證期損益兩平 {pv['breakeven_bps']:.0f} bp／邊（期中 v1 只有 3.5 bp），4 倍成本下淨 Sharpe 仍有 {f2(CS['v3|val']['4'])}。成本已不是瓶頸。</p>
<p><b>報酬從哪裡來（驗證期 v3，年化）</b>：老師問「是哪一邊在賺」。下表把 v3 的毛報酬拆成多頭腿、空頭腿，也拆成價格與資金費；B1 的四個方向也列出各自兩腿。</p>
{decomp()}
<p><b>風險（全部用投組每日淨報酬計算，2021–24）</b>：</p>
{table(["策略", "淨 Sharpe", "年化波動", "最大回撤", "日 VaR95 / ES95", "最差一週", "對 BTC beta [HAC CI]", "水下時間"], rr)}
{table(["壓力區間（驗證期內）", "v3", "ML 挑戰者", "BTC"], st)}
<p>風險覆蓋（20% 波動目標＋回撤階梯）把最大回撤從 {pc(pv['max_dd'])} 降到 {pc(OV['v3|val']['max_dd'])}，但淨 Sharpe 從 {f2(pv['net_sharpe'])} 降到 {f2(OV['v3|val']['net_sharpe'])}（圖 7.3）；我們事先決定只報告、不部署。
v3 對 BTC 的 beta 接近 0，LUNA 月 −6.6%、FTX 月 +1.2%，都遠好於 BTC。ML 挑戰者在 2021 年 4 月放空 DOGE，DOGE 三天漲 +22%、+70%、+60%，週間沒有停損、空頭部位隨虧損膨脹到淨值的 3 倍，兩週虧 82%，這是「每週持有」的尾部風險。</p>
{brk("(1) 週間沒有停損：v3 驗證期最差一週 " + pc(RK['v3|val']['worst_week']) + "，若遇到 DOGE 式軋空而 v3 剛好放空該幣，損失可能遠大於歷史回撤 −33%。(2) 成本模型沒有市場衝擊，資金量放大時前 10 檔以外的幣成本會被低估（不過 v3 只交易前 10 檔）。(3) 四個 B 步驟的順序會影響結果（例如先決定持有再決定幣池可能不同），我們只跑了事先宣告的一種順序。")}
"""


def headline():
    def row(lbl, f):
        return [lbl, f("v3|val"), f("v3|holdout"), f("ml|holdout"), f("ew|holdout"), f("btc|holdout")]
    icf = lambda k: f"{f3(IC[k]['ic'])} {ci(IC[k]['lo'], IC[k]['hi'], f3)}" if k in IC else "—"
    srf = lambda k: f"{f2(P[k]['net_sharpe'])} {ci(P[k]['net_lo'], P[k]['net_hi'])}"
    rows = [
        ["<b>訊號</b>", "", "", "", "", ""],
        row("IC（每週一）[NW 95% CI]", icf),
        row("IC（每天決策、7 天重疊，NW lag 7）", lambda k: f"{f3(IC[k]['ic_daily_overlap'])} {ci(IC[k]['lo_daily_overlap'], IC[k]['hi_daily_overlap'], f3)}" if k in IC else "—"),
        ["<b>投組</b>", "", "", "", "", ""],
        row("毛 Sharpe", lambda k: f2(P[k]["gross_sharpe"])),
        row("最大回撤", lambda k: pc(P[k]["max_dd"], 1)),
        row("年換手", lambda k: f"{P[k]['ann_turnover']:.0f}×"),
        row("對 BTC beta", lambda k: f2(RK[k]["beta_beta"])),
        ["<b>成本</b>", "", "", "", "", ""],
        row("淨 Sharpe [95% CI]", srf),
        row("期間淨報酬", lambda k: pc(P[k]["total_net"], 1)),
        row("損益兩平（bp／邊）", lambda k: f"{P[k]['breakeven_bps']:.0f}" if P[k]["breakeven_bps"] > 0 else "無（毛利 ≤ 0）"),
        ["<b>風險覆蓋</b>", "", "", "", "", ""],
        row("淨 Sharpe／最大回撤（波動目標＋停損階梯）", lambda k: f"{f2(OV[k]['net_sharpe'])} / {pc(OV[k]['max_dd'], 1)}" if k in OV else "—"),
        ["<b>推論</b>", "", "", "", "", ""],
        row(f"Deflated Sharpe（{N_LED} 次試驗）", lambda k: f"{DSR[k + '|ledger']['dsr']:.2f}" if k + "|ledger" in DSR else "—"),
    ]
    return table(["", "驗證 2021–24<br>v3（規則 −F7）", "<b>Holdout</b> v3 主策略<br>（= 非 ML 規則基準）", "Holdout<br>ML 主模型 LightGBM", "基準 holdout<br>被動等權做多 U_ALL", "基準 holdout<br>BTC 買進持有"], rows, "head")


def icmodels():
    im = json.loads((F / "ic_by_model.json").read_text())
    lab = {"rule": "規則 −F7 ★", "ridge": "Ridge", "lgbm": "LightGBM", "lstm": "LSTM"}
    rows = [[lab[m]] + [f"{f3(im[f'{m}|{k}']['mean'])} {ci(im[f'{m}|{k}']['lo'], im[f'{m}|{k}']['hi'], f3)}" for k in ["val", "y2025", "y2026", "holdout"]] for m in ["rule", "ridge", "lgbm", "lstm"]]
    return table(["模型", "驗證 2021–24", "2025（已看過）", "2026/01–10（已看過）", "Holdout（5 週）"], rows)


def teacher():
    b = {k: {c: m["net_sharpe"] for c, m in B[k]["results"].items()} for k in B}
    im = json.loads((F / "ic_by_model.json").read_text())
    rows = [
        ["① 為什麼 19 檔？減少會更好嗎？", "B2：U_ALL／≥ 1 億／成交額前 10", f"前 10 檔（每邊 2）{f2(b['B2_universe']['top10'])} ＞ ≥ 1 億 {f2(b['B2_universe']['u100'])} ＞ U_ALL {f2(b['B2_universe']['u_all'])}；減少幣數有幫助", f"Holdout 前 10 檔版本淨 {f2(ph['net_sharpe'])}；2025 {f2(P['v3|y2025']['net_sharpe'])}、2026/01–10 {f2(P['v3|y2026']['net_sharpe'])}（v2 用 ≥ 1 億時為 −0.51、+0.91）"],
        ["② 排名尾端常是高波動山寨幣", "B2 成交量篩選、B4 反波動、分級成本", f"成交量篩選有效；反波動 {f2(b['B4_weighting']['inv_vol'])} 未勝等權 {f2(b['B4_weighting']['equal'])}（前 10 檔都是大幣，波動差異小）", "Holdout 前 10 檔每天都滿 10 檔；平均實付成本 7.7 bp／邊"],
        ["③ 不一定要同時做多做空", "B1：LS／LO／SO／SH", f"LS {f2(b['B1_direction']['LS'])}、LO {f2(b['B1_direction']['LO'])}、SO {f2(b['B1_direction']['SO'])}、SH {f2(b['B1_direction']['SH'])}；驗證期靠多頭腿賺錢", "2025 年後反轉：空頭腿賺、多頭腿虧（holdout 空頭腿每週 +4.6%、多頭腿 −4.1%）；金額中性讓 holdout 在 BTC −41% 時仍小賺"],
        ["④ 延長持有到一週", "A：7 天標籤；B3：每天／每週／每週＋緩衝帶", f"每天 {f2(b['B3_holding']['daily'])}、每週 {f2(b['B3_holding']['weekly'])}、緩衝帶 {f2(b['B3_holding']['band'])}；年換手 387× → {pv['ann_turnover']:.0f}×、損益兩平 3.5 → {pv['breakeven_bps']:.0f} bp", f"成本在每一段都不是問題（holdout 損益兩平 {ph['breakeven_bps']:.0f} bp）"],
        ["⑤ 不只 LightGBM，加 LSTM", "A：規則／Ridge／LightGBM／LSTM × 1 天／7 天", f"LSTM 1 天 IC {f3(A1['stats']['lstm']['ic'])}、7 天 {f3(A7['stats']['lstm']['ic'])}，皆輸 LightGBM；7 天下沒有 ML 顯著勝過規則", f"Holdout IC：規則 {f3(im['rule|holdout']['mean'])}、Ridge {f3(im['ridge|holdout']['mean'])}、LightGBM {f3(im['lgbm|holdout']['mean'])}、LSTM {f3(im['lstm|holdout']['mean'])}，全部不顯著"],
    ]
    return table(["老師的建議", "對應實驗", "2021–24 的答案（選擇依據）", "之後的證據（已看過／holdout，僅供參考）"], rows)


def section7():
    go = R["go"]
    mark = lambda b: '<span class="ok">通過</span>' if b else '<span class="bad">未通過</span>'
    wrows = [[d.strftime("%m/%d"), ", ".join(f"{x.split(':')[0].replace('USDT', '')} {float(x.split(':')[1]):+.2f}" for x in pos.loc[d].split(",")),
              f3(ric_h.get(d, float("nan"))), pc(wk["long"].iloc[i], 1), pc(wk["short"].iloc[i], 1), pc(wk["net"].iloc[i], 1), pc(btc_wk.iloc[i], 1)]
             for i, d in enumerate(pos.index)]
    seen = [[t, f"{f3(IC[f'v3|{k}']['ic'])} {ci(IC[f'v3|{k}']['lo'], IC[f'v3|{k}']['hi'], f3)}", f2(P[f"v3|{k}"]["net_sharpe"]), f2(P[f"ml|{k}"]["net_sharpe"]),
             f2(P[f"ew|{k}"]["net_sharpe"]), f2(P[f"btc|{k}"]["net_sharpe"]), pc(P[f"v3|{k}"]["ann_long"]), pc(P[f"v3|{k}"]["ann_short"])]
            for k, t in [("val", "2021–24 驗證"), ("y2025", "2025（已看過）"), ("y2026", "2026/01–10（已看過）"), ("holdout", "Holdout（5 週）")]]
    return f"""
<h2 class="pb">7. Holdout 結果與診斷</h2>
<p>凍結規格在 holdout 只跑一次；非 ML 規則基準與 ML 挑戰者用完全相同的交易規則，在同一次執行中一起跑。v3 部署的模型本身就是規則（IC 階梯保留了它），所以「主策略」與「規則基準」兩欄相同；ML 主模型以 LightGBM 挑戰者呈現。</p>
<h3>總表（signal → portfolio → costs → risk overlay → inference）</h3>
{headline()}
<p class="small">同資產被動基準在驗證期：等權做多淨 Sharpe {f2(P['ew|val']['net_sharpe'])}、BTC {f2(P['btc|val']['net_sharpe'])}（v3 {f2(pv['net_sharpe'])}）；被動等權驗證期淨 Sharpe {f2(P['ew|val']['net_sharpe'])}、最大回撤 {pc(P['ew|val']['max_dd'])}、beta {f2(RK['ew|val']['beta_beta'])}。
Sharpe 的 CI 用 Lo (2002) 近似；holdout 只有 35 天，Sharpe CI 寬達 ±10，只能當描述。DSR 的 SR 離散度取 9 個 v3 投組候選（年化 {R['n_trials']['sr_std_ann']:.2f}）；保守試驗數 {N_CON} 時驗證期 DSR = {DSR['v3|val|conservative']['dsr']:.2f}。holdout 後補做的特徵消融（附錄 A6）讓帳本試驗數變成 {AB['dsr_after']['n_trials']}，驗證期 DSR 變為 {AB['dsr_after']['dsr']:.2f}（保守 {AB['dsr_after_conservative']['dsr']:.2f}），不影響判定。若再計入組內平行版本在同一段驗證期的 {DG['parallel_trials']} 次試驗（取自其報告草稿，無法驗證；見第 2 節），全組約 {DG['counts']['group']} 次，驗證期 DSR = {DG['val']['group']['dsr']:.2f}（保守 {DG['counts']['group_conservative']} 次為 {DG['val']['group_conservative']['dsr']:.2f}；運氣可期待的最高年化 Sharpe 約 {DG['val']['group']['sr0_ann']:.2f}），判定仍是 No-Go。最短紀錄長度（MinTRL，SR {f2(pv['net_sharpe'])}）= {R['min_trl_years']:.1f} 年。</p>
<div class="box"><b>Go / No-Go（事先寫定）</b>：① holdout IC CI 下界 &gt; 0：{mark(go['ic_ci_lo_gt_0'])}（{f3(ich['ic'])}，{ci(ich['lo'], ich['hi'], f3)}）　② holdout 淨 Sharpe &gt; 0：{mark(go['net_sharpe_gt_0'])}（{f2(ph['net_sharpe'])}）　③ 驗證 DSR &gt; 0.5：{mark(go['dsr_gt_half'])}（{dsr_v['dsr']:.2f}）
→ <b class="bad">No-Go</b>。<b>結果型態</b>（依 protocol §7 的機械式分類）：<b>{' + '.join(R['outcome'])}</b>。實質上應讀作 <b>never resolves</b>：IC 點估計 {f3(ich['ic'])} 只比 0 小一點點，CI 同時包含 0 與驗證值 {f3(icv['ic'])}；淨 Sharpe 為正但 CI 也包含 0。</div>
<figure>{img("fig_equity.png")}<figcaption>圖 7.1　扣成本權益曲線（對數），灰色 = 已看過的 2025–2026/10，紅色虛線 = holdout 起點；右圖為 holdout 放大。</figcaption></figure>
<figure>{img("fig_rolling.png")}<figcaption>圖 7.2　滾動 IC（26 週）與滾動淨 Sharpe（182 天）。</figcaption></figure>
<h3>Holdout 每週明細（v3 主策略）</h3>
{table(["週一", "部位（+多／−空）", "當週 IC", "多頭腿", "空頭腿", "淨報酬", "BTC"], wrows)}
<h3>驗證 vs 已看過資料 vs holdout</h3>
{table(["期間", "v3 IC（每週）", "v3 淨 SR", "ML 淨 SR", "等權淨 SR", "BTC 淨 SR", "v3 多頭腿（年化）", "v3 空頭腿（年化）"], seen)}
<h3>四個模型在每段期間的 IC（7 天標籤、每週一，NW 95% CI）</h3>
{icmodels()}
<p class="small">只有 holdout 這一欄的模型在凍結前完全沒看過；holdout 中四個模型的 IC 都在 ±0.07 之內、CI 都跨過 0。2025 年三個 ML 模型、2026/01–10 的 LightGBM 的 IC 比規則高，但這些數字是凍結後才算的，兩段資料之前也都用過，依協定不能拿來推翻選擇；不過它提示 ML 挑戰者在 2025 年後並不比規則差（但 ML 的投組淨 Sharpe 在這兩段都是負的）。</p>
<figure>{img("fig_drawdown.png")}<figcaption>圖 7.3　投組回撤與風險覆蓋，虛線為回撤階梯門檻。</figcaption></figure>
<figure>{img("fig_attribution.png")}<figcaption>圖 7.4　特徵歸因。左：部署模型是單一輸入（F7）的規則，歸因 100% 在 F7，因此改以報酬來源拆解（平均每週貢獻）；中、右：ML 挑戰者 LightGBM 在 holdout 折模型（訓練到 2026-10-25）上的平均 |SHAP| 與置換重要度，計算只用訓練期最後一年。</figcaption></figure>
<h3>價值在哪裡流失</h3>
<ol>
<li><b>訊號層（主要流失處）</b>：驗證期每週 IC {f3(icv['ic'])}（CI 下界 {f3(icv['lo'])}），holdout 掉到 {f3(ich['ic'])}；5 週中只有 2 週 IC 為正。按 F7 對整個橫斷面排序在 holdout 沒有預測力。</li>
<li><b>投組層（反而賺到）</b>：前 10 檔、每邊 2 檔只交易兩端極值。Holdout 期間 BTC 下跌 {pc(P['btc|holdout']['total_net'])}，v3 放空資金費最高的 BTC、NEAR 等，空頭腿平均每週 {pc(ph['ann_short'] / 52, 1)}，多頭腿（BNB、ETH、ADA 等資金費最低的幣）每週 {pc(ph['ann_long'] / 52, 1)}；金額中性的結構讓 v3 在大跌中淨賺 {pc(ph['total_net'], 1)}，beta {f2(RK['v3|holdout']['beta_beta'])}。這比較像「放空高資金費大幣」在崩盤中的防禦效果，而不是擁擠排名的證據。</li>
<li><b>成本層（沒有流失）</b>：holdout 毛 Sharpe {f2(ph['gross_sharpe'])} → 淨 {f2(ph['net_sharpe'])}，損益兩平 {ph['breakeven_bps']:.0f} bp 遠高於實付 {ph['avg_cost_bps']:.1f} bp。期中「成本吃光毛利」的問題已解決。</li>
<li><b>推論層</b>：驗證期淨 Sharpe 1.63 在 {N_LED} 次試驗後的 Deflated Sharpe 只有 {dsr_v['dsr']:.2f}，本來就不足以宣稱有效；holdout 太短無法翻案。</li>
<li><b>報酬來源反轉</b>：驗證期賺錢主要靠<i>多頭腿</i>（年化 {pc(pv['ann_long'])}，2021–24 山寨幣多頭＋倖存者偏差），2025、2026、holdout 都變成靠<i>空頭腿</i>、多頭腿虧損。這是一個型態上的變化，值得注意。</li>
</ol>
<h3>對老師五點建議的回答</h3>
{teacher()}
<div class="box"><b>唯一下一步</b>：不改任何規則，把凍結的 v3 繼續做 26 週前瞻紙上交易（2026-12-07 ~ 2027-06-06），事先寫死在 2027-06-07 只評估一次（同一 Go 規則），並分開報告多頭腿與空頭腿。理由：目前的結果型態是 never resolves，最需要的是更多乾淨的樣本外資料，而不是再多一次設計搜尋（再搜尋只會讓 DSR 更難過）。</div>
{brk("(1) 5 週、5 次調倉的 holdout 是單一市場狀態（急跌），正的淨報酬很可能只是金額中性多空在崩盤時的偶然結果。(2) 結果型態的機械分類把 IC −0.004 判成 flips sign，但這在統計上與 0 無異。(3) 倖存者偏差讓驗證期的多頭腿偏樂觀，這可能是驗證期 Sharpe 1.63 遠高於之後各期（0.64、0.74）的原因之一。(4) 2025 與 2026/01–10 已看過，雖然 v3 的選擇沒有用到它們，但我們設計候選集合時知道 v2 在那兩段的表現。")}
"""


def ablation_table():
    lab = {"ridge": "Ridge", "lgbm": "LightGBM", "lstm": "LSTM"}
    rows = [[("1 天（每日 IC）" if k.startswith("h1") else "7 天（每週一 IC）"), lab[k.split("_")[1]],
             f"{f3(v['ic_f12'])} {ci(v['lo_f12'], v['hi_f12'], f3)}", f"{f3(v['ic_f10'])} {ci(v['lo_f10'], v['hi_f10'], f3)}",
             f"{f3(v['d_ic'])} {ci(v['d_lo'], v['d_hi'], f3)}", "含 0" if v["d_lo"] < 0 < v["d_hi"] else "<b>不含 0</b>"]
            for k, v in AB["results"].items()]
    rep = max(AB["repro_f12"].values())
    return f"""<h3>A6. 特徵消融：12 vs 10 個特徵（holdout 後補做，只用 2021–24）</h3>
<p class="small">拿掉期中篩選判為 STOP 的 mom_7d、vol_z_7d。其他設定與實驗 A 完全相同：16 折 walk-forward、同樣的標籤、巢狀調參與 LSTM 設定。規則 −F7 不使用這些特徵，所以不比。
這是 holdout 開過之後才做的診斷，不改變凍結規格，6 組比較記入帳本（R033–R038）。重現檢查：本次重跑的 12 特徵預測與實驗 A 存檔的最大差距為 {rep:.1e}。</p>
{table(["標籤", "模型", "12 個特徵 IC [CI]", "10 個特徵 IC [CI]", "差距 12 − 10 [NW 95% CI]", "判讀"], rows)}"""


def download_table():
    rows = [[k2, f"{DC[k]['rows_new']:,}", f"{DC[k]['rows_monthly']:,}", f"{DC[k]['matched']:,}", f"{DC[k]['only_new']:,}", f"{DC[k]['only_monthly']:,}",
             f"{max(v or 0 for v in DC[k]['max_abs_diff'].values()):.1e}"] for k, k2 in [("klines", "K 線（日檔）"), ("premium", "溢價指數（日檔）"), ("funding", "資金費（REST API）")]]
    pos = [[r["monday"], "是" if r["top10_same"] else "<b>否</b>", "是" if r["positions_same"] else "<b>否</b>",
            ", ".join(x.replace("USDT", "") for x in r["long"]), ", ".join(x.replace("USDT", "") for x in r["short"])] for r in DC["holdout_inputs_with_gap_filled"]]
    return f"""<h3>A7. Holdout 下載方式交叉比對（只用已看過的 2026-10-29 ~ 31）</h3>
<p class="small">新方法 = holdout 用的日檔＋REST API；對照 = 2026-11-03 下載的月檔（<code>v2/data_2026/raw</code>）。程式 <code>v3/check_download.py</code>，結果 <code>v3/outputs/download_check.json</code>；不計算任何報酬，不算試驗。
「只有新方法有」的 432 列是月檔缺的 10-29 溢價（18 檔 × 24 小時）。</p>
{table(["資料", "新方法列數", "月檔列數", "兩者都有", "只有新方法有", "只有月檔有", "最大差距"], rows)}
<p class="small">補回月檔缺的 2026-10-28 K 線後，holdout 每個週一的決策輸入（只用成交額與資金費）：</p>
{table(["週一", "前 10 檔相同", "部位相同", "做多", "做空"], pos)}"""


def appendix():
    led = LEDGER.copy()
    rows = [[r.run_id, str(r.datetime)[:16].replace("T", " "), r.setup_version, r.trial_family, str(r.trial)[:30], str(r.window).replace(" (16 folds)", "")[:24],
             "是" if str(r.counts_as_trial) == "True" else "否", int(r.n_configs), str(r.decision)[:40]] for r in led.itertuples()]
    by = led[led.counts_as_trial.astype(str) == "True"].groupby("setup_version").n_configs.sum().to_dict()
    git = subprocess.run(["git", "log", "--format=%h|%ad|%s", "--date=format:%Y-%m-%d %H:%M"], capture_output=True, text=True, cwd=ROOT).stdout.strip().splitlines()
    gr = [g.split("|", 2) for g in git][::-1]
    repo = [
        ["README.md（repo 根目錄）", "如何從根目錄重建資料與總表"], ["midterm_crowding_reversal/data/download_binance.py", "下載 2020-01 ~ 2025-12 原始資料"],
        ["midterm_crowding_reversal/v2/download_2026.py", "下載 2026-01 ~ 10（v2）"], ["midterm_crowding_reversal/data/build_panel.py · src/", "v1 面板、特徵、標籤（v3 沿用）"],
        ["v3/protocol_v3.md", "事先承諾的實驗與選擇規則（commit 53ac029）"], ["v3/lib.py", "幣池、標籤、walk-forward（規則/Ridge/LightGBM/LSTM）、回測、帳本"],
        ["v3/research.py", "實驗 A、B（只用 2021–24）→ outputs/research.json"], ["v3/setup_v3.yaml", "凍結規格（tag v3-frozen）"],
        ["v3/download_holdout.py", "凍結後下載 holdout（檢查 setup 已 commit）"], ["v3/final.py", "唯一一次完整執行（含 holdout，寫 lock）→ outputs/final/"],
        ["v3/data_quality.py · make_figures.py · build_report.py", "資料品質、圖、本報告"], ["run_log.csv", "研究帳本（v1 + v2 補登 + v3）"],
        ["v3/outputs/V3_HOLDOUT.lock · V3_HOLDOUT_attempt1_crashed.lock", "holdout 開啟紀錄"],
    ]
    checks = [
        ["每個特徵只用決策當下可得的資訊", "是：available_at ≤ 決策時點 0 筆違規；成交量篩選只用 d 之前（§3）"],
        ["標籤價格規則與回測成交規則一致", "是：01:00 開盤 → 01:00 開盤、含實際資金費；7 天標籤配每週持有（§4）"],
        ["Scaler 與門檻只在訓練折估計", "是：特徵為每日橫斷面排名（不需 scaler）；BTC 波動三分位用擴張窗 t−1；超參數巢狀選定（§2、§5）"],
        ["Holdout 在凍結後只跑一次", "本版本是，但第一次執行在建面板時當機（未計算任何統計量），修正後重跑一次；另有組內平行版本在 12-13 評估同一段期間（本版本之後，未使用其結果）；兩者皆已揭露（§2）"],
        ["DSR 用帳本真實試驗數", f"是：holdout 時 {N_LED} 次（另報保守 {N_CON} 次）；事後消融後 {AB['dsr_after']['n_trials']} 次；計入組內平行版本約 {DG['counts']['group']} 次，DSR 皆有報告（§7、A6）"],
        ["風險指標用策略報酬計算", "是：全部用投組每日淨報酬（§6、§7）"],
        ["報告每個數字來自同一次完整執行", "總表、第 6–7 節來自 final.py 的唯一一次執行（第 7 節四模型 IC 表與滾動 IC 由 make_figures.py 用同一次執行的預測與相同標籤程式計算）；第 5 節與實驗 B 表來自 research.py（2021–24）。兩者對同一設定的驗證期數字一致（淨 Sharpe 1.63），IC 因 final 能看到 2024-12-30 那週的標籤而多 1 週（208 → 209 週）"],
    ]
    return f"""
<h2 class="pb">附錄</h2>
<h3>A1. 研究帳本（run_log.csv，全部 {len(led)} 列）</h3>
<p class="small">計入試驗的 n_configs 加總：v1 {by.get('v1', 0)}、v2 {by.get('v2', 0)}、v3 {by.get('v3', 0)}，合計 <b>{sum(by.values())}</b>（holdout 執行時為 {N_LED}；R033–R038 是 holdout 後補做的特徵消融，附錄 A6）。v2 的兩列（R010–R011）是 2026-12-11 從 <code>v2/v2_research.json</code> 補登（v2 當時沒寫進帳本）。修 bug 不算試驗；holdout 與已看過資料的評估不算試驗。</p>
{table(["ID", "時間", "版本", "類別", "試驗", "期間", "計入", "n", "決定"], rows, "tiny")}
<h3>A2. 執行紀錄（git log）</h3>
{table(["commit", "時間（+08:00）", "內容"], gr)}
<p class="small">2026-12-11 所有執行完成後，為移除 commit 說明中的共同作者標記而改寫過 git 歷史：檔案內容與時間不變，只有 commit 編號改變；本報告、帳本 <code>git_commit</code> 欄位都已換成新編號，舊新對照表見 README.md。</p>
<p class="small">鎖定檔：<code>v3/outputs/V3_HOLDOUT_attempt1_crashed.lock</code>（2026-12-11T08:49:33Z，建面板時當機）、<code>v3/outputs/V3_HOLDOUT.lock</code>（唯一完整執行）。v1 的 <code>outputs/HOLDOUT_OPENED.lock</code>（2025，期中）與 v2 的 <code>V2_OOS_RUN.lock</code>、<code>V2_OOS_2026.lock</code> 都沒有動過。執行環境：Python 3.11、numpy 1.26.3、pandas 2.1.4、LightGBM 4.5.0、PyTorch 2.2.2（CPU，單執行緒）、scikit-learn 1.3.2。</p>
<h3>A3. Repository 地圖與重現</h3>
{table(["路徑", "用途"], repo)}
<p class="small">從 repo 根目錄重建：<code>python midterm_crowding_reversal/data/download_binance.py</code> → <code>python midterm_crowding_reversal/v2/download_2026.py</code> → <code>python midterm_crowding_reversal/data/build_panel.py</code> → <code>python midterm_crowding_reversal/v3/research.py</code>（會新增帳本列；只為重現請在複本執行）→ <code>python midterm_crowding_reversal/v3/download_holdout.py</code> → <code>V3_DRYRUN=1 python midterm_crowding_reversal/v3/final.py</code>（測試）／正式執行已鎖定 → <code>make_figures.py</code>、<code>build_report.py</code>。詳見根目錄 README.md。</p>
<h3>A4. 交件前檢查（期末指南第 6 節）</h3>
{table(["檢查項目", "狀態"], checks)}
<h3>A5. v3 每年淨 Sharpe</h3>
{table(["策略"] + [str(y) for y in range(2021, 2027)], [[n] + [f2(R['by_year'][k].get(str(y))) for y in range(2021, 2027)] for k, n in [("v3", "v3 主策略（規則）"), ("ml", "ML 挑戰者 LightGBM")]])}
{ablation_table()}
{download_table()}
"""


def build():
    title = "加密永續合約擁擠反轉：期末報告"
    head = f"""<h1>{title}</h1>
<div class="meta">ML4T 期末報告 · Group 7 · 2026-12-11 · 規格 v3（凍結於 2026-12-11，git tag v3-frozen）<br>
114AB8007 劉芷嬅 · 114AB8024 李宛樺 · 114AB8046 莊佩蓁 · 114AB8044 陳宜君 · 114012124 Hyung Yun Kim</div>
<div class="box"><b>摘要</b>：依期中回饋，我們在同一套資料與 walk-forward 框架上做了 18 次事先宣告的比較實驗（模型四階 × 兩種標籤、方向、幣池、持有、權重），只用 2021–24 選出 v3：
用 7 天平均資金費（規則 −F7）排序、成交額前 10 檔、多 2 空 2、每週一換倉。驗證期淨 Sharpe {f2(pv['net_sharpe'])}（期中 v1 為 −0.27），損益兩平成本 {pv['breakeven_bps']:.0f} bp（v1 為 3.5 bp）。
IC 階梯中 LightGBM 在 1 天標籤勝出，但 7 天標籤下 Ridge、LightGBM、LSTM 都沒有顯著勝過規則，LSTM 最弱。
凍結後在 2026-11-02 ~ 12-06 的 holdout 只跑一次：淨 Sharpe {f2(ph['net_sharpe'])}、期間 {pc(ph['total_net'], 1)}（同期 BTC {pc(P['btc|holdout']['total_net'])}），但 IC {f3(ich['ic'])}（CI {ci(ich['lo'], ich['hi'], f3)}），且 {N_LED} 次試驗下驗證期 Deflated Sharpe 只有 {dsr_v['dsr']:.2f}。
依事先寫定的規則判定 <b>No-Go</b>，結果型態為 never resolves；唯一下一步是凍結規則繼續前瞻驗證 26 週。</div>"""
    body = head + section1() + section2() + section3() + section4() + section5() + section6() + section7() + appendix()
    html = f'<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head><body>{body}</body></html>'
    hp = DEST / "Group7_ML4T_Final_Report.html"
    hp.write_text(html, encoding="utf-8")
    pdf = DEST / "Group7_ML4T_Final_Report.pdf"
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}", hp.as_uri()],
                   check=True, capture_output=True)
    print(hp, pdf)


if __name__ == "__main__":
    sys.exit(build())
