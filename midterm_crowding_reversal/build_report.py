"""Fill the midterm report from outputs/*.json -> report/report.html, .pdf (Chrome) and .docx (Word).

Every number comes from outputs/, so re-running a step and then this script keeps the report
in sync. Holdout cells stay 【待填】 until 08_holdout.py has run. Interpretation paragraphs
that need judgement live in report/narrative.yaml (written after reading the results).
"""

import base64
import csv
import json
import subprocess
import tempfile
from pathlib import Path

import yaml

from src.config import OUT, ROOT, SANDBOX, SETUP

REP = (SANDBOX or ROOT) / "report"
REP.mkdir(exist_ok=True)
J = lambda n: json.loads((OUT / n).read_text(encoding="utf-8"))  # noqa: E731
dc, tri, mc, bt, rk, res = (J(n) for n in ["data_checks.json", "triage.json", "model_comparison.json",
                                           "backtest.json", "risk.json", "results.json"])
ho = J("holdout.json") if (OUT / "holdout.json").exists() else None
NARR = ROOT / "report" / "narrative.yaml"
N = yaml.safe_load(NARR.read_text(encoding="utf-8")) if NARR.exists() and not SANDBOX else {}
rows = list(csv.DictReader((OUT.parent / "run_log.csv").open(encoding="utf-8")))
TODO = '<span class="todo">【待填】</span>'
ch = bt["chosen"]
NAME = {"rule": "規則（-funding_z_30d）", "ridge": "Ridge", "lgbm": "LightGBM"}

IMGS = {}


def img(name, w="100%"):
    b = base64.b64encode((OUT / name).read_bytes()).decode()
    IMGS[f"data:image/png;base64,{b}"] = (OUT / name).as_uri()
    return f'<img src="data:image/png;base64,{b}" style="width:{w}">'


pct = lambda x: f"{x * 100:.1f}%"  # noqa: E731
f2 = lambda x: f"{x:.2f}"  # noqa: E731
f3 = lambda x: f"{x:+.3f}"  # noqa: E731
ci = lambda d, a="lo", b="hi": f"[{d[a]:+.3f}, {d[b]:+.3f}]"  # noqa: E731
sci = lambda d: f"{d['sharpe']:.2f} [{d['sharpe_lo']:.2f}, {d['sharpe_hi']:.2f}]"  # noqa: E731
n = lambda k, default=TODO: N.get(k, default)  # noqa: E731

S, T, Pp = mc["summary"], bt["table"], mc["paired"]
yes = lambda b: "是" if b else "否"  # noqa: E731
num = lambda x, fmt: "—" if x is None or x != x else format(x, fmt)  # noqa: E731
mtrl = (f"約 {bt['min_track_record_years']:.1f} 年" if bt['min_track_record_years'] != float('inf')
        else "無法計算（淨 Sharpe ≤ 0，再長的紀錄也證明不了正報酬）")

# ---------- tables
pit_t = "".join(f"<tr><td>{r['level']}</td><td>{r['check']}</td><td><b>{r['result']}</b></td><td>{r['note']}</td></tr>"
                for r in csv.DictReader((OUT / "pit_table.csv").open(encoding="utf-8-sig")))
leak_t = "".join(f"<tr><td>{r['feature']}</td><td>{r['max_abs_corr']:.3f}</td><td>{'是' if r['flagged'] else '否'}</td></tr>"
                 for r in dc["leakage"])
FEAT_DESC = {
    "funding_z_30d": ("訊號", "擁擠多單需付費 → 反轉", "30d／日", "自身 z 分數 → 排名", "強趨勢牛市時擁擠可持續很久"),
    "funding_last": ("訊號", "最新一次結算的擁擠程度", "1 次結算", "排名", "單次跳動是雜訊"),
    "funding_streak": ("訊號", "連續同號 → 擁擠在累積", "30d", "天數 → 排名", "結算間隔改變時計數失真"),
    "premium_mean_1d": ("訊號", "合約價高於現貨 → 多方擠", "1d", "排名", "流動性差的幣雜訊大"),
    "premium_chg_1d": ("訊號", "擁擠程度的變化", "1d", "差分 → 排名", "事件日跳動"),
    "rev_1d": ("訊號", "短期過度反應後回歸", "1d", "排名", "消息驅動的單邊行情"),
    "mom_7d": ("訊號", "中期延續（和擁擠互相制衡）", "7d", "波動調整 → 排名", "動能崩潰"),
    "vol_z_7d": ("訊號", "異常成交量 → 部位擁擠／換手", "7d vs 30d", "z 分數 → 排名", "上幣或新聞日"),
    "rvol_7d": ("狀態", "個幣風險環境", "7d", "排名", "單一事件主導"),
    "btc_rvol_tercile": ("狀態", "全市場高波動時反轉更劇烈或失效", "30d", "擴張窗三分位", "門檻只能用過去資料算"),
    "funding_dispersion": ("狀態", "全市場擁擠分歧度 → 機會多寡", "1d", "水準（log）", "幣數少時不穩"),
    "corr_btc_30d": ("狀態", "和 BTC 連動高 → 避險效果差", "30d", "排名", "非同步交易"),
}
feat_t = "".join(f"<tr><td>{k}</td>" + "".join(f"<td>{x}</td>" for x in v) + "</tr>" for k, v in FEAT_DESC.items())
tri_rows = [r for r in tri["triage"] if r.get("verdict") != "STATE"]
mark = lambda b: "✓" if b else "✗"  # noqa: E731
tri_t = "".join(
    f"<tr><td>{r['feature']}</td><td>{f3(r['ic'])}</td><td>{ci(r)}</td><td>{(r['pos_fold_share'] if r['ic'] > 0 else 1 - r['pos_fold_share']):.0%}</td>"
    f"<td>{f3(r['ic_3d'])}/{f3(r['ic_7d'])}</td><td>{f3(r['placebo_5d'])}/{f3(r['placebo_21d'])}</td>"
    f"<td>{r['bh_q']:.3f}</td><td>{r['spread_bp_per_day']:.1f}</td>"
    f"<td>{mark(r['g1_correct'])}{mark(r['g2_relation'])}{mark(r['g3_shape'])}{mark(r['g4_feasible'])}{mark(r['g5_multiple'])}</td>"
    f"<td><b>{r['verdict']}</b></td></tr>" for r in tri_rows)
