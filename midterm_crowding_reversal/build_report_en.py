"""English edition of the midterm report: outputs/*.json + outputs_en/fig_*.png -> report/report_en.html,
Crowding_Reversal_midterm_report_EN.pdf and .docx.

Same numbers and structure as build_report.py (the Chinese edition). Figures with English labels come
from figs_en.py, which only redraws saved outputs; nothing is re-run and the holdout is not re-opened.
Interpretation paragraphs live in report/narrative_en.yaml.
"""

import base64
import csv
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
OUT, FIG, REP = ROOT / "outputs", ROOT / "outputs_en", ROOT / "report"
SETUP = yaml.safe_load((ROOT / "setup.yaml").read_text(encoding="utf-8"))
J = lambda n: json.loads((OUT / n).read_text(encoding="utf-8"))  # noqa: E731
dc, tri, mc, bt, rk, res = (J(n) for n in ["data_checks.json", "triage.json", "model_comparison.json",
                                           "backtest.json", "risk.json", "results.json"])
ho = J("holdout.json") if (OUT / "holdout.json").exists() else None
N = yaml.safe_load((REP / "narrative_en.yaml").read_text(encoding="utf-8"))
rows = list(csv.DictReader((ROOT / "run_log.csv").open(encoding="utf-8")))
TODO = '<span class="todo">[TBD]</span>'
ch = bt["chosen"]
NAME = {"rule": "Rule (−funding_z_30d)", "ridge": "Ridge", "lgbm": "LightGBM"}

# Chinese values stored inside outputs/*.json
TR = {"硬底線（< 1 倍成本）": "hard floor (< 1× cost)", "只有在成本前為正（扣成本後消失）": "positive only before costs (gone after costs)",
      "未恢復": "not recovered", "N/A（非事件型特徵）": "N/A (not an event feature)", "全部": "All",
      "低波動": "Low vol", "中波動": "Mid vol", "高波動": "High vol", "上漲": "up", "下跌": "down", "・": " · ",
      "價差 x3（每邊 11 bp）": "Spread ×3 (11 bp per side)", "FAIL（揭露）": "FAIL (disclosed)"}


def tr(s):
    if s in TR:
        return TR[s]
    for a, b in TR.items():
        s = s.replace(a, b)
    return s


IMGS = {}


def img(name, w="100%"):
    p = FIG / name
    b = base64.b64encode(p.read_bytes()).decode()
    IMGS[f"data:image/png;base64,{b}"] = p.as_uri()
    return f'<img src="data:image/png;base64,{b}" style="width:{w}">'


pct = lambda x: f"{x * 100:.1f}%"  # noqa: E731
f2 = lambda x: f"{x:.2f}"  # noqa: E731
f3 = lambda x: f"{x:+.3f}"  # noqa: E731
ci = lambda d, a="lo", b="hi": f"[{d[a]:+.3f}, {d[b]:+.3f}]"  # noqa: E731
sci = lambda d: f"{d['sharpe']:.2f} [{d['sharpe_lo']:.2f}, {d['sharpe_hi']:.2f}]"  # noqa: E731
n = lambda k, default=TODO: N.get(k, default)  # noqa: E731

S, T, Pp = mc["summary"], bt["table"], mc["paired"]
yes = lambda b: "yes" if b else "no"  # noqa: E731
num = lambda x, fmt: "—" if x is None or x != x else format(x, fmt)  # noqa: E731
mtrl = (f"about {bt['min_track_record_years']:.1f} years" if bt['min_track_record_years'] != float('inf')
        else "not computable (net Sharpe ≤ 0: no track record, however long, can prove a positive return)")

# ---------- tables
PIT_EN = {
    "數值": ("Values", "All features available_at ≤ 00:00 UTC; only settled funding used; Ch.02 PITValidator leakage check",
           lambda note: "Funding knowledge delay {}–{} h, {} negative; control (tomorrow's return) caught = {}".format(
               *re.search(r"(\d+)–(\d+) 小時，負值 (\d+) 筆；.*=(\w+)", note).groups())),
    "股票池": ("Universe", "Eligibility uses only data before t; includes delisted coins",
            lambda note: "Listing age and 30-day turnover use only data before t; but the data contain surviving contracts only "
                         "(no LUNA, FTT, etc.), so returns are biased"),
    "代號": ("Symbols", "Contract renames, relistings (e.g. 1000SHIB)",
           lambda note: "All 19 names keep their original symbols, no 1000x or renames; symbol list checked one by one"),
    "日期": ("Dates", "PITValidator: monotonic dates, gaps > 5 days",
           lambda note: "Missing 1h bars across all names: {}; a name is not traded on a day with a missing bar".format(
               re.search(r"(\d+) 根", note).group(1))),
}
pit_t = ""
for r in csv.DictReader((OUT / "pit_table.csv").open(encoding="utf-8-sig")):
    lv, chk, note = PIT_EN[r["level"]]
    pit_t += f"<tr><td>{lv}</td><td>{chk}</td><td><b>{tr(r['result'])}</b></td><td>{note(r['note'])}</td></tr>"
leak_t = "".join(f"<tr><td>{r['feature']}</td><td>{r['max_abs_corr']:.3f}</td><td>{yes(r['flagged'])}</td></tr>"
                 for r in dc["leakage"])
