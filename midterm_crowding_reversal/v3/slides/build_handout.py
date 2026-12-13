"""每頁投影片 + 中文講解的講義 PDF（A4 直式，一頁一張投影片）。

    python midterm_crowding_reversal/v3/slides/build_handout.py
需要先有 finaldocs/Group7_ML4T_Final_Presentation.pdf（PowerPoint 匯出）。
"""
from __future__ import annotations

import base64
import subprocess
from pathlib import Path

import json

import pypdfium2

HERE = Path(__file__).resolve().parent
FINAL = HERE.parents[2] / "finaldocs"
DECK_PDF = FINAL / "Group7_ML4T_Final_Presentation.pdf"
OUT_HTML = FINAL / "Group7_ML4T_Final_簡報中文講解.html"
OUT_PDF = FINAL / "Group7_ML4T_Final_簡報中文講解.pdf"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# 每頁：(標題, 這頁在講什麼, 重點, 名詞, 可能被問)
PAGES = [
    ("封面：一次誠實的 holdout",
     "開場直接講結論：期中的成本問題解決了，老師的五點建議都做了實驗，但在只跑一次的新資料 holdout 上，訊號沒有被確認，依事先寫好的規則判定 No-Go（不能宣稱有效）。",
     ["期末不是推翻重做，而是在同一套資料與驗證框架上做比較實驗。",
      "所有設定選擇只用 2021–2024；holdout 是 2026-11-02 ~ 12-06，凍結規格後才下載、只跑一次。",
      "結論標籤：No-Go、never resolves（樣本太短，無法判斷訊號是否還在）。"],
     [("No-Go", "事先寫好的三項判定條件沒有全部通過，所以不能說策略有效。"),
      ("never resolves", "結果太不確定：信賴區間同時包含 0 和驗證期的數字。")],
     [("結果是負的，研究是不是失敗了？", "期末指南明確說流程正確的負結果不扣分；我們的重點是流程乾淨、結論誠實。")]),
    ("相對期中改了什麼：老師五點建議 → 五個實驗",
     "把老師期中提的五點建議一一對到實驗，並說出每個實驗的答案。下方綠框是最後凍結的 v3 規格。",
     ["① 幣種：只留成交額前 10 檔、每邊 2 檔，淨 Sharpe 1.25，比全部幣（0.90）好。",
      "② 山寨幣：用成交量篩選有幫助；反波動權重沒有勝過等權（1.60 vs 1.63）。",
      "③ 方向：多空 0.95、只做多 0.93、只做空 −0.23、空擁擠＋多 BTC/ETH 0.15 → 保留多空。",
      "④ 持有：每天換倉 −1.02、每週 1.63、每週＋緩衝帶 1.25 → 每週一全換。",
      "⑤ 模型：加入 LSTM，四個模型同一套切分比較；7 天標籤下沒有 ML 勝過規則。",
      "v3：用 7 天平均資金費（−F7）排序，前 10 檔，多最不擁擠 2 檔、空最擁擠 2 檔，每週一換倉，等權。"],
     [("淨 Sharpe", "扣掉交易成本後的風險調整報酬（年化）。"),
      ("−F7", "過去 7 天平均資金費取負號；資金費越高代表多單越擁擠，分數越低、越該放空。")],
     [("為什麼是 2 檔不是 3 檔？", "前 10 檔時每邊 3 檔就佔 6/10，排名意義變小，所以事先規定前 10 檔版本每邊 2 檔。"),
      ("一次改一個因子的順序會影響結果嗎？", "會，我們只跑了事先宣告的一種順序（B1→B4），報告有揭露。")]),
    ("設定與協定：先寫規則，holdout 只開一次",
     "說明資料怎麼切、流程怎麼保證沒有偷看。這頁是「流程正確」的證據，是評分重點。",
     ["資料分四段：2020 只訓練；2021–24 驗證（所有選擇在這裡做）；2025–2026/10 期中已看過（只報告）；2026-11-02 ~ 12-06 是唯一乾淨的 holdout。",
      "Walk-forward：16 季、擴張窗、purge = 標籤長度 + 1 天、巢狀調參。",
      "五個步驟都有 git commit：寫協定 → 跑實驗（18 次試驗）→ 凍結（tag v3-frozen）→ 下載 holdout → 只跑一次（鎖定檔）。",
      "誠實揭露：第一次執行在建資料面板時當機，還沒算出任何數字；修好 bug 後才正式跑一次。holdout 日期仍需老師同意。"],
     [("Walk-forward", "用過去資料訓練、往後一季測試，再往前滾動，模擬真實上線。"),
      ("Purge", "把訓練集尾端和驗證期重疊的標籤刪掉，避免資訊洩漏。"),
      ("Holdout", "封存起來、規格凍結後才看一次的資料。")],
     [("當機那次算不算看了 holdout？", "那次在讀原始檔後、算任何統計量之前就停了，沒有看到結果，也沒有改任何規則；紀錄都保留在 repo 讓老師判斷。"),
      ("為什麼 holdout 只有 5 週？", "2025 和 2026/01–10 期中都用過了，乾淨的只剩 11 月以後；短是事先知道的取捨。")]),
    ("資料與時間點正確性",
     "證明每個輸入在決策時點（每天 00:00 UTC）都拿得到，沒有偷看未來。",
     ["42,550 列特徵中，用到的最後一筆資料晚於決策時點的有 0 列。",
      "19 檔 Binance USDT 永續：每小時 K 線、溢價指數、實際資金費結算。",
      "標籤和回測都用 01:00 UTC 開盤價進出，價格規則一致。",
      "成交量篩選和成本分級只用決策前 30 天；排序平手依代號，結果可重現。",
      "倖存者偏差：只有現存幣，LUNA、FTT 一開始就不在資料裡（不是「被排除」），結果偏樂觀。",
      "Holdout 12/1–12/7 的資金費改用官方公開 API（資料庫只有月檔）。"],
     [("PIT（point-in-time）", "每個數字都只用當時已經公開的資訊。"),
      ("資金費", "永續合約多空雙方每 8 小時互付的費用；正值代表多單付給空單。")],
     [("LUNA 崩盤有沒有影響？", "LUNA 不在資料裡；2022 年 5 月只是拿來測這 19 檔在崩盤期間的表現（v3 當月 −6.6%，BTC −15.6%）。")]),
    ("模型與驗證：7 天下 ML 沒有勝過規則",
     "回應老師「不要只比 LightGBM、加 LSTM」。四個模型 × 兩種標籤，同樣 12 個特徵、同一套切分，用 IC 比較。",
     ["升級規則：新模型和目前模型的 IC 差距，信賴區間要大於 0 才換。",
      "1 天標籤：LightGBM 最好（IC 0.063），重現期中結果；但 1 天訊號必須每天換倉，成本吃光。",
      "7 天標籤：規則 0.058、Ridge 0.058、LightGBM 0.064，差距都在雜訊內（CI 約 ±0.045），所以保留最簡單的規則。",
      "LSTM 兩種標籤都最弱（7 天 0.029，CI 含 0）；19 檔 × 約 200 週資料太少。",
      "holdout 後補做特徵消融：拿掉期中判為 STOP 的 mom_7d、vol_z_7d，6 組比較中 5 組 IC 沒有差別 → 兩個特徵沒有額外預測力（附錄 A6）。"],
     [("IC", "預測分數和實際報酬的排名相關係數；> 0 代表排名有預測力。"),
      ("信賴區間（CI）", "數字的合理範圍；包含 0 表示可能其實沒有效果。")],
     [("為什麼規則沒有用到這 12 個特徵？", "部署的是規則 −F7，只用 F7 一個輸入；12 個特徵用在三個 ML 模型，LightGBM 也在 holdout 上用同樣規則跑過。F7 是 v2 才選出的，不在期中凍結的 12 個特徵裡，這是 ML 比較上的一個限制。"),
      ("LightGBM IC 比較高，為什麼不用？", "高的幅度（+0.006）遠小於誤差範圍，依事先規則不升級；而且它的特徵歸因主要是跟 BTC 相關性和波動度，不是擁擠度本身。")]),
    ("投組實驗 B1–B4",
     "一次改一個因子，看哪一種投組設計在 2021–24 最好。橘色是每一步選中的。",
     ["選擇規則：2021–22 和 2023–24 兩段淨 Sharpe 都要 > 0，再取全期最高。",
      "B1 方向：多空 0.95 最高且兩段都正；只做空在 2023–24 山寨幣上漲時 −0.99。",
      "B2 幣池：前 10 檔 1.25 最高，支持老師「刪掉部分山寨幣」的建議。",
      "B3 持有：每天換倉年換手 334 倍、淨 −1.02；每週全換 1.63 最好；緩衝帶反而略差。",
      "B4 權重：前 10 檔都是大幣，反波動沒有幫助。"],
     [("年換手", "一年內部位被換掉幾倍，越高成本越多。"),
      ("緩衝帶", "持有中的幣只要還在前 4 名就不換，以減少交易。")],
     [("為什麼緩衝帶比較差？", "它少換手，但會留下已經不擁擠的部位，訊號變舊。")]),
    ("回測與成本：成本已經不是瓶頸",
     "期中失敗的主因是成本，這頁證明已經解決。",
     ["年換手 387 倍 → 55 倍。",
      "損益兩平成本每邊 3.5 bp → 115 bp，實際只付約 7.8 bp。",
      "驗證期淨 Sharpe −0.27 → +1.63。",
      "成本掃描：成本加到 4 倍，驗證期淨 Sharpe 仍有 1.27；已看過的 2025、2026 在約 3–4 倍才歸零。"],
     [("bp", "萬分之一（0.01%）。"),
      ("損益兩平成本", "交易成本高到多少時，淨報酬會變成 0。")],
     [("成本假設合理嗎？", "依流動性分級：日均成交 ≥ 3 億每邊 7 bp、1–3 億 10 bp、< 1 億 15 bp，另加實際資金費；沒有算市場衝擊。")]),
    ("風險：市場中性，但每週持有有尾部風險",
     "回應老師「要整體看」：所有風險指標都用整個投組每天的淨報酬計算。",
     ["v3 對 BTC beta −0.02（接近 0），最大回撤 −33%；等權做多和 BTC 都約 −80%。",
      "風險覆蓋（20% 波動目標＋回撤停損）把回撤降到 −26%，但 Sharpe 降到 1.23，所以只報告、不部署。",
      "尾部風險：ML 挑戰者 2021 年 4 月放空 DOGE，DOGE 三天漲 22%、70%、60%，週間沒有停損，兩週虧 82%。這是真實事件，不是資料錯誤。"],
     [("Beta", "跟大盤（BTC）一起漲跌的程度；0 代表不受大盤影響。"),
      ("VaR95 / ES95", "最差 5% 日子的損失門檻／平均損失。")],
     [("v3 會不會也遇到 DOGE 式軋空？", "會，v3 驗證期最差一週 −22%；這是報告裡寫的風險之一，加週間停損可以作為未來研究。")]),
    ("總表：holdout 只跑一次",
     "期末指南規定的總表：訊號、投組、成本、風險覆蓋、推論；欄位是驗證期、holdout、基準。",
     ["主策略本身就是非 ML 規則，所以「v3」等於規則基準；ML 主模型用 LightGBM 在同一套交易規則下並跑。",
      "Holdout：淨 Sharpe 1.77、期間 +2.4%；同期等權做多 −36%、BTC −41%。",
      "但訊號 IC −0.004，CI [−0.213, +0.205]，等於 0。",
      "Deflated Sharpe（61 次試驗）驗證期只有 0.19；holdout 後補做特徵消融多 6 次試驗，變成 67 次、0.17，判定不變。",
      "Holdout 只有 5 週，Sharpe 的 CI 約 ±10，數字只能當描述，不能當證明。"],
     [("Deflated Sharpe", "考慮「試了很多次才找到」的運氣成分後，Sharpe 是否仍顯著；> 0.5 才算過。"),
      ("試驗次數 61 → 67", "期中 v1 29 次＋v2 14 次＋期末 v3 18 次＝61（holdout 時）；之後補做特徵消融 6 次，共 67，全部記在研究帳本 run_log.csv。")],
     [("賺錢了為什麼還是 No-Go？", "Go 需要三項全過：IC 顯著、淨 Sharpe > 0、DSR > 0.5；只過了淨 Sharpe 一項。")]),
    ("權益曲線",
     "用圖看整段期間：驗證期穩定上升，2025 後變小，holdout 崩盤時幾乎持平。",
     ["左圖（對數刻度）：v3 在 2021–24 穩定上升；2025、2026 仍為正但 Sharpe 只有約 0.6–0.7。",
      "橘色 ML 挑戰者在 2021 年 4 月 DOGE 事件幾乎歸零。",
      "右圖 holdout：BTC、等權做多一路跌約 40%，v3 幾乎持平、最後小賺 — 這是金額中性多空的效果。"],
     [("扣成本後", "所有曲線都已扣交易成本與資金費。")],
     [("2025 年之後為什麼變弱？", "報酬來源改變：驗證期靠多頭腿賺錢，2025 之後變成靠空頭腿（下一頁）。")]),
    ("診斷：價值在哪裡流失",
     "期末指南要求說明價值在哪裡流失。我們從訊號 → 投組 → 成本 → 推論逐層檢查。",
     ["訊號（流失）：IC 從 0.059 掉到 −0.004，5 週只有 2 週為正。",
      "投組（反而賺）：放空資金費最高的 BTC、NEAR 等，空頭腿每週 +4.6%，多頭腿 −4.1%。",
      "成本（沒問題）：毛 2.03 → 淨 1.77，損益兩平 62 bp。",
      "推論（沒過）：DSR 0.19（61 次試驗；加上事後消融 67 次為 0.17），最短需要 2.3 年的紀錄才能確認。",
      "下方圖：驗證期多頭腿賺錢，2025 後變空頭腿賺、多頭腿虧，賺錢型態已經改變。",
      "Go 規則三項只過一項 → No-Go，結果型態 never resolves。"],
     [("多頭腿／空頭腿", "做多的那 2 檔／做空的那 2 檔各自的報酬貢獻。"),
      ("MinTRL", "以目前 Sharpe 要確認有效，最少需要多長的實盤紀錄。")],
     [("holdout 賺錢是不是運氣？", "很可能是：5 週剛好遇到崩盤，金額中性的多空結構在大跌時本來就有防禦效果，不能當成擁擠排序有效的證據。")]),
    ("結論與唯一下一步",
     "收尾：學到什麼、holdout 說了什麼、只提一個下一步。",
     ["學到：每週持有＋前 10 檔解決了成本；7 天下資金費規則和 ML 一樣好；LSTM 最弱。",
      "Holdout：5 週淨 Sharpe 1.77 但 IC ≈ 0 → No-Go、never resolves。",
      "唯一下一步：規則完全不改，繼續前瞻驗證 26 週（到 2027-06-06），只評估一次，並分開報告多頭腿、空頭腿。",
      "為什麼只做這一步：現在最缺的是乾淨的新資料；再改設計只會增加試驗數、讓 DSR 更難過。"],
     [],
     [("為什麼不加停損或換成只做空？", "那等於看了結果再改設計，要算新的試驗；期末指南要求只提一個下一步，我們選擇先收集資料。")]),
]

