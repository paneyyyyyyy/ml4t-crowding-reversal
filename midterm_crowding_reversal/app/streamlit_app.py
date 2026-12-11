"""Crowding Lab: 7-page research dashboard. Reads only precomputed outputs/ (never trains,
never reads the sealed holdout rows), so demo numbers always match the report.

    streamlit run app/streamlit_app.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import OUT  # noqa: E402

st.set_page_config(page_title="Crowding Lab", layout="wide")


@st.cache_data
def load(name):
    return pd.read_parquet(OUT / f"{name}.parquet")


@st.cache_data
def J(name):
    p = OUT / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def sharpe(r):
    r = r.dropna()
    return r.mean() / r.std() * np.sqrt(365) if r.std() else np.nan


pages = ["① 策略卡", "② 資料健康", "③ 擁擠度熱力圖", "④ 模型階梯", "⑤ 回測實驗室", "⑥ 風險", "⑦ 今日訊號"]
page = st.sidebar.radio("頁面", pages)
st.sidebar.caption("前端只讀 outputs/ 預先算好的結果；不訓練模型、不讀封存資料。")
bt, mc, rk, res, ho = J("backtest"), J("model_comparison"), J("risk"), J("results"), J("holdout")

if page == pages[0]:
    st.title("加密永續合約擁擠度反轉")
    st.info("永續合約用資金費率讓價格貼近現貨。槓桿多單過度擁擠時，資金費率與溢價異常偏高，多方要持續付費、"
            "也容易被連環清算而反轉；站在另一邊的人可以拿到補償。")
    c1, c2 = st.columns(2)
    c1.subheader("setup.yaml（v1，回測前凍結）")
    c1.code((ROOT / "setup.yaml").read_text(encoding="utf-8"), language="yaml")
    c2.subheader("驗證協定")
    c2.markdown((ROOT / "protocol.md").read_text(encoding="utf-8"))
    if res:
        c2.metric("採用模型", res["chosen"]); c2.write(f"驗證期結論：**{res['pattern_validation']}**")

elif page == pages[1]:
    st.title("資料健康與 PIT 檢查")
    st.dataframe(pd.read_csv(OUT / "pit_table.csv"), use_container_width=True)
    c1, c2 = st.columns(2)
    c1.image(str(OUT / "fig_knowledge_delay.png")); c2.image(str(OUT / "fig_tradable_count.png"))
    st.subheader("Ch.02 PITValidator：每個特徵與次日報酬的最大相關（門檻 0.30；對照組必須被抓到）")
    st.dataframe(pd.read_csv(OUT / "pit_leakage_by_feature.csv"), use_container_width=True)

elif page == pages[2]:
    st.title("擁擠度熱力圖：幣種 × 日期的 funding_z_30d")
    h = load("heatmap")
    d0, d1 = h["date"].min().date(), h["date"].max().date()
    rng = st.slider("日期區間", min_value=d0, max_value=d1, value=(max(d0, d1 - pd.Timedelta(days=180)), d1))
    sub = h[(h["date"].dt.date >= rng[0]) & (h["date"].dt.date <= rng[1])]
    m = sub.pivot(index="symbol", columns="date", values="funding_z_30d")
    fig = px.imshow(m, color_continuous_scale="RdBu_r", zmin=-3, zmax=3, aspect="auto",
                    labels=dict(color="z 分數"))
    st.plotly_chart(fig, use_container_width=True)
    st.caption("紅＝多方越擠（做空候選）；藍＝空方越擠（做多候選）。")

elif page == pages[3]:
    st.title("模型階梯：規則 → Ridge → LightGBM")
    bf = pd.read_csv(OUT / "wf_ic_by_fold.csv")
    m = st.selectbox("模型", ["rule", "ridge", "lgbm"])
    fig = go.Figure(go.Bar(x=bf["val_start"], y=bf[f"{m}_ic"],
                           error_y=dict(type="data", symmetric=False, array=bf[f"{m}_hi"] - bf[f"{m}_ic"],
                                        arrayminus=bf[f"{m}_ic"] - bf[f"{m}_lo"])))
    fig.update_layout(yaxis_title="每日 IC 平均（HAC 95%）", xaxis_title="驗證 fold")
    st.plotly_chart(fig, use_container_width=True)
    s = pd.DataFrame(mc["summary"]).T[["ic", "lo", "hi", "icir", "pos_fold_share"]]
    st.dataframe(s.style.format("{:+.3f}"), use_container_width=True)
    st.dataframe(pd.DataFrame(mc["paired"]).T.style.format("{:+.4f}"), use_container_width=True)
    st.write(f"採用：**{mc['chosen']}**（較複雜的模型要在成對比較 CI 下界 > 0 才採用）")
    st.image(str(OUT / "fig_shap.png"))

elif page == pages[4]:
    st.title("回測實驗室")
    d = load("backtest_daily").set_index("date")
    ch = bt["chosen"]
    c1, c2, c3 = st.columns(3)
    cost = c1.slider("每邊成本（bp）", 0, 40, int(bt["cost_bps"]))
    alloc = c2.radio("配置", ["等權", "反波動"], horizontal=True)
    overlay = c3.checkbox("波動目標 overlay（20%）", value=False)
    key = ch if alloc == "等權" else f"{ch}_invvol"
    g, t = d[f"{key}_gross"], d[f"{key}_turnover"]
    if overlay:
        vol = (g - t * cost / 1e4).rolling(20, min_periods=10).std().shift(1) * np.sqrt(365)
        sc = (0.20 / vol).clip(upper=1).fillna(1)
        g, t = g * sc, t * sc + sc.diff().abs().fillna(0)
    net = g - t * cost / 1e4
    eq = (1 + net).cumprod()
    k = st.columns(4)
    k[0].metric("淨 Sharpe", f"{sharpe(net):.2f}")
    k[1].metric("損益兩平成本", f"{g.sum() / t.sum() * 1e4:.1f} bp")
    k[2].metric("最大回撤", f"{(eq / eq.cummax() - 1).min():.1%}")
    k[3].metric("年化換手", f"{t.mean() * 365:.0f}×")
    rule_net = d["rule_gross"] - d["rule_turnover"] * cost / 1e4
    plot = pd.DataFrame({"策略": eq, "規則基準": (1 + rule_net).cumprod(), "被動：等權做多": (1 + d["ew_long"]).cumprod()})
    st.plotly_chart(px.line(plot, log_y=True), use_container_width=True)
    if ho:
        st.info(f"封存期 2025（只開一次）：淨 Sharpe {ho['table'][ch]['sharpe']:.2f}，IC {ho['ic'][ch]['ic']:+.3f}")

elif page == pages[5]:
    st.title("風險")
    r = load("risk_daily").set_index("date")
    fig = go.Figure(go.Scatter(x=r.index, y=r["dd"], fill="tozeroy", name="回撤"))
    for v, lab in [(0.05, "警示"), (0.10, "減半"), (0.15, "停止"), (0.20, "平倉")]:
        fig.add_hline(y=-v, line_dash="dash", annotation_text=lab)
    st.plotly_chart(fig, use_container_width=True)
    c1, c2 = st.columns(2)
    c1.subheader("95% VaR / CVaR（每日）")
    c1.dataframe(pd.DataFrame(rk["var_cvar_95"], index=["VaR", "CVaR"]).T.style.format("{:.2%}"))
    c2.subheader("壓力測試")
    ev = c2.selectbox("事件", list(rk["stress"].keys()))
    c2.json(rk["stress"][ev])
    st.subheader("市場狀態切片")
    st.dataframe(pd.DataFrame(rk["regime_slices"]), use_container_width=True)
    st.write(f"BTC beta（HAC）：{rk['beta_hac']['beta']:+.3f} [{rk['beta_hac']['lo']:+.3f}, {rk['beta_hac']['hi']:+.3f}]")

elif page == pages[6]:
    st.title("今日訊號（shadow mode：只觀察、不下單）")
    if st.button("重新整理"):
        st.cache_data.clear()
    try:
        from app.live_signal import fetch_live, rank
        from src.config import RAW
        hist = pd.read_parquet(RAW["funding"]) if RAW["funding"].exists() else None
        live = rank(fetch_live(), hist)
        st.success(f"Binance 即時資料 {live['fetched_utc'].iloc[0]:%Y-%m-%d %H:%M} UTC")
    except Exception as e:  # classroom network down -> cached copy
        live = load("live_cache") if (OUT / "live_cache.parquet").exists() else pd.DataFrame()
        st.warning(f"網路不可用，顯示快取資料（{type(e).__name__}）")
    if len(live):
        show = [c for c in ["crowding_rank", "symbol", "lastFundingRate", "funding_z_est", "premium", "shadow_action", "next_funding"] if c in live]
        st.dataframe(live[show], use_container_width=True)
        st.caption("即時資金費是『預估值』，要到下次結算才確定；研究與回測只用已結算值。")