cnt = {v: sum(1 for r in tri_rows if r["verdict"] == v) for v in ["PROCEED", "REVISE", "STOP"]}
dag_t = "".join(
    f"<tr><td>{d['feature']}</td><td>{f3(d['ic'])}</td><td>{f3(d['placebo_5d'])} / {f3(d['placebo_21d'])}</td>"
    f"<td>{f3(d['ic_btc_beta_controlled'])}</td><td>{' / '.join(f3(v) for v in d['ic_by_btc_vol_tercile'].values())}</td>"
    f"<td>{yes(d['same_sign_all_regimes'])}</td><td>{d['event_alignment']}</td></tr>" for d in tri["dag"])

mt = "".join(
    f"<tr><td>{NAME[k]}{' ★' if k == ch else ''}</td><td>{f3(S[k]['ic'])}</td><td>{ci(S[k])}</td><td>{S[k]['t']:.2f}</td>"
    f"<td>{S[k]['icir']:.2f}</td><td>{S[k]['pos_fold_share']:.0%}</td><td>{'否' if S[k]['lo'] <= 0 <= S[k]['hi'] else '是'}</td></tr>"
    for k in ["rule", "ridge", "lgbm"])
pt = "".join(f"<tr><td>{k.replace('lgbm', 'LightGBM').replace('ridge', 'Ridge').replace('rule', '規則').replace('-', ' 減 ')}</td>"
             f"<td>{v['d_ic']:+.4f}</td><td>[{v['lo']:+.4f}, {v['hi']:+.4f}]</td>"
             f"<td>{'顯著' if not (v['lo'] <= 0 <= v['hi']) else '不顯著'}</td></tr>" for k, v in Pp.items())
shap_sorted = sorted(mc["shap_mean_abs"].items(), key=lambda x: -x[1])
shap_t = "".join(f"<tr><td>{k}</td><td>{v * 1e4:.2f}</td><td>{mc['shap_direction'][k]:+.2f}</td>"
                 f"<td>{sum(1 for t in mc['shap_top_by_fold'] if t == k)}</td></tr>" for k, v in shap_sorted)
cs = mc["conformal_summary"]
low_cov = ", ".join(f"fold {c['fold']}（{c['model']} {pct(c['coverage'])}）" for c in mc["conformal_low_folds"]) or "無"
alphas = sorted({f"{f['ridge_alpha']:g}" for f in mc["folds"]}, key=float)


def hcell(k):
    if not ho or k not in ho["table"]:
        return f"<td>{TODO}</td><td>{TODO}</td><td>{TODO}</td>" if k in ("rule", "ridge", "lgbm", "ew_long") else "<td>—</td><td>—</td><td>—</td>"
    h = ho["table"][k]
    return f"<td>{pct(h['total'])}</td><td>{f2(h['sharpe'])}</td><td>{pct(h['max_dd'])}</td>"


PNAME = {"rule": "規則：做空最擠 3、做多最不擠 3", "ridge": "Ridge 多 3 空 3", "lgbm": "LightGBM 多 3 空 3",
         f"{ch}_invvol": f"{NAME[ch]} + 反波動配置", f"{ch}_overlay": f"{NAME[ch]} + 波動目標與停損階梯",
         "ew_long": "被動：可交易幣等權做多", "btc_long": "BTC 做多（參考）"}
perf_t = "".join(
    f"<tr><td>{PNAME[k]}{' ★' if k == ch else ''}</td><td>{pct(T[k]['ann_ret'])}</td><td>{pct(T[k]['vol'])}</td>"
    f"<td>{sci(T[k])}</td><td>{pct(T[k]['max_dd'])}</td>"
    f"<td>{num(T[k].get('ann_turnover'), '.0f')}</td><td>{num(T[k].get('breakeven_bps'), '.1f')}</td>{hcell(k)}</tr>"
    for k in PNAME if k in T)
sweep_t = "".join(f"<tr><td>{int(r['cost_bps'])}</td><td>{f2(r['rule'])}</td><td>{f2(r['ridge'])}</td><td>{f2(r['lgbm'])}</td></tr>"
                  for r in bt["sweep"])
