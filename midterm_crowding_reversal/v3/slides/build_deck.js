// Final presentation (<= 12 slides, 10 minutes). Numbers come from deck_data.json (export_data.py).
// node build_deck.js <out.pptx>   (needs pptxgenjs; apply_theme.js from the pptx skill is optional)
const fs = require("fs");
const path = require("path");
const pptxgen = require(process.env.PPTXGENJS || "pptxgenjs");
const D = JSON.parse(fs.readFileSync(path.join(__dirname, "deck_data.json"), "utf8"));
const SCRIPT = JSON.parse(fs.readFileSync(path.join(__dirname, "script.json"), "utf8")); // speaker notes (en) + Chinese version (zh, used in the handout)
const OUT = process.argv[2] || path.join(__dirname, "..", "..", "..", "finaldocs", "Group7_ML4T_Final_Presentation.pptx");

const THEME = {
  name: "Group7 Crowding",
  headFontFace: "Calibri", bodyFontFace: "Calibri",
  colors: { dk1: "2B2622", lt1: "FFFFFF", dk2: "3F5B4A", lt2: "F7F1E6", accent1: "3F5B4A", accent2: "C77B5A",
            accent3: "7A5C48", accent4: "9FB3A4", accent5: "B9A48E", accent6: "A61C1C", hlink: "3F5B4A", folHlink: "7A5C48" },
};
const HEX = THEME.colors;
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Crowding reversal in crypto perpetuals: final";
pres.author = "Group 7";
const C = pres.SchemeColor;
const CREAM = "FFFCF6";

// ---------- formatting helpers
const s2 = (x) => (x == null || Number.isNaN(x) ? "—" : (x >= 0 ? "+" : "−") + Math.abs(x).toFixed(2));
const s3 = (x) => (x == null || Number.isNaN(x) ? "—" : (x >= 0 ? "+" : "−") + Math.abs(x).toFixed(3));
const pc = (x, d = 0) => (x >= 0 ? "+" : "−") + Math.abs(x * 100).toFixed(d) + "%";
const ci = (lo, hi, f = s3) => `[${f(lo)}, ${f(hi)}]`;
const P = D.perf, IC = D.ic, RK = D.risk;
const pv = P["v3|val"], ph = P["v3|holdout"];

// ---------- layouts
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: HEX.dk2 },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: 0.8, y: 1.3, w: 11.7, h: 0.4, fontSize: 14, bold: true, color: C.accent4, charSpacing: 2, margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.8, w: 11.7, h: 1.9, fontSize: 48, bold: true, color: C.background1, margin: 0, valign: "top", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.8, w: 11.0, h: 0.9, fontSize: 20, color: C.background2, margin: 0, valign: "top", align: "left" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: CREAM },
  margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.3, w: 12.1, h: 0.32, fontSize: 12, bold: true, color: C.accent2, charSpacing: 1, margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.62, w: 12.1, h: 0.75, fontSize: 30, bold: true, color: C.text2, margin: 0, valign: "top", align: "left" }, text: "" } },
    { text: { text: "Group 7 · ML4T final · Dec 2026", options: { x: 0.6, y: 7.05, w: 6, h: 0.3, fontSize: 10, color: C.accent3, margin: 0 } } },
  ],
  slideNumber: { x: 12.2, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.accent3, align: "right" },
});

function content(section, kicker, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(kicker, { placeholder: "kicker" });
  s.addText(title, { placeholder: "title" });
  return s;
}
let nObj = 0;
const nm = (p) => `${p}_${++nObj}`;
function card(s, x, y, w, h, fill = HEX.lt1) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: "E4DCCB", width: 0.75 }, objectName: nm("card") });
}
function stat(s, x, y, w, big, small, color = C.text2) {
  s.addText(big, { x, y, w, h: 0.75, fontSize: 36, bold: true, color, margin: 0, isTextBox: true, objectName: nm("stat") });
  s.addText(small, { x, y: y + 0.75, w, h: 0.9, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true, objectName: nm("statlbl") });
}
const AX = { catAxisLabelColor: "5A5048", valAxisLabelColor: "5A5048", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
             catAxisLabelFontSize: 11, valAxisLabelFontSize: 11, valGridLine: { color: "E4DCCB", size: 0.5 }, catGridLine: { style: "none" },
             legendFontFace: "+mn-lt", legendFontSize: 11, legendColor: "5A5048", dataLabelFontFace: "+mn-lt", dataLabelFontSize: 11, dataLabelColor: "2B2622",
             titleFontFace: "+mn-lt", titleFontSize: 13, titleColor: "3F5B4A" };