CSS = """
@page { size: A4; margin: 12mm 14mm; }
body { font-family: "PingFang TC", "Heiti TC", "Microsoft JhengHei", sans-serif; font-size: 10pt; line-height: 1.5; color: #2B2622; }
.page { break-after: page; }
.page:last-child { break-after: auto; }
.hdr { display: flex; justify-content: space-between; font-size: 9pt; color: #7A5C48; margin-bottom: 4px; }
h2 { font-size: 15pt; color: #3F5B4A; margin: 2px 0 6px 0; }
img { width: 80%; display: block; margin: 0 auto; border: 1px solid #D8CFBC; border-radius: 4px; }
.lead { background: #EFE9D7; padding: 6px 10px; border-radius: 4px; margin: 8px 0; }
h3 { font-size: 11pt; color: #C77B5A; margin: 8px 0 3px 0; }
ul { margin: 0 0 4px 18px; padding: 0; } li { margin: 2px 0; }
.terms td { padding: 2px 6px; vertical-align: top; font-size: 9.8pt; } .terms td:first-child { white-space: nowrap; font-weight: 600; color: #3F5B4A; }
.qa p { margin: 2px 0 5px 0; font-size: 10pt; } .q { font-weight: 600; }
.zh { background: #F7F1E6; padding: 5px 9px; border-radius: 4px; font-size: 10pt; margin: 2px 0 4px 0; }
.cover h1 { font-size: 22pt; color: #3F5B4A; margin: 40mm 0 4mm 0; }
"""