var_t = "".join(f"<tr><td>{k}</td><td>{pct(v[0])}</td><td>{pct(v[1])}</td></tr>" for k, v in rk["var_cvar_95"].items())
reg_t = "".join(f"<tr><td>{r['regime']}</td><td>{r['days']}</td><td>{f2(r['sharpe'])}</td><td>{pct(r['ann_ret'])}</td><td>{pct(r['max_dd'])}</td></tr>"
                for r in rk["regime_slices"])
st_t = "".join(f"<tr><td>{k}</td><td>{pct(v['total'])}</td><td>{pct(v['worst_day'])}</td><td>{pct(v['btc'])}</td></tr>"
               for k, v in rk["stress"].items() if "btc" in v)
sp3 = [(k, v) for k, v in rk["stress"].items() if "btc" not in v][0]
dd = rk["drawdown"]
ladder_t = ", ".join(f"{ {'warn': '警示 5%', 'halve': '減半 10%', 'stop': '停止 15%', 'flat': '平倉 20%'}[k]}：{v} 天"
                     f"（首次 {rk['ladder_first_breach'][k] or '未觸發'}）" for k, v in rk["ladder_days_breached"].items())
ledger = "".join(f"<tr><td>{r['run_id']}</td><td>{r['datetime'][:16]}</td><td>{r['trial_family']}</td><td>{r['trial']}</td>"
                 f"<td>{r['gate']}</td><td>{r['decision']}</td><td>{r['counts_as_trial']}</td><td>{r['n_configs']}</td></tr>" for r in rows)
fal = bt["falsified"]
hold_ic = (f"{f3(ho['ic'][ch]['ic'])} {ci(ho['ic'][ch])}" if ho else TODO)
hold_sr = (f"{sci(ho['table'][ch])}" if ho else TODO)
hold_mdd = pct(ho["table"][ch]["max_dd"]) if ho else TODO
hold_be = f"{ho['table'][ch]['breakeven_bps']:.1f} bp" if ho else TODO
hold_ov = f2(ho["table"][f"{ch}_overlay"]["sharpe"]) if ho else TODO
hold_fig = img("fig_holdout.png", "85%") if ho else ""
hold_line = (f"封存期 {ho['window'][0]} 至 {ho['window'][1]}（打開時間 {ho['opened_at']}）："
             f"IC {hold_ic}，淨 Sharpe {hold_sr}，確認檢定（淨 Sharpe &gt; 0 且 IC 下界 &gt; 0）"
             f"{'<b>通過</b>' if ho['confirmatory_pass'] else '<b>未通過</b>'}。" if ho else
             f"封存期 2025 仍未打開；需負責人同意後執行 <code>08_holdout.py --i-have-approval</code>，只測一次。{TODO}")
comp = bt["components"]
iv = bt["invvol_vs_equal"]
R = res