const TH = (t) => ({ text: t, options: { bold: true, fill: { color: "E8E0CF" }, color: "2B2622" } });

// ============ 1. Title
pres.addSection({ title: "Opening" });
{
  const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Opening" });
  s.addText("ML4T FINAL · 2026-12", { placeholder: "kicker" });
  s.addText("Crowding reversal in crypto perpetuals: one honest holdout", { placeholder: "title" });
  s.addText("We fixed costs and tested the teacher's five ideas. On a holdout run once, the signal was not confirmed: No-Go.", { placeholder: "body" });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.8, y: 5.05, w: 3.6, h: 0.75, rectRadius: 0.08, fill: { color: HEX.accent2 }, line: { type: "none" }, objectName: "verdict_pill" });
  s.addText("Verdict: No-Go · never resolves", { x: 0.8, y: 5.05, w: 3.6, h: 0.75, fontSize: 17, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "verdict_text" });
  s.addText("114AB8007 劉芷嬅 · 114AB8024 李宛樺 · 114AB8046 莊佩蓁 · 114AB8044 陳宜君 · 114012124 Hyung Yun Kim", { x: 0.8, y: 6.35, w: 11.7, h: 0.4, fontSize: 14, color: C.accent4, margin: 0, isTextBox: true, objectName: "team" });
  s.addNotes(SCRIPT.en[0]);
}

// ============ 2. What changed
pres.addSection({ title: "Changes and protocol" });
{
  const s = content("Changes and protocol", "SINCE MIDTERM", "Five suggestions from the teacher, five experiments");
  const B = D.B;
  const rows = [
    [TH("Teacher's suggestion"), TH("Experiment (2021–24 only)"), TH("Answer")],
    ["① Why 19 coins? Try fewer", "B2: all / ADV ≥ $100M / top-10 by volume", `Top-10, 2 per side: net Sharpe ${s2(B.B2_universe.top10.net_sharpe)} vs ${s2(B.B2_universe.u_all.net_sharpe)}`],
    ["② Volatile alts in the tails", "B2 volume filter, B4 inverse-vol, tiered costs", `Volume filter helps; inverse-vol ${s2(B.B4_weighting.inv_vol.net_sharpe)} vs equal ${s2(B.B4_weighting.equal.net_sharpe)}`],
    ["③ Long only or short only?", "B1: long-short / long / short / short + BTC·ETH hedge", `Long-short ${s2(B.B1_direction.LS.net_sharpe)}, long ${s2(B.B1_direction.LO.net_sharpe)}, short ${s2(B.B1_direction.SO.net_sharpe)}, hedged ${s2(B.B1_direction.SH.net_sharpe)}`],
    ["④ Hold for a week", "7-day label; B3: daily / weekly / weekly + band", `Daily ${s2(B.B3_holding.daily.net_sharpe)}, weekly ${s2(B.B3_holding.weekly.net_sharpe)}, band ${s2(B.B3_holding.band.net_sharpe)}`],
    ["⑤ Not only LightGBM: add LSTM", "A: rule → Ridge → LightGBM → LSTM × 1-day / 7-day", "At 7 days no ML model beats the rule; LSTM is weakest"],
  ];
  s.addTable(rows, { x: 0.6, y: 1.6, w: 12.1, colW: [3.2, 4.3, 4.6], fontSize: 14, color: "2B2622", border: { type: "solid", color: "D8CFBC", pt: 0.75 },
                     fill: { color: "FFFFFF" }, rowH: 0.62, valign: "middle", margin: 0.08, objectName: "changes_table" });
  s.addText("Final spec v3: score = −F7 (7-day mean funding) · top-10 coins · long 2 least crowded, short 2 most crowded · rebalance every Monday · equal weight",
            { x: 0.6, y: 5.85, w: 12.1, h: 0.75, fontSize: 15, bold: true, color: C.text2, fill: { color: "EFE9D7" }, margin: 0.15, valign: "middle", isTextBox: true, objectName: "spec_box" });
  s.addNotes(SCRIPT.en[1]);
}