FEAT_DESC = {
    "funding_z_30d": ("Signal", "Crowded longs pay funding → reversal", "30d / daily", "Own z-score → rank", "Crowding can persist for a long time in strong bull trends"),
    "funding_last": ("Signal", "Crowding at the latest settlement", "1 settlement", "Rank", "A single jump is noise"),
    "funding_streak": ("Signal", "Same-sign streak → crowding builds up", "30d", "Days → rank", "Count distorted when the settlement interval changes"),
    "premium_mean_1d": ("Signal", "Perp above spot → longs crowded", "1d", "Rank", "Noisy for illiquid coins"),
    "premium_chg_1d": ("Signal", "Change in crowding", "1d", "Difference → rank", "Jumps on event days"),
    "rev_1d": ("Signal", "Mean reversion after short-term over-reaction", "1d", "Rank", "News-driven one-way moves"),
    "mom_7d": ("Signal", "Medium-term continuation (counterweight to crowding)", "7d", "Vol-adjusted → rank", "Momentum crashes"),
    "vol_z_7d": ("Signal", "Abnormal volume → crowded positioning / churn", "7d vs 30d", "z-score → rank", "Listing or news days"),
    "rvol_7d": ("State", "Coin-level risk environment", "7d", "Rank", "Dominated by a single event"),
    "btc_rvol_tercile": ("State", "Reversal stronger or broken when the whole market is volatile", "30d", "Expanding-window tercile", "Thresholds must use past data only"),
    "funding_dispersion": ("State", "Market-wide crowding dispersion → amount of opportunity", "1d", "Level (log)", "Unstable with few coins"),
    "corr_btc_30d": ("State", "High co-movement with BTC → weaker hedge", "30d", "Rank", "Non-synchronous trading"),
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
    f"<td>{yes(d['same_sign_all_regimes'])}</td><td>{tr(d['event_alignment'])}</td></tr>" for d in tri["dag"])

mt = "".join(
    f"<tr><td>{NAME[k]}{' ★' if k == ch else ''}</td><td>{f3(S[k]['ic'])}</td><td>{ci(S[k])}</td><td>{S[k]['t']:.2f}</td>"
    f"<td>{S[k]['icir']:.2f}</td><td>{S[k]['pos_fold_share']:.0%}</td><td>{'no' if S[k]['lo'] <= 0 <= S[k]['hi'] else 'yes'}</td></tr>"
    for k in ["rule", "ridge", "lgbm"])
pt = "".join(f"<tr><td>{k.replace('lgbm', 'LightGBM').replace('ridge', 'Ridge').replace('rule', 'Rule').replace('-', ' minus ')}</td>"
             f"<td>{v['d_ic']:+.4f}</td><td>[{v['lo']:+.4f}, {v['hi']:+.4f}]</td>"
             f"<td>{'significant' if not (v['lo'] <= 0 <= v['hi']) else 'not significant'}</td></tr>" for k, v in Pp.items())
shap_sorted = sorted(mc["shap_mean_abs"].items(), key=lambda x: -x[1])
shap_t = "".join(f"<tr><td>{k}</td><td>{v * 1e4:.2f}</td><td>{mc['shap_direction'][k]:+.2f}</td>"
                 f"<td>{sum(1 for t in mc['shap_top_by_fold'] if t == k)}</td></tr>" for k, v in shap_sorted)
cs = mc["conformal_summary"]
low_cov = ", ".join(f"fold {c['fold']} ({c['model']} {pct(c['coverage'])})" for c in mc["conformal_low_folds"]) or "none"
alphas = sorted({f"{f['ridge_alpha']:g}" for f in mc["folds"]}, key=float)


def hcell(k):
    if not ho or k not in ho["table"]:
        return f"<td>{TODO}</td><td>{TODO}</td><td>{TODO}</td>" if k in ("rule", "ridge", "lgbm", "ew_long") else "<td>—</td><td>—</td><td>—</td>"
    h = ho["table"][k]
    return f"<td>{pct(h['total'])}</td><td>{f2(h['sharpe'])}</td><td>{pct(h['max_dd'])}</td>"


PNAME = {"rule": "Rule: short 3 most crowded, long 3 least crowded", "ridge": "Ridge long 3 / short 3", "lgbm": "LightGBM long 3 / short 3",
         f"{ch}_invvol": f"{NAME[ch]} + inverse-vol weights", f"{ch}_overlay": f"{NAME[ch]} + vol target and stop-loss ladder",
         "ew_long": "Passive: equal-weight long tradable coins", "btc_long": "BTC long (reference)"}
perf_t = "".join(
    f"<tr><td>{PNAME[k]}{' ★' if k == ch else ''}</td><td>{pct(T[k]['ann_ret'])}</td><td>{pct(T[k]['vol'])}</td>"
    f"<td>{sci(T[k])}</td><td>{pct(T[k]['max_dd'])}</td>"
    f"<td>{num(T[k].get('ann_turnover'), '.0f')}</td><td>{num(T[k].get('breakeven_bps'), '.1f')}</td>{hcell(k)}</tr>"
    for k in PNAME if k in T)
sweep_t = "".join(f"<tr><td>{int(r['cost_bps'])}</td><td>{f2(r['rule'])}</td><td>{f2(r['ridge'])}</td><td>{f2(r['lgbm'])}</td></tr>"
                  for r in bt["sweep"])