def build():
    zh = json.loads((HERE / "script.json").read_text(encoding="utf-8"))["zh"]
    doc = pypdfium2.PdfDocument(str(DECK_PDF))
    assert len(doc) == len(PAGES), (len(doc), len(PAGES))
    parts = ['<div class="page cover"><h1>Group 7 期末簡報：逐頁中文講解</h1>'
             '<p>加密永續合約擁擠反轉 · ML4T 期末 · 2026-12</p>'
             '<p>每頁上方是投影片，下方是：這頁在講什麼、重點、中文逐字稿（對照英文講稿；英文講稿在 PPTX 的講者備註與 Group7_ML4T_Final_Presentation_Script_EN.md）、名詞解釋、可能被問的問題與回答。'
             '數字都來自期末報告同一次執行（<code>v3/outputs</code>）。報告 10 分鐘，每頁約 50 秒。</p></div>']
    for i, (title, lead, pts, terms, qa) in enumerate(PAGES):
        img = doc[i].render(scale=2.0).to_pil()
        tmp = HERE / f"_s{i + 1:02d}.png"; img.save(tmp)
        b64 = base64.b64encode(tmp.read_bytes()).decode(); tmp.unlink()
        h = [f'<div class="page"><div class="hdr"><span>第 {i + 1} / {len(PAGES)} 頁</span><span>Group 7 · ML4T 期末簡報講解</span></div>',
             f"<h2>{title}</h2>", f'<img src="data:image/png;base64,{b64}">', f'<div class="lead">{lead}</div>',
             "<h3>重點</h3><ul>" + "".join(f"<li>{p}</li>" for p in pts) + "</ul>"]
        h.append(f'<h3>中文逐字稿（英文講稿的對照）</h3><p class="zh">{zh[i]}</p>')
        if terms:
            h.append('<h3>名詞</h3><table class="terms">' + "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in terms) + "</table>")
        if qa:
            h.append('<h3>可能被問</h3><div class="qa">' + "".join(f'<p><span class="q">Q：{q}</span><br>A：{a}</p>' for q, a in qa) + "</div>")
        h.append("</div>")
        parts.append("".join(h))
    html = f'<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><title>Group 7 期末簡報中文講解</title><style>{CSS}</style></head><body>{"".join(parts)}</body></html>'
    OUT_HTML.write_text(html, encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT_PDF}", OUT_HTML.as_uri()],
                   check=True, capture_output=True)
    print(OUT_PDF)


if __name__ == "__main__":
    build()