// ============ 3. Protocol
{
  const s = content("Changes and protocol", "SETUP AND PROTOCOL", "Rules written first, holdout opened once");
  // data periods bar
  const segs = [["2020 train", 1.3, HEX.accent5], ["2021–24 validation: every choice", 5.0, HEX.dk2], ["2025–26/10 already seen", 3.3, "B7AFA3"], ["Holdout 11/02–12/06", 2.5, HEX.accent2]];
  let x = 0.6;
  segs.forEach(([t, w, c], i) => {
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.75, w, h: 0.7, fill: { color: c }, line: { color: CREAM, width: 2 }, objectName: `period_${i}` });
    s.addText(t, { x, y: 1.75, w, h: 0.7, fontSize: 14, bold: true, color: i === 2 ? C.text1 : C.background1, align: "center", valign: "middle", margin: 0.05, isTextBox: true, objectName: `period_t_${i}` });
    x += w;
  });
  s.addText("16 quarterly walk-forward folds · expanding window from 2020 · purge = label length + 1 day · nested tuning on the last 20% of each train window",
            { x: 0.6, y: 2.55, w: 12.1, h: 0.4, fontSize: 14, color: C.text1, margin: 0, isTextBox: true, objectName: "wf_note" });
  const steps = [["Pre-register", "protocol_v3.md\ncommit 53ac029"], ["Run A + B", "2021–24 only\n18 trials logged"], ["Freeze", "setup_v3.yaml\ntag v3-frozen"],
                 ["Download holdout", "only after\nthe freeze"], ["Run once", "lock file\nV3_HOLDOUT.lock"]];
  steps.forEach(([h, b], i) => {
    const cx = 0.6 + i * 2.5;
    card(s, cx, 3.3, 2.2, 2.0);
    s.addShape(pres.shapes.OVAL, { x: cx + 0.15, y: 3.45, w: 0.5, h: 0.5, fill: { color: HEX.dk2 }, line: { type: "none" }, objectName: `step_dot_${i}` });
    s.addText(String(i + 1), { x: cx + 0.15, y: 3.45, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: `step_n_${i}` });
    s.addText(h, { x: cx + 0.15, y: 4.05, w: 1.95, h: 0.4, fontSize: 16, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: `step_h_${i}` });
    s.addText(b, { x: cx + 0.15, y: 4.45, w: 1.95, h: 0.75, fontSize: 13, color: C.text1, margin: 0, valign: "top", isTextBox: true, objectName: `step_b_${i}` });
    if (i < 4) s.addText("›", { x: cx + 2.2, y: 4.0, w: 0.3, h: 0.5, fontSize: 24, color: C.accent2, align: "center", margin: 0, isTextBox: true, objectName: `arrow_${i}` });
  });
  s.addText("Disclosed: the first holdout attempt crashed while building the panel, before any statistic was computed. We fixed the bug and ran once. Holdout dates still need the teacher's approval.",
            { x: 0.6, y: 5.6, w: 12.1, h: 0.85, fontSize: 14, color: C.accent3, italic: true, margin: 0, valign: "top", isTextBox: true, objectName: "disclosure" });
  s.addNotes(SCRIPT.en[2]);
}

// ============ 4. Data and PIT
pres.addSection({ title: "Data, signal and portfolio" });
{
  const s = content("Data, signal and portfolio", "DATA · POINT IN TIME", "Every input was knowable at 00:00 UTC");
  const cards = [
    ["0", "feature rows whose latest input arrives after the decision time (42,550 rows)"],
    ["19", "Binance USDT-M perpetuals; hourly bars, premium index and actual funding settlements"],
    ["01:00", "UTC open for entry and exit, in both the label and the backtest (same fill rule)"],
  ];
  cards.forEach(([b, t], i) => { const x = 0.6 + i * 4.1; card(s, x, 1.65, 3.8, 1.9); stat(s, x + 0.25, 1.85, 3.3, b, t); });
  const rows = [
    [TH("Check"), TH("Result")],
    ["Volume filter and cost tier", "Use only the 30 days before the decision; ties broken by symbol"],
    ["Funding", "Settled values only, never the live estimate"],
    ["Raw data quality", "No duplicates or OHLC errors; days with a missing bar are not traded"],
    ["Survivorship", "Survivors only: LUNA and FTT were never in the data (results biased upward)"],
    ["Holdout funding Dec 1–7", "Taken from the public REST API (the archive is monthly)"],
  ];
  s.addTable(rows, { x: 0.6, y: 3.85, w: 12.1, colW: [3.6, 8.5], fontSize: 14, color: "2B2622", border: { type: "solid", color: "D8CFBC", pt: 0.75 },
                     fill: { color: "FFFFFF" }, rowH: 0.45, valign: "middle", margin: 0.08, objectName: "pit_table" });
  s.addNotes(SCRIPT.en[3]);
}