var_t = "".join(f"<tr><td>{tr(k)}</td><td>{pct(v[0])}</td><td>{pct(v[1])}</td></tr>" for k, v in rk["var_cvar_95"].items())
reg_t = "".join(f"<tr><td>{tr(r['regime'])}</td><td>{r['days']}</td><td>{f2(r['sharpe'])}</td><td>{pct(r['ann_ret'])}</td><td>{pct(r['max_dd'])}</td></tr>"
                for r in rk["regime_slices"])
st_t = "".join(f"<tr><td>{k}</td><td>{pct(v['total'])}</td><td>{pct(v['worst_day'])}</td><td>{pct(v['btc'])}</td></tr>"
               for k, v in rk["stress"].items() if "btc" in v)
sp3 = [(k, v) for k, v in rk["stress"].items() if "btc" not in v][0]
dd = rk["drawdown"]
ladder_t = ", ".join(f"{ {'warn': 'warn 5%', 'halve': 'halve 10%', 'stop': 'stop 15%', 'flat': 'flat 20%'}[k]}: {v} days"
                     f" (first {rk['ladder_first_breach'][k] or 'never triggered'})" for k, v in rk["ladder_days_breached"].items())
ledger = "".join(f"<tr><td>{r['run_id']}</td><td>{r['datetime'][:16]}</td><td>{r['trial_family']}</td><td>{r['trial']}</td>"
                 f"<td>{r['gate']}</td><td>{tr(r['decision'])}</td><td>{r['counts_as_trial']}</td><td>{r['n_configs']}</td></tr>" for r in rows)
fal = bt["falsified"]
hold_ic = (f"{f3(ho['ic'][ch]['ic'])} {ci(ho['ic'][ch])}" if ho else TODO)
hold_sr = (f"{sci(ho['table'][ch])}" if ho else TODO)
hold_mdd = pct(ho["table"][ch]["max_dd"]) if ho else TODO
hold_be = f"{ho['table'][ch]['breakeven_bps']:.1f} bp" if ho else TODO
hold_ov = f2(ho["table"][f"{ch}_overlay"]["sharpe"]) if ho else TODO
hold_fig = img("fig_holdout.png", "85%") if ho else ""
hold_line = (f"Sealed period {ho['window'][0]} to {ho['window'][1]} (opened at {ho['opened_at']}): "
             f"IC {hold_ic}, net Sharpe {hold_sr}; confirmatory test (net Sharpe &gt; 0 and IC lower bound &gt; 0) "
             f"{'<b>passed</b>' if ho['confirmatory_pass'] else '<b>failed</b>'}." if ho else
             f"The 2025 sealed period has not been opened yet; run <code>08_holdout.py --i-have-approval</code> once, with the owner's approval. {TODO}")
comp = bt["components"]
iv = bt["invvol_vs_equal"]
R = res
zone = tr(bt["breakeven_zone"])