html = f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<title>擁擠度反轉期中報告</title>
<style>
body{{font-family:"Microsoft JhengHei","PingFang TC",sans-serif;max-width:880px;margin:24px auto;color:#222;line-height:1.65;font-size:14px;padding:0 16px}}
h1{{font-size:26px;margin-bottom:4px}} h2{{color:#1f4e9c;border-bottom:3px solid #1f4e9c;padding-bottom:4px;margin-top:32px}}
h3{{color:#1f4e9c;font-size:16px}} .sub{{color:#666}} .todo{{color:#c0392b;font-weight:bold}}
table{{border-collapse:collapse;width:100%;margin:8px 0;font-size:12px}} th,td{{border:1px solid #c9cfd8;padding:4px 6px;text-align:left;vertical-align:top}}
th{{background:#e3e9f3}} .box{{background:#eef3fb;border-left:4px solid #1f4e9c;padding:10px 14px;margin:12px 0}}
.warn{{background:#fff7e8;border-left:4px solid #e0a020;padding:10px 14px;margin:12px 0}}
.fill{{background:#f2fbf2;border-left:4px solid #2e8b57;padding:10px 14px;margin:12px 0}}
code{{background:#f3f3f3;padding:0 3px}} img{{display:block;margin:8px auto}}
@media print{{h2{{page-break-after:avoid}} table,img{{page-break-inside:avoid}}}}
</style></head><body>
<h1>加密永續合約擁擠度反轉策略</h1>
<div class="sub">Crypto Perps Crowding Reversal · ML4T 期中 Proposal（v1，已填入實驗結果）<br>
作者：{n('authors', '<span class="todo">【組員姓名/學號】</span>')} ・ 課程：Machine Learning for Algorithmic Trading（張庭瑜老師）・ 報告日期 2026-11-10</div>

<h2>0. 一頁看懂</h2>
<div class="box"><b>一句話：</b>每天 00:00 UTC 用 Binance 永續合約的資金費率與溢價，替 19 個幣打「擁擠度分數」，
01:00 開盤做空最擁擠的 3 個、做多最不擁擠的 3 個，持有 24 小時；報酬已扣掉（或加上）持有期間實際收付的資金費，再扣每邊 7 bp 成本。</div>
<table><tr><th>階段</th><th>指標</th><th>驗證 2021–2024</th><th>Holdout 2025</th><th>基準</th></tr>
<tr><td>訊號</td><td>日 IC [HAC 95% CI]、ICIR、正 IC fold 比例</td><td>{f3(R['signal']['ic'])} {ci(R['signal'])}、{R['signal']['icir']:.2f}、{R['signal']['pos_fold_share']:.0%}</td><td>{hold_ic}</td><td>—</td></tr>
<tr><td>投組</td><td>毛 Sharpe、MDD、年換手</td><td>{f2(R['portfolio']['gross_sharpe'])}、{pct(T[ch]['max_dd'])}、{R['portfolio']['ann_turnover']:.0f}×</td><td>{f2(ho['table'][ch]['gross_sharpe']) if ho else TODO}、{hold_mdd}</td><td>等權做多 Sharpe {f2(T['ew_long']['sharpe'])}</td></tr>
<tr><td>成本</td><td>7 bp 下淨 Sharpe [CI]、損益兩平（bp/邊）</td><td>{sci(T[ch])}、{bt['breakeven_bps']:.1f}（{bt['breakeven_zone']}）</td><td>{hold_sr}、{hold_be}</td><td>—</td></tr>
<tr><td>風險覆蓋</td><td>加 overlay 後淨 Sharpe、MDD</td><td>{f2(T[f'{ch}_overlay']['sharpe'])}、{pct(T[f'{ch}_overlay']['max_dd'])}</td><td>{hold_ov}</td><td>—</td></tr>
<tr><td>推論</td><td>DSR（trials = N）、最短紀錄年數</td><td>{bt['dsr']['dsr']:.2f}（N = {bt['n_trials']}）、{mtrl}</td><td>—</td><td>—</td></tr></table>
<div class="fill"><b>結論先講：</b>{n('headline')}</div>
<p><b>結果型態（Ch.20 五型）：</b>{n('pattern', R['pattern_validation'])}</p>

<h2>1. 研究框架（Research Framework，Ch.6）</h2>
<h3>1.1 機制、優勢來源、對手</h3>
<p><b>機制：</b>永續合約用資金費率讓價格貼近現貨。槓桿多單過度擁擠時，資金費率與溢價異常偏高，多方要持續付費，擁擠部位也容易被連環清算而反轉，因此承接另一邊的人可以拿到補償。</p>
<p><b>優勢來源：</b>課本 Table 6.1 的「資金限制與提供流動性」：擁擠方受槓桿與保證金限制，我們提供另一邊的部位並收取補償（資金費＋反轉）。<b>對手：</b>追高的槓桿多單，為了維持看漲部位願意付費。</p>
<p><b>證偽條件（事先寫死，任一成立就停止）：</b>① 驗證期採用模型的日 IC 95% CI 包含 0；② 7 bp/邊下淨 Sharpe ≤ 0。
<br><b>檢驗結果：</b>① {'<b>成立</b>' if fal['ic_ci_contains_0'] else '不成立'}（{NAME[ch]} IC {ci(S[ch])}）；② {'<b>成立</b>' if fal['net_sharpe_le_0'] else '不成立'}（淨 Sharpe {f2(T[ch]['sharpe'])}）。</p>
<h3>1.2 交易設定 setup.yaml（v1，2026-10-26 凍結，早於任何資料下載）</h3>
<table><tr><th>欄位</th><th>內容</th></tr>
<tr><td>交易範圍</td><td>課本 case study 的 19 檔 Binance USDT 永續；上市滿 60 天、過去 30 天日均成交額 ≥ 2,000 萬 USDT（只用 t 之前資料）</td></tr>
<tr><td>決策時點</td><td>每日 00:00 UTC 算訊號；01:00 UTC 那根 1h K 棒開盤價成交；持有 24 小時</td></tr>
<tr><td>可用資訊</td><td>00:00 前已收盤的 1h K 棒與溢價指數；funding_time ≤ 00:00 的<b>已結算</b>資金費；最長回看 30 天</td></tr>
<tr><td>分數轉交易</td><td>分數最高 3 檔做多、最低 3 檔做空，等權（每檔 0.5/3）；可交易 &lt; 8 檔或停損觸發時空手</td></tr>
<tr><td>限制</td><td>淨曝險 0、總曝險 100%、單一幣 ≤ 20%、不加槓桿</td></tr>
<tr><td>成本</td><td>每邊 5 bp 手續費 + 2 bp 半價差 = 7 bp；資金費依實際結算紀錄計入報酬；掃描 0–40 bp</td></tr>
<tr><td>Holdout</td><td>2025 整年封存；規格凍結後、經負責人同意才開一次</td></tr>
<tr><td>版本</td><td>v1（凍結時 git {SETUP['git_commit_at_freeze']}）；改只做多、改換倉頻率、加新成本項 → v2</td></tr></table>
<h3>1.3 驗證協定（protocol.md）</h3>
<ul><li>Walk-forward：擴張訓練窗（自 2020-01-01），驗證 2021Q1–2024Q4 共 16 個日曆季 fold，每季重訓；標籤 1 天，訓練與驗證間 purge 1 天；不需 embargo。{('跳過的 fold（可交易訓練日 &lt; 120）：' + ', '.join(str(s['fold']) for s in mc['skipped_folds'])) if mc.get('skipped_folds') else '16 個 fold 全部有效。'}</li>
<li>調參：每個訓練窗最後 20% 當內部驗證（同樣 purge）。模型升階：成對 ΔIC 的 HAC CI 下界 &gt; 0 才採用較複雜的模型。</li>
<li>封存：<code>src/config.research_only()</code> 刪除 2025 年後所有列並 assert；<code>build_panel.py</code> 把 2025 列另存 <code>data/processed/sealed/</code>；<code>08_holdout.py</code> 先寫 lock 檔再讀，第二次執行會拒絕。</li>
<li>研究帳本：每次看結果都記入 <code>run_log.csv</code>；DSR 的 N = 計入列的 n_configs 總和 = <b>{bt['n_trials']}</b>。</li></ul>
<div class="warn">what could break this：若在看過 holdout 後再調參、或帳本漏記，結論失效；2021–2024 只涵蓋一輪加密牛熊（2021 牛市、2022 熊市與 LUNA/FTX、2023–24 回升），市場環境種類有限。</div>

<h2>2. 資料基礎（Data，Ch.2–5）</h2>
<table><tr><th>項目</th><th>內容</th></tr>
<tr><td>來源</td><td>Binance USDT-M 公開資料庫 data.binance.vision（免 API key）：1h K 棒 {dc['rows_hourly']:,} 筆、1h 溢價指數 {dc['rows_premium']:,} 筆、資金費實際結算 {dc['rows_funding']:,} 筆（研究期）。下載：{n('download_date')}，<code>data/download_binance.py</code></td></tr>
<tr><td>時間戳</td><td>全部 UTC；K 棒以開盤時間標記（00:00 那根涵蓋 00:00–01:00）；資金費以結算時間標記。加密 7×24，無收盤</td></tr>
<tr><td>結算間隔</td><td>非 8 小時的結算筆數：{json.dumps(dc['non_8h_settlements'], ensure_ascii=False) if dc['non_8h_settlements'] else '無'}；持有期資金費一律用實際紀錄加總，每日筆數分布 {json.dumps(dc['settlements_per_holding_day'])}</td></tr>
<tr><td>公司行為</td><td>N/A：加密合約無分割、配息</td></tr></table>
<h3>PIT 檢查表（老師指定 Ch.02 PITValidator）</h3>
<table><tr><th>層級</th><th>檢查</th><th>結果</th><th>說明</th></tr>{pit_t}</table>
<p>Ch.02 <code>PITValidator.check_future_leakage</code>（門檻 {dc['leak_threshold']}，從 notebook 複製到 <code>src/pit.py</code>）逐幣跑每個特徵與「次日成交報酬」的相關，表中為 19 檔中的最大 |相關|。
<code>leaky_control</code> 是故意放進去的明日報酬，用來確認檢查器真的抓得到洩漏：</p>
<table><tr><th>特徵</th><th>最大 |corr|</th><th>被標記</th></tr>{leak_t}</table>
{img("fig_knowledge_delay.png", "70%")}
<p><b>品質報告：</b>研究期面板 {dc['panel_rows']:,} 列、{dc['symbols']} 檔（{dc['panel_first']} 至 {dc['panel_last']}）；重複時間戳 {json.dumps(dc['duplicates'])}；OHLC 邏輯錯誤 {dc['ohlc_violations']} 筆；非正價格 {dc['non_positive_prices']} 筆；
缺 1h K 棒合計 {sum(dc['missing_hourly_bars'].values())} 根（不補值，缺成交棒當天該幣不交易）；合格但缺 01:00 成交棒 {dc['eligible_missing_exec_bar']} 次。
每日可交易檔數 {dc['tradable_min_max'][0]}–{dc['tradable_min_max'][1]}，2021–2024 平均 {dc['tradable_mean_2021_2024']:.1f} 檔；可交易 ≥ 8 檔的第一天是 {dc['first_tradable_day']}；不足 8 檔而空手 {dc['days_fewer_than_8_tradable']} 天。
各幣第一筆資料：{', '.join(f'{k} {v}' for k, v in dc['first_bar'].items())}。重建：<code>python data/build_panel.py</code>，面板雜湊 {dc['panel_hash']}。</p>
{img("fig_tradable_count.png", "85%")}
<div class="warn">what could break this：存活者偏誤（無 LUNA、FTT 等已下市合約）會讓「做空最擁擠」看起來較差或較好都可能：被清算歸零的幣若在資料中，做空它們會大賺，所以偏誤方向對空方其實可能是<b>低估</b>，對多方是高估；我們不能確定淨方向，只能揭露。</div>

<h2>3. 特徵工程（Ch.7–10）</h2>
<h3>3.1 標籤</h3>
<p><code>ret_long = log(px[d+1 01:00] / px[d 01:00]) − funding_hold</code>，funding_hold = (d 01:00, d+1 01:00] 內實際結算的資金費總和。資金費 &gt; 0 時多方付給空方，所以做多要扣、做空要加。
模型目標是當天可交易幣之間的橫斷面去均值。標籤 1 天、每天決策，<b>標籤不重疊，有效樣本等於名目樣本</b>。回測用同一個 01:00 開盤價（簡單報酬版本）。</p>
<h3>3.2 特徵表（12 個候選，每天在可交易幣間排名到 [−0.5, 0.5]）</h3>
<table><tr><th>特徵</th><th>角色</th><th>驅動假說</th><th>回看</th><th>表示方式</th><th>已知失效情境</th></tr>{feat_t}</table>
<p>過濾：回看 ≤ 30 天、每個都有機制、訊號與狀態分開。事先寫好的去重規則（|ρ| &gt; 0.8 只留先列者）去掉：{', '.join(tri['dedup_dropped']) or '無'}。模型實際輸入 {len(tri['model_features'])} 個。</p>
<h3>3.3 Triage 五道關卡（驗證期 2021–2024，{tri['n_val_days']} 天）</h3>
<table><tr><th>特徵</th><th>日 IC</th><th>HAC 95% CI</th><th>同號 fold</th><th>IC 3d/7d</th><th>安慰劑 5d/21d</th><th>BH q</th><th>毛價差 bp/日</th><th>關卡 1–5</th><th>判定</th></tr>{tri_t}</table>
<p>關卡：1 正確性（往回推 5、21 天後 |IC| 降到一半以下）；2 關聯（CI 不含 0）；3 形狀（五分位平均報酬單調）；4 可行性（多 3 空 3 的毛價差 &gt; 2×來回成本×換手）；5 多重檢定（BH q &lt; 0.05）。
PROCEED {cnt['PROCEED']} 個、REVISE {cnt['REVISE']} 個、STOP {cnt['STOP']} 個。btc_rvol_tercile 與 funding_dispersion 是全市場同值的狀態變數，不做橫斷面 IC。<b>判定只用於報告，不用來刪特徵</b>（模型輸入在 setup 就固定，避免用驗證期挑特徵）。</p>
{img("fig_triage_ic.png", "80%")}
<h3>3.4 前三名特徵的 DAG 與四個檢查</h3>
<p>以 funding_z_30d 為例：干擾因子（要控制）BTC 漲跌、該幣自身動能；中介變數（不控制）未平倉量變化；碰撞變數（絕對不控制）「當天是否大規模清算」。</p>
<table><tr><th>特徵</th><th>IC</th><th>安慰劑 5d / 21d</th><th>扣 BTC beta 後 IC</th><th>IC：低/中/高 BTC 波動</th><th>各狀態同號</th><th>事件對齊</th></tr>{dag_t}</table>
<p>{n('features_comment', '')}</p>
<div class="warn">what could break this：19 檔每天排名雜訊大；不同資金費特徵彼此高度相關，看起來的「多個證據」可能只是同一個。</div>

<h2>4. 模型開發（Ch.11–15）</h2>
<table><tr><th>階層</th><th>日 IC</th><th>HAC 95% CI</th><th>t</th><th>ICIR（年化）</th><th>正 IC fold</th><th>有訊號？</th></tr>{mt}</table>
<table><tr><th>成對比較</th><th>ΔIC</th><th>HAC 95% CI</th><th>結論</th></tr>{pt}</table>
<p><b>採用：{NAME[ch]}</b>（依 protocol：複雜模型的 ΔIC CI 下界要 &gt; 0 才升階）。</p>
{img("fig_ic_by_fold.png", "100%")}
<p>Ridge 的 α 掃 10<sup>−3</sup>–10<sup>4</sup>（8 個值），各 fold 選到 {', '.join(alphas)}。LightGBM：L1 損失、max_depth 3、learning_rate 0.03、提早停止 50，網格 {len(mc['folds'][0]['lgbm_params'])} 個參數共 8 組（上限 30）。</p>
<h3>SHAP（LightGBM，16 fold 合併；描述性，非因果）</h3>
<table><tr><th>特徵</th><th>平均 |SHAP|（×10⁻⁴）</th><th>方向（特徵值與 SHAP 的相關）</th><th>為該 fold 最重要的次數</th></tr>{shap_t}</table>
{img("fig_shap.png", "75%")}
<p>{n('shap_comment')}</p>
<p><b>Conformal 90% 區間</b>（內部驗證殘差 90% 分位數）：Ridge 平均覆蓋率 {pct(cs['ridge']['mean'])}（最低 {pct(cs['ridge']['min'])}），LightGBM {pct(cs['lgbm']['mean'])}（最低 {pct(cs['lgbm']['min'])}）。低於 80% 的 fold：{low_cov}。</p>
<div class="warn">what could break this：若驗證與 holdout 不一致，先判斷是預測力下降、轉成部位時失真，還是市場狀態改變，而不是回頭調參。</div>

<h2>5. 策略設計（Ch.16–20）</h2>
<h3>5.1 回測協定</h3>
<table><tr><th>項目</th><th>設定</th></tr>
<tr><td>訊號時點</td><td>00:00 UTC 計算，01:00 UTC 開盤成交（延後 1 小時，避開 00:00 結算的模糊時點）</td></tr>
<tr><td>再平衡與持有</td><td>每日，持有 24h ＝ 標籤期間</td></tr><tr><td>部位</td><td>多 3 空 3，等權，單一幣 ≤ 20%</td></tr>
<tr><td>成交</td><td>01:00 開盤價；缺 K 棒當天該幣不交易</td></tr>
<tr><td>限制</td><td>淨曝險 0、總曝險 1，每天檢查</td></tr>
<tr><td>成本</td><td>每邊 7 bp × 換手（含 24h 價格漂移後再調回目標權重）＋實際資金費</td></tr>
<tr><td>引擎</td><td>無 overlay 時部位只由當天分數決定 → 向量化；overlay（波動目標、停損階梯）與路徑有關 → 逐日迴圈，只用 t−1 資訊</td></tr></table>
<h3>5.2 績效（7 bp/邊）</h3>
<table><tr><th rowspan=2>策略</th><th colspan=6>驗證期 {bt['window'][0]} 至 {bt['window'][1]}</th><th colspan=3>封存期 2025</th></tr>
<tr><th>年化</th><th>波動</th><th>淨 Sharpe [95% CI]</th><th>最大回撤</th><th>年換手</th><th>兩平 bp</th><th>總報酬</th><th>Sharpe</th><th>MDD</th></tr>{perf_t}</table>
{img("fig_equity.png", "95%")}
<p><b>報酬來源拆解（{NAME[ch]}，年化）：</b>價格部分 {pct(comp['price_pnl_ann'])}、資金費收入 {pct(comp['funding_pnl_ann'])}、成本 −{pct(comp['cost_ann'])}。</p>
<h3>5.3 成本掃描與損益兩平</h3>
<table><tr><th>每邊成本 bp</th><th>規則</th><th>Ridge</th><th>LightGBM</th></tr>{sweep_t}</table>
{img("fig_cost_sweep.png", "100%")}
<p>損益兩平 c* = 毛報酬 ÷ 換手 = <b>{bt['breakeven_bps']:.1f} bp/邊</b>，為假設成本的 {bt['breakeven_bps'] / bt['cost_bps']:.1f} 倍，屬於<b>{bt['breakeven_zone']}</b>；年換手 {T[ch]['ann_turnover']:.0f} 倍，平均持有約 {T[ch]['avg_hold_days']:.1f} 天。</p>
<p><b>配置比較：</b>反波動（20 日波動）淨 Sharpe {f2(T[f'{ch}_invvol']['sharpe'])} vs 等權 {f2(T[ch]['sharpe'])}（差 {iv['d_sharpe']:+.2f}）；平均 HHI 等權 {iv['hhi_equal']:.3f}、反波動 {iv['hhi_invvol']:.3f}。</p>
<h3>5.4 風險</h3>
<table><tr><th>風險</th><th>代理指標</th><th>控制</th><th>檢查頻率</th></tr>
<tr><td>市場</td><td>對 BTC 的 beta</td><td>多空等額，淨曝險 0</td><td>每日</td></tr>
<tr><td>因子</td><td>和動能、波動的暴露</td><td>mom_7d 作為制衡特徵；SHAP 檢查</td><td>每季重訓</td></tr>
<tr><td>槓桿</td><td>總曝險</td><td>≤ 100%，不加槓桿</td><td>每日</td></tr>
<tr><td>集中</td><td>單幣權重、HHI</td><td>單幣 ≤ 20%</td><td>每日</td></tr>
<tr><td>流動性</td><td>30 日成交額</td><td>≥ 2,000 萬 USDT 才可交易；價差 ×3 壓測</td><td>每日</td></tr>
<tr><td>模型</td><td>滾動 IC</td><td>停損階梯、狀態切片</td><td>每日／每季</td></tr>
<tr><td>操作</td><td>資料缺漏、API 失敗</td><td>缺棒不交易；儀表板只讀預算結果</td><td>每日</td></tr></table>
<p><b>尾端：</b>每日 95% VaR / CVaR：</p><table><tr><th>BTC 波動狀態</th><th>VaR</th><th>CVaR</th></tr>{var_t}</table>
<p><b>回撤：</b>最大 {pct(dd['depth'])}，從 {dd['peak']} 到 {dd['trough']}（{dd['duration_days']} 天），恢復：{dd['recovered']}{f"（{dd['recovery_days']} 天）" if dd['recovery_days'] is not None else ''}。
<b>對 BTC 的 beta（HAC）：</b>{rk['beta_hac']['beta']:+.3f} [{rk['beta_hac']['lo']:+.3f}, {rk['beta_hac']['hi']:+.3f}]。</p>
<p><b>壓力測試：</b></p><table><tr><th>事件</th><th>策略當月</th><th>最差一天</th><th>BTC 當月</th></tr>{st_t}</table>
<p>{sp3[0]}：淨 Sharpe {f2(sp3[1]['sharpe'])}、年化 {pct(sp3[1]['ann_ret'])}。</p>
<p><b>市場狀態切片（圖 4）：</b></p><table><tr><th>狀態</th><th>天數</th><th>淨 Sharpe</th><th>年化</th><th>MDD</th></tr>{reg_t}</table>
{img("fig_regimes.png", "85%")}
<p><b>Overlay：</b>波動目標（t−1 的 20 日已實現波動，目標年化 20%）＋停損階梯（回撤 5% 警示 → 10% 減半 → 15% 停止 → 20% 平倉；以基礎策略的回撤判斷，所以停手後也能恢復）。
有 overlay 淨 Sharpe {f2(T[f'{ch}_overlay']['sharpe'])}、MDD {pct(T[f'{ch}_overlay']['max_dd'])}；只有波動目標 {f2(T[f'{ch}_voltarget_only']['sharpe'])}；沒有 overlay {f2(T[ch]['sharpe'])}、MDD {pct(T[ch]['max_dd'])}。
停損階梯觸發：{ladder_t}。</p>
{img("fig_drawdown.png", "95%")}
<p>{hold_line}</p>{hold_fig}
<div class="warn">what could break this：極端行情時價差與滑價遠大於 7 bp；強勢多頭時擁擠可以持續好幾週，做空最擠的幣會連續虧損。{n('strategy_comment', '')}</div>

<h2>6. 結果、診斷與下一步</h2>
<ul><li><b>結果型態：</b>{n('pattern', R['pattern_validation'])}</li>
<li><b>Deflated Sharpe：</b>以帳本 N = {bt['n_trials']} 校正，每日 Sharpe {bt['dsr']['sr_daily']:.4f}，運氣門檻 {bt['dsr']['sr0_daily']:.4f}，DSR = <b>{bt['dsr']['dsr']:.2f}</b>（&lt; 0.95 代表不能排除是試很多次的運氣）。最短紀錄長度：{mtrl}。</li>
<li><b>診斷：</b>{n('diagnosis')}</li>
<li><b>一個具體下一步：</b>{n('next_step')}</li>
<li><b>監控與部署（期末範圍，先設計）：</b>儀表板「今日訊號」頁以 shadow mode 每天記錄排名；滾動 90 天 IC &lt; 0 且淨值回撤 &gt; 15% 時暫停；12 個特徵每月算 PSI（&gt; 0.25 重訓）；資金費結算間隔改變時自動提醒。</li></ul>

<h2>附錄 A：研究帳本（run_log.csv）</h2>
<p>修 bug 不算試驗。共 {len(rows)} 列，DSR 試驗數 N = {bt['n_trials']}。</p>
<table><tr><th>run</th><th>時間</th><th>家族</th><th>試驗</th><th>關卡</th><th>決定</th><th>計入</th><th>組數</th></tr>{ledger}</table>

<h2>附錄 B：如何重現（從 repo 根目錄）</h2>
<table><tr><th>指令</th><th>產出</th></tr>
<tr><td><code>python midterm_crowding_reversal/data/download_binance.py</code></td><td>data/crypto/market/*.parquet（Binance 公開資料）</td></tr>
<tr><td><code>cd midterm_crowding_reversal && python run_all.py</code></td><td>面板、PIT、triage、模型、回測、風險、總表（不含 holdout）</td></tr>
<tr><td><code>python 08_holdout.py --i-have-approval</code></td><td>封存期只跑一次</td></tr>
<tr><td><code>python build_report.py</code></td><td>本報告 HTML / PDF / Word</td></tr>
<tr><td><code>streamlit run app/streamlit_app.py</code></td><td>7 頁儀表板；<code>python app/live_signal.py</code> 存即時快取</td></tr></table>

<h2>附錄 C：交件前十問</h2>
<table><tr><th>問題</th><th>答案</th></tr>
<tr><td>每個特徵都說得出何時可得？</td><td>是：available_at ≤ 00:00 UTC 硬檢查（assert）＋知識延遲圖</td></tr>
<tr><td>幣池只用 t 時點資訊？下市偏誤有揭露？</td><td>是／是（PIT 表股票池層 FAIL 揭露）</td></tr>
<tr><td>標籤價格與回測成交價一致？</td><td>是：皆為 01:00 開盤</td></tr>
<tr><td>標準化、門檻只在訓練資料上估？</td><td>是：特徵為當日橫斷面排名；BTC 波動三分位用擴張窗</td></tr>
<tr><td>Purging 每個 fold 都有？</td><td>是：1 天（日曆日）</td></tr>
<tr><td>Holdout 只碰一次、在凍結之後？</td><td>{('是：' + ho['opened_at']) if ho else '是（尚未打開）'}</td></tr>
<tr><td>帳本記了每次調整？DSR 用這個次數？</td><td>是：N = {bt['n_trials']}</td></tr>
<tr><td>成本含手續費、價差、資金費？有掃描、兩平點？</td><td>是</td></tr>
<tr><td>限制和停損只用 t−1 資訊？</td><td>是：逐日迴圈只讀前一天的淨值與波動</td></tr>
<tr><td>能從 repo 根目錄重建？</td><td>是：附錄 B</td></tr></table>
</body></html>"""

(REP / "report.html").write_text(html, encoding="utf-8")
word_html = html
for k, v in IMGS.items():
    word_html = word_html.replace(k, v)
for a, b in [("100%", "640"), ("95%", "620"), ("90%", "600"), ("85%", "560"), ("80%", "520"), ("75%", "500"), ("70%", "460")]:
    word_html = word_html.replace(f'style="width:{a}"', f'width="{b}"')
(REP / "report_word.html").write_text(word_html, encoding="utf-8")

pdf = REP / "Crowding_Reversal_midterm_report.pdf"
for exe in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
    if Path(exe).exists():
        try:
            subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--user-data-dir={Path(tempfile.gettempdir()) / 'ml4t_pdf_profile'}",
                            f"--print-to-pdf={pdf}", (REP / "report.html").as_uri()],
                           check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        except subprocess.TimeoutExpired:  # chrome sometimes writes the PDF then lingers
            pass
        break

try:
    import win32com.client
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    doc = word.Documents.Open(str(REP / "report_word.html"))
    for shp in doc.InlineShapes:  # embed linked PNGs so the .docx stands alone
        if shp.LinkFormat is not None:
            shp.LinkFormat.SavePictureWithDocument = True
            shp.LinkFormat.BreakLink()
    doc.SaveAs2(str(REP / "Crowding_Reversal_midterm_report.docx"), FileFormat=16)
    doc.Close(False)
    word.Quit()
except Exception as e:
    print("Word export failed:", e)
print("wrote", REP)