// ============ 5. Signal ladder
{
  const s = content("Data, signal and portfolio", "MODELS AND VALIDATION", "At 7 days, no ML model beats the simple funding rule");
  const order = ["rule", "ridge", "lgbm", "lstm"], lab = ["Rule −F7", "Ridge", "LightGBM", "LSTM"];
  s.addChart(pres.charts.BAR, [
    { name: "1-day label (daily IC)", labels: lab, values: order.map((m) => +D.A.h1[m].ic.toFixed(3)) },
    { name: "7-day label (Monday IC)", labels: lab, values: order.map((m) => +D.A.h7[m].ic.toFixed(3)) },
  ], { x: 0.6, y: 1.55, w: 7.4, h: 4.6, barDir: "col", barGapWidthPct: 60, chartColors: [HEX.accent5, HEX.dk2], showValue: true, dataLabelPosition: "outEnd",
       dataLabelFormatCode: "0.000", valAxisLabelFormatCode: "0.00", showLegend: true, legendPos: "b", showTitle: true,
       title: "Walk-forward IC, 2021–24 (16 folds)", ...AX, objectName: "ic_chart" });
  card(s, 8.3, 1.55, 4.4, 4.6);
  const t = [
    { text: "Escalation rule", options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
    { text: "Replace a model only if the IC gap's 95% CI is above 0.", options: { fontSize: 14, breakLine: true, paraSpaceAfter: 8 } },
    { text: "1-day: LightGBM wins", options: { bold: true, fontSize: 15, color: C.text2, breakLine: true } },
    { text: `IC ${s3(D.A.h1.lgbm.ic)}, but a daily book is killed by costs.`, options: { fontSize: 14, breakLine: true, paraSpaceAfter: 8 } },
    { text: "7-day: keep the rule", options: { bold: true, fontSize: 15, color: C.text2, breakLine: true } },
    { text: `Rule IC ${s3(D.A.h7.rule.ic)}; gaps to Ridge and LightGBM are noise (CI ±0.045).`, options: { fontSize: 14, breakLine: true, paraSpaceAfter: 8 } },
    { text: "LSTM is weakest", options: { bold: true, fontSize: 15, color: C.accent2, breakLine: true } },
    { text: `7-day IC ${s3(D.A.h7.lstm.ic)}; its CI contains 0. Too little data.`, options: { fontSize: 14, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Dropping 2 features", options: { bold: true, fontSize: 15, color: C.text2, breakLine: true } },
    { text: `Without mom_7d and vol_z_7d (midterm STOP), ${Object.values(D.ablation.results).filter((v) => v.d_lo < 0 && v.d_hi > 0).length} of 6 IC gaps have a CI containing 0 (post-holdout check).`, options: { fontSize: 14 } },
  ];
  s.addText(t, { x: 8.55, y: 1.75, w: 3.95, h: 4.25, color: C.text1, margin: 0, valign: "top", isTextBox: true, objectName: "ladder_text" });
  s.addNotes(SCRIPT.en[4]);
}

// ============ 6. Portfolio experiments
{
  const s = content("Data, signal and portfolio", "PORTFOLIO EXPERIMENTS B1–B4", "Fewer coins and weekly rebalancing win; daily trading loses");
  const lab = { LS: "Long-short", LO: "Long only", SO: "Short only", SH: "Short + hedge", u_all: "All coins", u100: "ADV ≥ $100M", top10: "Top-10",
                daily: "Daily", weekly: "Weekly", band: "Weekly + band", equal: "Equal", inv_vol: "Inverse vol" };
  const labels = [], vals = [], cols = [];
  for (const k of ["B1_direction", "B2_universe", "B3_holding", "B4_weighting"]) {
    for (const [c, m] of Object.entries(D.B[k])) {
      if (c === "_pick") continue;
      labels.push(`${k.slice(0, 2)} ${lab[c]}`); vals.push(+m.net_sharpe.toFixed(2)); cols.push(c === D.B[k]._pick ? HEX.accent2 : HEX.accent4);
    }
  }
  s.addChart(pres.charts.BAR, [{ name: "Net Sharpe 2021–24", labels, values: vals }], {
    x: 0.6, y: 1.55, w: 8.6, h: 4.9, barDir: "col", chartColors: cols, showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00",
    valAxisLabelFormatCode: "0.0", showLegend: false, showTitle: true, title: "Net Sharpe after tiered costs, 2021–24 (picked step by step, orange = chosen)",
    catAxisLabelRotate: 45, ...AX, objectName: "b_chart" });
  card(s, 9.5, 1.55, 3.2, 4.9);
  s.addText([
    { text: "Selection rule", options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
    { text: "Highest net Sharpe among candidates positive in both 2021–22 and 2023–24.", options: { fontSize: 14, breakLine: true, paraSpaceAfter: 10 } },
    { text: "Daily trading", options: { bold: true, fontSize: 15, color: C.accent2, breakLine: true } },
    { text: `Turnover ${D.B.B3_holding.daily.ann_turnover.toFixed(0)}× a year; net ${s2(D.B.B3_holding.daily.net_sharpe)}.`, options: { fontSize: 14, breakLine: true, paraSpaceAfter: 10 } },
    { text: "Short only", options: { bold: true, fontSize: 15, color: C.accent2, breakLine: true } },
    { text: `Lost in the 2023–24 alt rally (${s2(D.B.B1_direction.SO.h2_sharpe)}).`, options: { fontSize: 14 } },
  ], { x: 9.7, y: 1.75, w: 2.85, h: 4.5, color: C.text1, margin: 0, valign: "top", isTextBox: true, objectName: "b_text" });
  s.addNotes(SCRIPT.en[5]);
}

// ============ 7. Costs solved
{
  const s = content("Data, signal and portfolio", "BACKTEST AND COSTS", "Costs are no longer the bottleneck");
  const st = [["387× → " + pv.ann_turnover.toFixed(0) + "×", "annual turnover, midterm v1 → final v3"],
              ["3.5 → " + pv.breakeven_bps.toFixed(0) + " bp", "break-even cost per side (we pay about " + pv.avg_cost_bps.toFixed(1) + " bp)"],
              ["−0.27 → " + s2(pv.net_sharpe), "validation net Sharpe after costs, 2021–24"]];
  st.forEach(([b, t], i) => { const y = 1.6 + i * 1.65; card(s, 0.6, y, 4.6, 1.45); stat(s, 0.85, y + 0.12, 4.2, b, t); });
  const mult = ["0", "0.5", "1", "1.5", "2", "3", "4"];
  const ser = [["Validation 2021–24", "val"], ["2025 (seen)", "y2025"], ["2026/01–10 (seen)", "y2026"], ["Holdout", "holdout"]]
    .map(([n, k]) => ({ name: n, labels: mult.map((m) => m + "×"), values: mult.map((m) => +D.cost[`v3|${k}`][m].toFixed(2)) }));
  s.addChart(pres.charts.LINE, ser, { x: 5.5, y: 1.6, w: 7.2, h: 4.75, chartColors: [HEX.dk2, HEX.accent5, HEX.accent4, HEX.accent2], lineSize: 2.5, lineDataSymbol: "circle",
    lineDataSymbolSize: 6, showLegend: true, legendPos: "b", showTitle: true, title: "Net Sharpe as costs rise (multiple of the tiered cost)",
    valAxisLabelFormatCode: "0.0", catAxisTitle: "Cost multiple", showCatAxisTitle: true, catAxisTitleFontSize: 11, catAxisTitleColor: "5A5048", ...AX, objectName: "cost_chart" });
  s.addNotes(SCRIPT.en[6]);
}

// ============ 8. Risk
{
  const s = content("Data, signal and portfolio", "RISK ON STRATEGY RETURNS", "Market-neutral, but weekly holding has a tail risk");
  const rows = [[TH("2021–24, daily net returns"), TH("Net Sharpe"), TH("Max DD"), TH("VaR95 / ES95 (day)"), TH("Worst week"), TH("Beta to BTC")]];
  for (const [k, n] of [["v3", "v3 strategy"], ["ew", "Equal-weight long"], ["btc", "BTC buy and hold"]]) {
    const p = P[`${k}|val`], r = RK[`${k}|val`];
    rows.push([n, s2(p.net_sharpe), pc(p.max_dd), `${(r.var95 * 100).toFixed(1)}% / ${(r.es95 * 100).toFixed(1)}%`, pc(r.worst_week), s2(r.beta_beta)]);
  }
  s.addTable(rows, { x: 0.6, y: 1.6, w: 12.1, colW: [3.3, 1.6, 1.6, 2.3, 1.6, 1.7], fontSize: 14, color: "2B2622", border: { type: "solid", color: "D8CFBC", pt: 0.75 },
                     fill: { color: "FFFFFF" }, rowH: 0.48, valign: "middle", margin: 0.08, objectName: "risk_table" });
  const ov = D.overlay["v3|val"];
  card(s, 0.6, 3.85, 5.9, 2.2);
  stat(s, 0.85, 4.0, 5.4, `${pc(pv.max_dd)} → ${pc(ov.max_dd)}`, `max drawdown with the risk overlay (20% vol target and a −10%/−15% stop ladder); net Sharpe drops to ${s2(ov.net_sharpe)}, so we report it and do not deploy it.`);
  card(s, 6.8, 3.85, 5.9, 2.2, "F6E7DF");
  stat(s, 7.05, 4.0, 5.4, "−82% in 2 weeks", "The ML challenger was short DOGE in April 2021 (+22%, +70%, +60% in three days). With no intra-week stop, a losing short grows to 3× the book.", C.accent6);
  s.addNotes(SCRIPT.en[7]);
}

// ============ 9. Headline table
pres.addSection({ title: "Holdout and diagnosis" });
{
  const s = content("Holdout and diagnosis", "HOLDOUT 2026-11-02 → 12-06 · RUN ONCE", "Positive P&L, but the signal is not confirmed");
  const cols = ["v3|val", "v3|holdout", "ml|holdout", "ew|holdout", "btc|holdout"];
  const icf = (k) => (IC[k] ? `${s3(IC[k].ic)} ${ci(IC[k].lo, IC[k].hi)}` : "—");
  const sec = (t) => [{ text: t, options: { bold: true, color: "3F5B4A", fill: { color: "EFE9D7" }, colspan: 6 } }];
  const rows = [
    [TH(""), TH("Validation v3"), TH("Holdout v3 (= rule)"), TH("Holdout ML (LightGBM)"), TH("Equal-weight long"), TH("BTC hold")],
    sec("Signal"),
    ["Monday IC [95% CI]", ...cols.map(icf)],
    sec("Portfolio and costs"),
    ["Gross / net Sharpe", ...cols.map((k) => `${s2(P[k].gross_sharpe)} / ${s2(P[k].net_sharpe)}`)],
    ["Net return · max DD", ...cols.map((k) => `${pc(P[k].total_net, 1)} · ${pc(P[k].max_dd, 1)}`)],
    ["Turnover · break-even", ...cols.map((k) => `${P[k].ann_turnover.toFixed(0)}× · ${P[k].breakeven_bps > 0 ? P[k].breakeven_bps.toFixed(0) + " bp" : "none"}`)],
    sec("Risk overlay and inference"),
    ["Overlay net Sharpe", ...cols.map((k) => (D.overlay[k] ? s2(D.overlay[k].net_sharpe) : "—"))],
    [`Deflated Sharpe (${D.n_trials.ledger} trials)`, ...cols.map((k) => (D.dsr[k + "|ledger"] ? D.dsr[k + "|ledger"].dsr.toFixed(2) : "—"))],
  ];
  s.addTable(rows, { x: 0.6, y: 1.55, w: 12.1, colW: [2.75, 2.0, 2.0, 2.0, 1.75, 1.6], fontSize: 13, color: "2B2622", border: { type: "solid", color: "D8CFBC", pt: 0.75 },
                     fill: { color: "FFFFFF" }, rowH: 0.42, valign: "middle", margin: 0.06, objectName: "headline_table" });
  s.addText(`The holdout has 5 weeks and 5 rebalances: the Sharpe CI is about ±10 (v3 ${ci(ph.net_lo, ph.net_hi, s2)}), so read these numbers as description, not proof. DSR: ${D.ablation.dsr_after.dsr.toFixed(2)} with ${D.ablation.dsr_after.n_trials} trials after a later feature check; ${D.dsr_group.val.group.dsr.toFixed(2)} with ${D.dsr_group.counts.group} incl. a teammate's parallel version.`,
            { x: 0.6, y: 6.25, w: 12.1, h: 0.55, fontSize: 13, italic: true, color: C.accent3, margin: 0, isTextBox: true, objectName: "headline_note" });
  s.addNotes(SCRIPT.en[8]);
}

// ============ 10. Equity
{
  const s = content("Holdout and diagnosis", "EQUITY CURVES NET OF COSTS", "Steady in validation, smaller since 2025, flat in the crash");
  const n = D.eq_dates.length;
  const lbl = D.eq_dates.map((d) => d.slice(0, 7));
  const series = [["v3 (rule −F7)", "v3"], ["ML challenger", "ml"], ["Equal-weight long", "ew"], ["BTC hold", "btc"]]
    .map(([nmx, k]) => ({ name: nmx, labels: lbl, values: D.eq[k] }));
  s.addChart(pres.charts.LINE, series, { x: 0.6, y: 1.55, w: 7.9, h: 4.9, chartColors: [HEX.dk2, HEX.accent2, "8C8C8C", HEX.accent5], lineSize: 2, lineDataSymbol: "none",
    valAxisLogScaleBase: 10, valAxisLabelFormatCode: "0.0", valAxisMinVal: 0.01, valAxisMaxVal: 100, catAxisMajorTickMark: "none", catAxisCrossesAt: "autoZero", catAxisLabelFrequency: 52, showLegend: true, legendPos: "b", showTitle: true,
    title: "Weekly equity, log scale, 2021-01 → 2026-12 (holdout = last 5 points)", ...AX, objectName: "eq_chart" });
  const hs = [["v3", "v3"], ["ML", "ml"], ["Equal-weight", "ew"], ["BTC", "btc"]].map(([nmx, k]) => ({ name: nmx, labels: D.hold_dates, values: D.hold[k] }));
  s.addChart(pres.charts.LINE, hs, { x: 8.7, y: 1.55, w: 4.0, h: 4.9, chartColors: [HEX.dk2, HEX.accent2, "8C8C8C", HEX.accent5], lineSize: 2, lineDataSymbol: "none",
    valAxisLabelFormatCode: "0.00", valAxisMinVal: 0.5, catAxisLabelFrequency: 7, showLegend: false, showTitle: true, title: "Holdout only, daily", ...AX, objectName: "hold_chart" });
  s.addNotes(SCRIPT.en[9]);
}

// ============ 11. Diagnosis
{
  const s = content("Holdout and diagnosis", "DIAGNOSIS", "Value was lost at the signal; the hedge structure saved the P&L");
  const steps = [
    ["Signal", "lost", `IC ${s3(IC["v3|val"].ic)} → ${s3(IC["v3|holdout"].ic)}; positive in only 2 of 5 weeks`, HEX.accent6],
    ["Portfolio", "gained", `Short leg ${pc(ph.ann_short / 52, 1)}/week; long leg ${pc(ph.ann_long / 52, 1)}/week`, HEX.dk2],
    ["Costs", "fine", `Gross ${s2(ph.gross_sharpe)} → net ${s2(ph.net_sharpe)}; break-even ${ph.breakeven_bps.toFixed(0)} bp`, HEX.dk2],
    ["Inference", "fails", `DSR ${D.dsr["v3|val|ledger"].dsr.toFixed(2)} (${D.n_trials.ledger} trials) → ${D.ablation.dsr_after.dsr.toFixed(2)} (${D.ablation.dsr_after.n_trials}); MinTRL ${D.min_trl.toFixed(1)} years`, HEX.accent6],
  ];
  steps.forEach(([h, tag, b, c], i) => {
    const x = 0.6 + i * 3.08;
    card(s, x, 1.6, 2.85, 2.25);
    s.addText(h, { x: x + 0.2, y: 1.75, w: 1.6, h: 0.45, fontSize: 18, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: `diag_h_${i}` });
    s.addText(tag, { x: x + 1.75, y: 1.78, w: 0.9, h: 0.38, fontSize: 13, bold: true, color: C.background1, fill: { color: c }, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: `diag_tag_${i}` });
    s.addText(b, { x: x + 0.2, y: 2.3, w: 2.45, h: 1.45, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true, objectName: `diag_b_${i}` });
  });
  const per = [["Validation", "val"], ["2025", "y2025"], ["2026/1–10", "y2026"], ["Holdout", "holdout"]];
  s.addChart(pres.charts.BAR, [
    { name: "Long leg", labels: per.map((p) => p[0]), values: per.map(([, k]) => +(P[`v3|${k}`].ann_long / 52 * 100).toFixed(1)) },
    { name: "Short leg", labels: per.map((p) => p[0]), values: per.map(([, k]) => +(P[`v3|${k}`].ann_short / 52 * 100).toFixed(1)) },
  ], { x: 0.6, y: 4.05, w: 7.2, h: 2.75, barDir: "col", chartColors: [HEX.accent5, HEX.dk2], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
       valAxisLabelFormatCode: "0", showLegend: true, legendPos: "r", showTitle: true, title: "Average weekly contribution (%): the earning leg flipped after 2024", ...AX, objectName: "legs_chart" });
  card(s, 8.1, 4.05, 4.6, 2.2, "F6E7DF");
  s.addText([
    { text: "Pre-registered Go rule: 1 of 3 passed", options: { bold: true, fontSize: 15, color: C.text2, breakLine: true, paraSpaceAfter: 6 } },
    { text: `✗  Holdout IC CI above 0 ${ci(IC["v3|holdout"].lo, IC["v3|holdout"].hi)}`, options: { fontSize: 14, breakLine: true } },
    { text: `✓  Holdout net Sharpe > 0 (${s2(ph.net_sharpe)})`, options: { fontSize: 14, breakLine: true } },
    { text: `✗  Validation DSR > 0.5 (${D.dsr["v3|val|ledger"].dsr.toFixed(2)})`, options: { fontSize: 14, breakLine: true, paraSpaceAfter: 6 } },
    { text: "No-Go · outcome: never resolves", options: { bold: true, fontSize: 15, color: C.accent6 } },
  ], { x: 8.35, y: 4.2, w: 4.2, h: 2.5, color: C.text1, margin: 0, valign: "top", isTextBox: true, objectName: "go_text" });
  s.addNotes(SCRIPT.en[10]);
}

// ============ 12. Conclusion
{
  const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Holdout and diagnosis" });
  s.addText("CONCLUSION AND ONE NEXT STEP", { placeholder: "kicker" });
  s.addText("Costs fixed, signal unconfirmed", { placeholder: "title" });
  const pts = [
    ["What we learned", "Weekly holding and top-10 coins fixed costs (break-even 115 bp). At 7 days the funding rule matches every ML model; LSTM is weakest."],
    ["What the holdout says", "5 weeks: net Sharpe +1.77 while BTC fell 41%, but IC ≈ 0. No-Go; the outcome is \"never resolves\"."],
    ["One next step", "Keep v3 frozen and paper-trade it for 26 more weeks (to 2027-06-06). Evaluate once, with long and short legs reported separately."],
  ];
  pts.forEach(([h, b], i) => {
    const x = 0.8 + i * 3.95;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 3.6, w: 3.7, h: 2.4, rectRadius: 0.08, fill: { color: i === 2 ? HEX.accent2 : "4E6B59" }, line: { type: "none" }, objectName: `concl_card_${i}` });
    s.addText(h, { x: x + 0.25, y: 3.8, w: 3.2, h: 0.5, fontSize: 18, bold: true, color: C.background1, margin: 0, isTextBox: true, objectName: `concl_h_${i}` });
    s.addText(b, { x: x + 0.25, y: 4.35, w: 3.2, h: 2.0, fontSize: 15, color: C.background1, margin: 0, valign: "top", isTextBox: true, objectName: `concl_b_${i}` });
  });
  s.addNotes(SCRIPT.en[11]);
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  if (process.env.APPLY_THEME) {
    const { applyTheme } = require(process.env.APPLY_THEME);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT);
})();