html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Crowding Reversal Midterm Report</title>
<style>
body{{font-family:Calibri,Carlito,"Segoe UI",Arial,sans-serif;max-width:880px;margin:24px auto;color:#222;line-height:1.55;font-size:14px;padding:0 16px}}
h1{{font-size:26px;margin-bottom:4px}} h2{{color:#1f4e9c;border-bottom:3px solid #1f4e9c;padding-bottom:4px;margin-top:32px}}
h3{{color:#1f4e9c;font-size:16px}} .sub{{color:#666}} .todo{{color:#c0392b;font-weight:bold}}
table{{border-collapse:collapse;width:100%;margin:8px 0;font-size:12px}} th,td{{border:1px solid #c9cfd8;padding:4px 6px;text-align:left;vertical-align:top}}
th{{background:#e3e9f3}} .box{{background:#eef3fb;border-left:4px solid #1f4e9c;padding:10px 14px;margin:12px 0}}
.warn{{background:#fff7e8;border-left:4px solid #e0a020;padding:10px 14px;margin:12px 0}}
.fill{{background:#f2fbf2;border-left:4px solid #2e8b57;padding:10px 14px;margin:12px 0}}
code{{background:#f3f3f3;padding:0 3px}} img{{display:block;margin:8px auto}}
@media print{{h2{{page-break-after:avoid}} table,img{{page-break-inside:avoid}}}}
</style></head><body>
<h1>Crowding Reversal in Crypto Perpetual Futures</h1>
<div class="sub">Crypto Perps Crowding Reversal · ML4T Midterm Proposal (v1, with experimental results)<br>
Authors: {n('authors', '<span class="todo">[Member names / Student IDs]</span>')} · Course: Machine Learning for Algorithmic Trading ({n('instructor', '<span class="todo">[Instructor name]</span>')}) · Presentation date 2026-11-10</div>

<h2>0. One-page summary</h2>
<div class="box"><b>In one sentence:</b> every day at 00:00 UTC we use Binance perpetual funding rates and premiums to give 19 coins a "crowding score",
then at the 01:00 open we short the 3 most crowded and buy the 3 least crowded, holding for 24 hours; returns are net of (or credited with) the funding actually paid or received while holding, minus 7 bp cost per side.</div>
<table><tr><th>Stage</th><th>Metric</th><th>Validation 2021–2024</th><th>Holdout 2025</th><th>Benchmark</th></tr>
<tr><td>Signal</td><td>Daily IC [HAC 95% CI], ICIR, share of folds with positive IC</td><td>{f3(R['signal']['ic'])} {ci(R['signal'])}, {R['signal']['icir']:.2f}, {R['signal']['pos_fold_share']:.0%}</td><td>{hold_ic}</td><td>—</td></tr>
<tr><td>Portfolio</td><td>Gross Sharpe, MDD, annual turnover</td><td>{f2(R['portfolio']['gross_sharpe'])}, {pct(T[ch]['max_dd'])}, {R['portfolio']['ann_turnover']:.0f}×</td><td>{f2(ho['table'][ch]['gross_sharpe']) if ho else TODO}, {hold_mdd}</td><td>Equal-weight long Sharpe {f2(T['ew_long']['sharpe'])}</td></tr>
<tr><td>Costs</td><td>Net Sharpe at 7 bp [CI], breakeven (bp/side)</td><td>{sci(T[ch])}, {bt['breakeven_bps']:.1f} ({zone})</td><td>{hold_sr}, {hold_be}</td><td>—</td></tr>
<tr><td>Risk overlay</td><td>Net Sharpe and MDD with overlay</td><td>{f2(T[f'{ch}_overlay']['sharpe'])}, {pct(T[f'{ch}_overlay']['max_dd'])}</td><td>{hold_ov}</td><td>—</td></tr>
<tr><td>Inference</td><td>DSR (trials = N), minimum track record</td><td>{bt['dsr']['dsr']:.2f} (N = {bt['n_trials']}), {mtrl}</td><td>—</td><td>—</td></tr></table>
<div class="fill"><b>Bottom line:</b> {n('headline')}</div>
<p><b>Result pattern (Ch.20, five types):</b> {n('pattern', tr(R['pattern_validation']))}</p>

<h2>1. Research Framework (Ch.6)</h2>
<h3>1.1 Mechanism, source of edge, counterparty</h3>
<p><b>Mechanism:</b> perpetual futures use the funding rate to keep the price close to spot. When leveraged longs become too crowded, funding rates and premiums become abnormally high; longs must keep paying, and crowded positions are prone to liquidation cascades and reversals, so whoever takes the other side is compensated.</p>
<p><b>Source of edge:</b> "capital constraints and liquidity provision" in Table 6.1 of the textbook: the crowded side is limited by leverage and margin, and we provide the other side and collect the compensation (funding + reversal). <b>Counterparty:</b> leveraged trend-chasing longs who are willing to pay to keep their bullish positions.</p>
<p><b>Falsification conditions (fixed in advance; stop if either holds):</b> ① the 95% CI of the adopted model's daily IC in validation contains 0; ② net Sharpe ≤ 0 at 7 bp/side.
<br><b>Test results:</b> ① {'<b>holds</b>' if fal['ic_ci_contains_0'] else 'does not hold'} ({NAME[ch]} IC {ci(S[ch])}); ② {'<b>holds</b>' if fal['net_sharpe_le_0'] else 'does not hold'} (net Sharpe {f2(T[ch]['sharpe'])}).</p>
<h3>1.2 Trading setup, setup.yaml (v1, frozen 2026-10-26, before any data was downloaded)</h3>
<table><tr><th>Field</th><th>Content</th></tr>
<tr><td>Universe</td><td>The 19 Binance USDT perpetuals from the textbook case study; listed ≥ 60 days and 30-day average daily turnover ≥ 20M USDT (using data before t only)</td></tr>
<tr><td>Decision time</td><td>Signal computed daily at 00:00 UTC; filled at the open of the 01:00 UTC 1h bar; held for 24 hours</td></tr>
<tr><td>Information set</td><td>1h bars and premium index closed before 00:00; <b>settled</b> funding with funding_time ≤ 00:00; maximum look-back 30 days</td></tr>
<tr><td>Score to trades</td><td>Long the 3 highest scores, short the 3 lowest, equal weight (0.5/3 each); flat when fewer than 8 names are tradable or the stop-loss is triggered</td></tr>
<tr><td>Constraints</td><td>Net exposure 0, gross exposure 100%, single coin ≤ 20%, no leverage</td></tr>
<tr><td>Costs</td><td>5 bp fee + 2 bp half-spread = 7 bp per side; funding charged from actual settlement records; sweep 0–40 bp</td></tr>
<tr><td>Holdout</td><td>All of 2025 sealed; opened once only, after the spec freeze and with the owner's approval</td></tr>
<tr><td>Version</td><td>v1 (git {SETUP['git_commit_at_freeze']} at freeze); switching to long-only, changing rebalance frequency or adding new cost items → v2</td></tr></table>
<h3>1.3 Validation protocol (protocol.md)</h3>
<ul><li>Walk-forward: expanding training window (from 2020-01-01), validation 2021Q1–2024Q4 in 16 calendar-quarter folds, retrained each quarter; 1-day label, 1-day purge between training and validation; no embargo needed. {('Skipped folds (fewer than 120 tradable training days): ' + ', '.join(str(s['fold']) for s in mc['skipped_folds'])) if mc.get('skipped_folds') else 'All 16 folds are valid.'}</li>
<li>Tuning: the last 20% of each training window is an inner validation set (with the same purge). Model escalation: a more complex model is adopted only if the HAC CI lower bound of the paired ΔIC is &gt; 0.</li>
<li>Sealing: <code>src/config.research_only()</code> drops every row from 2025 on and asserts it; <code>build_panel.py</code> stores 2025 rows separately in <code>data/processed/sealed/</code>; <code>08_holdout.py</code> writes a lock file before reading, and refuses a second run.</li>
<li>Research ledger: every look at results is logged in <code>run_log.csv</code>; N for the DSR = sum of n_configs over counted rows = <b>{bt['n_trials']}</b>.</li></ul>
<div class="warn">What could break this: tuning after seeing the holdout, or missing ledger entries, would invalidate the conclusions; 2021–2024 covers only one crypto bull/bear cycle (2021 bull market, 2022 bear market with LUNA/FTX, 2023–24 recovery), so the variety of market environments is limited.</div>

<h2>2. Data Foundation (Ch.2–5)</h2>
<table><tr><th>Item</th><th>Content</th></tr>
<tr><td>Source</td><td>Binance USDT-M public data repository data.binance.vision (no API key): {dc['rows_hourly']:,} 1h bars, {dc['rows_premium']:,} 1h premium-index rows, {dc['rows_funding']:,} actual funding settlements (research period). Downloaded: {n('download_date')}, <code>data/download_binance.py</code></td></tr>
<tr><td>Timestamps</td><td>All UTC; bars are stamped by open time (the 00:00 bar covers 00:00–01:00); funding is stamped by settlement time. Crypto trades 24/7, there is no close</td></tr>
<tr><td>Settlement interval</td><td>Settlements not on an 8-hour interval: {json.dumps(dc['non_8h_settlements']) if dc['non_8h_settlements'] else 'none'}; holding-period funding always sums the actual records; settlements per holding day {json.dumps(dc['settlements_per_holding_day'])}</td></tr>
<tr><td>Corporate actions</td><td>N/A: crypto contracts have no splits or dividends</td></tr></table>
<h3>PIT checklist (instructor-specified Ch.02 PITValidator)</h3>
<table><tr><th>Level</th><th>Check</th><th>Result</th><th>Note</th></tr>{pit_t}</table>
<p>The Ch.02 <code>PITValidator.check_future_leakage</code> (threshold {dc['leak_threshold']}, copied from the notebook into <code>src/pit.py</code>) correlates each feature with the next-day traded return, coin by coin; the table shows the maximum |correlation| across the 19 coins.
<code>leaky_control</code> is tomorrow's return, inserted on purpose to confirm the checker really catches leakage:</p>
<table><tr><th>Feature</th><th>Max |corr|</th><th>Flagged</th></tr>{leak_t}</table>
{img("fig_knowledge_delay.png", "70%")}
<p><b>Quality report:</b> research-period panel {dc['panel_rows']:,} rows, {dc['symbols']} coins ({dc['panel_first']} to {dc['panel_last']}); duplicate timestamps {json.dumps(dc['duplicates'])}; OHLC logic errors {dc['ohlc_violations']}; non-positive prices {dc['non_positive_prices']};
missing 1h bars in total {sum(dc['missing_hourly_bars'].values())} (not filled; a coin with a missing execution bar is not traded that day); eligible but missing the 01:00 execution bar {dc['eligible_missing_exec_bar']} times.
Tradable coins per day {dc['tradable_min_max'][0]}–{dc['tradable_min_max'][1]}, averaging {dc['tradable_mean_2021_2024']:.1f} in 2021–2024; the first day with ≥ 8 tradable coins is {dc['first_tradable_day']}; {dc['days_fewer_than_8_tradable']} days flat because fewer than 8 were tradable.
First data point per coin: {', '.join(f'{k} {v}' for k, v in dc['first_bar'].items())}. Rebuild: <code>python data/build_panel.py</code>, panel hash {dc['panel_hash']}.</p>
{img("fig_tradable_count.png", "85%")}
<div class="warn">What could break this: survivorship bias (delisted contracts such as LUNA and FTT are missing) could make "short the most crowded" look either worse or better: if coins liquidated to zero were in the data, shorting them would have paid handsomely, so for the short leg the bias may actually be an <b>underestimate</b>, while for the long leg it is an overestimate; we cannot determine the net direction, only disclose it.</div>

<h2>3. Feature Engineering (Ch.7–10)</h2>
<h3>3.1 Label</h3>
<p><code>ret_long = log(px[d+1 01:00] / px[d 01:00]) − funding_hold</code>, where funding_hold = sum of funding actually settled in (d 01:00, d+1 01:00]. When funding &gt; 0 longs pay shorts, so it is subtracted for a long and added for a short.
The model target is the cross-sectionally demeaned value across the day's tradable coins. 1-day label with daily decisions, so <b>labels do not overlap and the effective sample equals the nominal sample</b>. The backtest uses the same 01:00 open price (simple-return version).</p>
<h3>3.2 Feature table (12 candidates, ranked daily across tradable coins to [−0.5, 0.5])</h3>
<table><tr><th>Feature</th><th>Role</th><th>Driving hypothesis</th><th>Look-back</th><th>Representation</th><th>Known failure mode</th></tr>{feat_t}</table>
<p>Filters: look-back ≤ 30 days, each feature has a mechanism, signals and states kept separate. The pre-written de-duplication rule (|ρ| &gt; 0.8 keeps only the first listed) removed: {', '.join(tri['dedup_dropped']) or 'none'}. The model actually uses {len(tri['model_features'])} inputs.</p>
<h3>3.3 Five triage gates (validation 2021–2024, {tri['n_val_days']} days)</h3>
<table><tr><th>Feature</th><th>Daily IC</th><th>HAC 95% CI</th><th>Same-sign folds</th><th>IC 3d/7d</th><th>Placebo 5d/21d</th><th>BH q</th><th>Gross spread bp/day</th><th>Gates 1–5</th><th>Verdict</th></tr>{tri_t}</table>
<p>Gates: 1 correctness (|IC| drops below half when shifted back 5 and 21 days); 2 relation (CI excludes 0); 3 shape (quintile mean returns monotonic); 4 feasibility (long 3 / short 3 gross spread &gt; 2 × round-trip cost × turnover); 5 multiple testing (BH q &lt; 0.05).
PROCEED {cnt['PROCEED']}, REVISE {cnt['REVISE']}, STOP {cnt['STOP']}. btc_rvol_tercile and funding_dispersion are market-wide state variables with the same value for every coin, so no cross-sectional IC is computed. <b>Verdicts are for reporting only and are not used to drop features</b> (model inputs are fixed in the setup to avoid selecting features on the validation period).</p>
{img("fig_triage_ic.png", "80%")}
<h3>3.4 DAG and four checks for the top three features</h3>
<p>Taking funding_z_30d as an example: confounders (to control) are BTC's move and the coin's own momentum; mediator (not controlled) is the change in open interest; collider (never controlled) is "whether there was a large liquidation that day".</p>
<table><tr><th>Feature</th><th>IC</th><th>Placebo 5d / 21d</th><th>IC after removing BTC beta</th><th>IC: low/mid/high BTC vol</th><th>Same sign in all regimes</th><th>Event alignment</th></tr>{dag_t}</table>
<p>{n('features_comment', '')}</p>
<div class="warn">What could break this: daily rankings of 19 coins are noisy; the funding features are highly correlated with each other, so what looks like "several pieces of evidence" may be just one.</div>

<h2>4. Model Development (Ch.11–15)</h2>
<table><tr><th>Tier</th><th>Daily IC</th><th>HAC 95% CI</th><th>t</th><th>ICIR (annualized)</th><th>Positive-IC folds</th><th>Signal?</th></tr>{mt}</table>
<table><tr><th>Paired comparison</th><th>ΔIC</th><th>HAC 95% CI</th><th>Conclusion</th></tr>{pt}</table>
<p><b>Adopted: {NAME[ch]}</b> (per protocol, a more complex model is adopted only if the lower bound of its ΔIC CI is &gt; 0).</p>
{img("fig_ic_by_fold.png", "100%")}
<p>Ridge α swept over 10<sup>−3</sup>–10<sup>4</sup> (8 values); folds selected {', '.join(alphas)}. LightGBM: L1 loss, max_depth 3, learning_rate 0.03, early stopping 50, a grid over {len(mc['folds'][0]['lgbm_params'])} parameters with 8 combinations (cap 30).</p>
<h3>SHAP (LightGBM, 16 folds pooled; descriptive, not causal)</h3>
<table><tr><th>Feature</th><th>Mean |SHAP| (×10⁻⁴)</th><th>Direction (corr. of feature value and SHAP)</th><th>Times most important in a fold</th></tr>{shap_t}</table>
{img("fig_shap.png", "75%")}
<p>{n('shap_comment')}</p>
<p><b>Conformal 90% intervals</b> (90th percentile of inner-validation residuals): Ridge mean coverage {pct(cs['ridge']['mean'])} (min {pct(cs['ridge']['min'])}), LightGBM {pct(cs['lgbm']['mean'])} (min {pct(cs['lgbm']['min'])}). Folds below 80%: {low_cov}.</p>
<div class="warn">What could break this: if validation and holdout disagree, first determine whether predictive power declined, whether the conversion to positions distorted it, or whether the market regime changed, rather than going back to tune parameters.</div>

<h2>5. Strategy Design (Ch.16–20)</h2>
<h3>5.1 Backtest protocol</h3>
<table><tr><th>Item</th><th>Setting</th></tr>
<tr><td>Signal timing</td><td>Computed at 00:00 UTC, filled at the 01:00 UTC open (1-hour delay, avoiding the ambiguous 00:00 settlement moment)</td></tr>
<tr><td>Rebalance and holding</td><td>Daily, held 24h = label period</td></tr><tr><td>Positions</td><td>Long 3 / short 3, equal weight, single coin ≤ 20%</td></tr>
<tr><td>Execution</td><td>01:00 open price; a coin with a missing bar is not traded that day</td></tr>
<tr><td>Constraints</td><td>Net exposure 0, gross exposure 1, checked daily</td></tr>
<tr><td>Costs</td><td>7 bp per side × turnover (including rebalancing back to target after 24h price drift) + actual funding</td></tr>
<tr><td>Engine</td><td>Without overlay, positions depend only on that day's scores → vectorized; overlays (vol target, stop-loss ladder) are path-dependent → day-by-day loop using only t−1 information</td></tr></table>
<h3>5.2 Performance (7 bp/side)</h3>
<table><tr><th rowspan=2>Strategy</th><th colspan=6>Validation {bt['window'][0]} to {bt['window'][1]}</th><th colspan=3>Sealed 2025</th></tr>
<tr><th>Ann. return</th><th>Vol</th><th>Net Sharpe [95% CI]</th><th>Max DD</th><th>Annual turnover</th><th>Breakeven bp</th><th>Total return</th><th>Sharpe</th><th>MDD</th></tr>{perf_t}</table>
{img("fig_equity.png", "95%")}
<p><b>Return attribution ({NAME[ch]}, annualized):</b> price {pct(comp['price_pnl_ann'])}, funding income {pct(comp['funding_pnl_ann'])}, costs −{pct(comp['cost_ann'])}.</p>
<h3>5.3 Cost sweep and breakeven</h3>
<table><tr><th>Cost per side (bp)</th><th>Rule</th><th>Ridge</th><th>LightGBM</th></tr>{sweep_t}</table>
{img("fig_cost_sweep.png", "100%")}
<p>Breakeven c* = gross return ÷ turnover = <b>{bt['breakeven_bps']:.1f} bp/side</b>, {bt['breakeven_bps'] / bt['cost_bps']:.1f}× the assumed cost, i.e. the <b>{zone}</b> zone; annual turnover {T[ch]['ann_turnover']:.0f}×, average holding about {T[ch]['avg_hold_days']:.1f} days.</p>
<p><b>Allocation comparison:</b> inverse-vol (20-day vol) net Sharpe {f2(T[f'{ch}_invvol']['sharpe'])} vs equal weight {f2(T[ch]['sharpe'])} (difference {iv['d_sharpe']:+.2f}); average HHI equal weight {iv['hhi_equal']:.3f}, inverse-vol {iv['hhi_invvol']:.3f}.</p>
<h3>5.4 Risk</h3>
<table><tr><th>Risk</th><th>Proxy</th><th>Control</th><th>Check frequency</th></tr>
<tr><td>Market</td><td>Beta to BTC</td><td>Equal long and short, net exposure 0</td><td>Daily</td></tr>
<tr><td>Factor</td><td>Exposure to momentum and volatility</td><td>mom_7d as a counterweight feature; SHAP checks</td><td>Quarterly retrain</td></tr>
<tr><td>Leverage</td><td>Gross exposure</td><td>≤ 100%, no leverage</td><td>Daily</td></tr>
<tr><td>Concentration</td><td>Single-coin weight, HHI</td><td>Single coin ≤ 20%</td><td>Daily</td></tr>
<tr><td>Liquidity</td><td>30-day turnover</td><td>Tradable only if ≥ 20M USDT; spread ×3 stress test</td><td>Daily</td></tr>
<tr><td>Model</td><td>Rolling IC</td><td>Stop-loss ladder, regime slices</td><td>Daily / quarterly</td></tr>
<tr><td>Operational</td><td>Missing data, API failures</td><td>No trade on missing bars; dashboard reads precomputed results only</td><td>Daily</td></tr></table>
<p><b>Tails:</b> daily 95% VaR / CVaR:</p><table><tr><th>BTC vol regime</th><th>VaR</th><th>CVaR</th></tr>{var_t}</table>
<p><b>Drawdown:</b> maximum {pct(dd['depth'])}, from {dd['peak']} to {dd['trough']} ({dd['duration_days']} days), recovery: {tr(dd['recovered'])}{f" ({dd['recovery_days']} days)" if dd['recovery_days'] is not None else ''}.
<b>Beta to BTC (HAC):</b> {rk['beta_hac']['beta']:+.3f} [{rk['beta_hac']['lo']:+.3f}, {rk['beta_hac']['hi']:+.3f}].</p>
<p><b>Stress tests:</b></p><table><tr><th>Event</th><th>Strategy that month</th><th>Worst day</th><th>BTC that month</th></tr>{st_t}</table>
<p>{tr(sp3[0])}: net Sharpe {f2(sp3[1]['sharpe'])}, annualized {pct(sp3[1]['ann_ret'])}.</p>
<p><b>Regime slices (Figure 4):</b></p><table><tr><th>Regime</th><th>Days</th><th>Net Sharpe</th><th>Annualized</th><th>MDD</th></tr>{reg_t}</table>
{img("fig_regimes.png", "85%")}
<p><b>Overlay:</b> vol target (20-day realized vol as of t−1, 20% annualized target) + stop-loss ladder (drawdown 5% warn → 10% halve → 15% stop → 20% flatten; judged on the base strategy's drawdown, so trading can resume after a stop).
With overlay net Sharpe {f2(T[f'{ch}_overlay']['sharpe'])}, MDD {pct(T[f'{ch}_overlay']['max_dd'])}; vol target only {f2(T[f'{ch}_voltarget_only']['sharpe'])}; no overlay {f2(T[ch]['sharpe'])}, MDD {pct(T[ch]['max_dd'])}.
Stop-loss ladder triggers: {ladder_t}.</p>
{img("fig_drawdown.png", "95%")}
<p>{hold_line}</p>{hold_fig}
<div class="warn">What could break this: in extreme markets spreads and slippage are far larger than 7 bp; in strong bull markets crowding can persist for weeks, so shorting the most crowded coins loses repeatedly. {n('strategy_comment', '')}</div>

<h2>6. Results, Diagnosis and Next Step</h2>
<ul><li><b>Result pattern:</b> {n('pattern', tr(R['pattern_validation']))}</li>
<li><b>Deflated Sharpe:</b> corrected with ledger N = {bt['n_trials']}: daily Sharpe {bt['dsr']['sr_daily']:.4f}, luck threshold {bt['dsr']['sr0_daily']:.4f}, DSR = <b>{bt['dsr']['dsr']:.2f}</b> (&lt; 0.95 means luck from many trials cannot be ruled out). Minimum track record length: {mtrl}.</li>
<li><b>Diagnosis:</b> {n('diagnosis')}</li>
<li><b>One concrete next step:</b> {n('next_step')}</li>
<li><b>Monitoring and deployment (final-project scope, designed now):</b> the dashboard's "Today's signal" page logs the ranking daily in shadow mode; pause when the rolling 90-day IC &lt; 0 and the equity drawdown &gt; 15%; compute PSI monthly for the 12 features (&gt; 0.25 → retrain); alert automatically when the funding settlement interval changes.</li></ul>

<h2>Appendix A: Research ledger (run_log.csv)</h2>
<p>Bug fixes do not count as trials. {len(rows)} rows in total; DSR trial count N = {bt['n_trials']}.</p>
<table><tr><th>run</th><th>Time</th><th>Family</th><th>Trial</th><th>Gate</th><th>Decision</th><th>Counted</th><th>Configs</th></tr>{ledger}</table>

<h2>Appendix B: How to reproduce (from the repo root)</h2>
<table><tr><th>Command</th><th>Output</th></tr>
<tr><td><code>python midterm_crowding_reversal/data/download_binance.py</code></td><td>data/crypto/market/*.parquet (Binance public data)</td></tr>
<tr><td><code>cd midterm_crowding_reversal && python run_all.py</code></td><td>Panel, PIT, triage, models, backtest, risk, summary (holdout excluded)</td></tr>
<tr><td><code>python 08_holdout.py --i-have-approval</code></td><td>Sealed period, run once only</td></tr>
<tr><td><code>python build_report.py</code> / <code>python figs_en.py && python build_report_en.py</code></td><td>This report (Chinese / English) as HTML, PDF and Word</td></tr>
<tr><td><code>streamlit run app/terminal.py</code></td><td>Interactive dashboard (EN / 中文)</td></tr></table>

<h2>Appendix C: Ten pre-submission questions</h2>
<table><tr><th>Question</th><th>Answer</th></tr>
<tr><td>Can you say when every feature becomes available?</td><td>Yes: hard check (assert) available_at ≤ 00:00 UTC + knowledge-delay chart</td></tr>
<tr><td>Does the coin universe use only information at t? Is delisting bias disclosed?</td><td>Yes / yes (universe level of the PIT table marked FAIL and disclosed)</td></tr>
<tr><td>Is the label price the same as the backtest fill price?</td><td>Yes: both are the 01:00 open</td></tr>
<tr><td>Are standardization and thresholds estimated on training data only?</td><td>Yes: features are same-day cross-sectional ranks; BTC vol terciles use an expanding window</td></tr>
<tr><td>Is purging applied in every fold?</td><td>Yes: 1 (calendar) day</td></tr>
<tr><td>Was the holdout touched only once, after the freeze?</td><td>{('Yes: ' + ho['opened_at']) if ho else 'Yes (not opened yet)'}</td></tr>
<tr><td>Does the ledger record every adjustment, and does the DSR use that count?</td><td>Yes: N = {bt['n_trials']}</td></tr>
<tr><td>Do costs include fees, spread and funding? Is there a sweep and a breakeven?</td><td>Yes</td></tr>
<tr><td>Do constraints and stop-losses use only t−1 information?</td><td>Yes: the daily loop reads only the previous day's equity and volatility</td></tr>
<tr><td>Can it be rebuilt from the repo root?</td><td>Yes: Appendix B</td></tr></table>
</body></html>"""

assert not re.search(r"[\u4e00-\u9fff]", re.sub(r"EN / 中文", "", re.sub(r"base64,[^\"]+", "", html))), \
    "untranslated Chinese left: " + ", ".join(sorted(set(re.findall(r"[^<>]{0,20}[\u4e00-\u9fff]+[^<>]{0,20}", html))))[:500]
(REP / "report_en.html").write_text(html, encoding="utf-8")
word_html = html
for k, v in IMGS.items():
    word_html = word_html.replace(k, v)
for a, b in [("100%", "640"), ("95%", "620"), ("90%", "600"), ("85%", "560"), ("80%", "520"), ("75%", "500"), ("70%", "460")]:
    word_html = word_html.replace(f'style="width:{a}"', f'width="{b}"')
(REP / "report_en_word.html").write_text(word_html, encoding="utf-8")

pdf = REP / "Crowding_Reversal_midterm_report_EN.pdf"
docx = REP / "Crowding_Reversal_midterm_report_EN.docx"
for exe in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", shutil.which("chromium") or ""]:
    if exe and Path(exe).exists():
        try:
            subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--user-data-dir={Path(tempfile.gettempdir()) / 'ml4t_pdf_profile'}",
                            f"--print-to-pdf={pdf}", (REP / "report_en.html").as_uri()],
                           check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        except subprocess.TimeoutExpired:  # chrome sometimes writes the PDF then lingers
            pass
        break

try:
    import win32com.client
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    doc = word.Documents.Open(str(REP / "report_en_word.html"))
    for shp in doc.InlineShapes:  # embed linked PNGs so the .docx stands alone
        if shp.LinkFormat is not None:
            shp.LinkFormat.SavePictureWithDocument = True
            shp.LinkFormat.BreakLink()
    doc.SaveAs2(str(docx), FileFormat=16)
    doc.Close(False)
    word.Quit()
except Exception as e:
    print("Word export skipped:", e)
print("wrote", REP)
