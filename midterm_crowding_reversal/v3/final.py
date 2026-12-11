"""v3 final end-to-end run (protocol_v3.md section 6). Opens the holdout ONCE.

    python midterm_crowding_reversal/v3/final.py

1. refuses if v3/outputs/V3_HOLDOUT.lock exists or setup_v3.yaml is not frozen and committed
2. writes the lock, rebuilds the daily panel 2020-01 .. 2026-12-07 from the three raw sources
3. walk-forward predictions for the frozen horizon: 16 validation folds, the seen 2025-2026/10 folds, the holdout fold
4. frozen strategy, non-ML rule baseline, ML challenger and passive benchmarks on every period
5. headline table, cost sweep, risk, Deflated Sharpe, attribution, figures -> v3/outputs/final/
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

HERE = lib.HERE
# V3_DRYRUN=1: exercise every code path on already-seen data (fake "holdout" 2026-10-05..10-25), no lock, no ledger
DRY = bool(os.environ.get("V3_DRYRUN"))
if DRY:
    lib.HOLD0, lib.HOLD1 = pd.Timestamp("2026-10-05", tz="UTC"), pd.Timestamp("2026-10-25", tz="UTC")
FOUT = lib.OUT / ("dryrun" if DRY else "final")
FOUT.mkdir(parents=True, exist_ok=True)
LOCK = lib.OUT / "V3_HOLDOUT.lock"
SETUP_PATH = HERE / "setup_v3.yaml"
T = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731
PERIODS = {"val": (lib.VAL0, lib.VAL1), "y2025": (T("2025-01-01"), T("2025-12-31")),
           "y2026": (T("2026-01-01"), T("2026-10-04") if DRY else T("2026-10-31")), "holdout": (lib.HOLD0, lib.HOLD1)}


def guard() -> dict:
    if DRY:
        return yaml.safe_load(SETUP_PATH.read_text(encoding="utf-8"))
    if LOCK.exists():
        raise SystemExit(f"v3 holdout already opened at {LOCK.read_text()}; refusing a second look.")
    setup = yaml.safe_load(SETUP_PATH.read_text(encoding="utf-8"))
    assert setup.get("frozen_at"), "setup_v3.yaml not frozen"
    dirty = subprocess.run(["git", "status", "--porcelain", "--", str(HERE)], capture_output=True, text=True,
                           cwd=HERE).stdout
    dirty = [l for l in dirty.splitlines() if "outputs/" not in l and "data_holdout/" not in l]
    assert not dirty, f"uncommitted changes in v3/: {dirty}"
    return setup


def build_full_panel() -> pd.DataFrame:
    sys.path.insert(0, str(lib.ROOT))
    from data import build_panel as bp
    old = bp.load_raw()
    files = ["perps_1h.parquet", "premium_index_1h.parquet", "funding_rate.parquet"]
    merged = []
    for o, f in zip(old, files):
        o = o.assign(timestamp=o["timestamp"].astype("datetime64[ns, UTC]"))
        parts = [o]
        srcs = [lib.ROOT / "v2" / "data_2026" / "raw" / f] + ([] if DRY else [HERE / "data_holdout" / "raw" / f])
        for src in srcs:
            d = pd.read_parquet(src)
            d["timestamp"] = pd.to_datetime(d["timestamp"], utc=True).astype("datetime64[ns, UTC]")
            prev = max(x["timestamp"].max() for x in parts)
            parts.append(d[d["timestamp"] > prev])
        assert all(str(x["timestamp"].dtype) == "datetime64[ns, UTC]" for x in parts)
        merged.append(pd.concat(parts, ignore_index=True).sort_values(["symbol", "timestamp"]).reset_index(drop=True))
    bp.load_raw = lambda: merged
    panel = bp.build()
    return panel[panel["date"] <= lib.HOLD1 + pd.Timedelta(days=1)]


def all_folds() -> list:
    fl = lib.folds()
    fl += lib.folds("2025-01-01", "2026-09-30")
    fl += ([] if DRY else [("2026-10", T("2026-10-01"), T("2026-10-31"))]) + [("HOLDOUT", lib.HOLD0, lib.HOLD1)]
    return fl


def ic_block(d: pd.DataFrame, score: str, h: int, d0, d1) -> dict:
    x = d[(d["date"] >= d0) & (d["date"] <= d1)]
    y = f"y{h}"
    main = lib.ic_series(x, score, y, mondays=(h == 7))
    s = lib.nw(main)
    out = dict(ic=s["mean"], lo=s["lo"], hi=s["hi"], n=s["n"], hit=float((main > 0).mean()) if len(main) else np.nan)
    if h == 7:
        daily = lib.ic_series(x, score, y)
        s2 = lib.nw(daily, lags=7)
        out.update(ic_daily_overlap=s2["mean"], lo_daily_overlap=s2["lo"], hi_daily_overlap=s2["hi"], n_daily=s2["n"])
    return out


def risk_block(bt: pd.DataFrame, p: pd.DataFrame) -> dict:
    r = bt["net"]
    eq = (1 + r).cumprod()
    wk = (1 + r).groupby(pd.Grouper(freq="W-SUN")).prod() - 1
    return dict(var95=float(-r.quantile(0.05)), es95=float(-r[r <= r.quantile(0.05)].mean()),
                worst_day=float(r.min()), worst_week=float(wk.min()), skew=float(r.skew()), kurt=float(r.kurt()),
                time_under_water=float((eq < eq.cummax()).mean()), **{f"beta_{k}": v for k, v in lib.beta_to_btc(r, p).items()})


def main():
    setup = guard()
    if not DRY:
        LOCK.write_text(pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), encoding="utf-8")
    print("lock written; building panel", flush=True)
    panel = build_full_panel()
    p = lib.prepare(panel)
    h = int(setup["signal"]["label_days"])
    dep, ml = setup["signal"]["model"], setup["signal"]["ml_challenger"]
    cfg = {k: setup["portfolio"][k] for k in ["direction", "universe", "holding", "weighting"]}
    print("panel", p["date"].min().date(), p["date"].max().date(), "h", h, dep, ml, cfg, flush=True)

    X, _ = lib.build_sequences(p)
    models = tuple(m for m in ["ridge", "lgbm", "lstm"])
    pred, info, last = lib.walk_forward(p, h, all_folds(), models=models, X_seq=X, keep_models=True)
    pred.to_parquet(FOUT / f"pred_h{h}_all.parquet", index=False)
    lib.jdump(info, FOUT / "fold_info.json")
    pi = pred.set_index(["date", "symbol"])
    p = p.set_index(["date", "symbol"])
    for m in ["rule", "ridge", "lgbm", "lstm"]:
        p[f"sc_{m}"] = pi[m].reindex(p.index) if m != "rule" else p["rule"]
    p = p.reset_index()
    # the rule needs no fitting: it is defined on every row; models only on fold rows (U_ALL)
    strategies = {"v3": f"sc_{dep}", "rule": "sc_rule"}
    if ml != dep:
        strategies["ml"] = f"sc_{ml}"
    res = dict(setup=setup, lock="DRYRUN" if DRY else LOCK.read_text(), periods={k: [str(a.date()), str(b.date())] for k, (a, b) in PERIODS.items()},
               ic={}, perf={}, risk={}, cost_sweep={}, overlay={}, by_year={}, legs={})
    bts = {}
    for per, (d0, d1) in PERIODS.items():
        for nm, sc in strategies.items():
            bt = lib.simulate(p, sc, d0, d1, **cfg)
            bts[(nm, per)] = bt
            res["perf"][f"{nm}|{per}"] = lib.perf(bt)
            res["risk"][f"{nm}|{per}"] = risk_block(bt, p)
            res["ic"][f"{nm}|{per}"] = ic_block(p, sc, h, d0, d1)
            res["overlay"][f"{nm}|{per}"] = lib.perf(lib.overlay(bt))
            res["cost_sweep"][f"{nm}|{per}"] = {str(c): lib.perf(lib.simulate(p, sc, d0, d1, cost_mult=c, **cfg))["net_sharpe"]
                                                for c in [0, 0.5, 1, 1.5, 2, 3, 4]}
        for nm, fn in [("ew", lambda a, b: lib.passive_ew(p, a, b)), ("btc", lambda a, b: lib.btc_hold(p, a, b))]:
            bt = fn(d0, d1); bts[(nm, per)] = bt
            res["perf"][f"{nm}|{per}"] = lib.perf(bt); res["risk"][f"{nm}|{per}"] = risk_block(bt, p)
        print(per, {k.split('|')[0]: round(v["net_sharpe"], 2) for k, v in res["perf"].items() if k.endswith(per)}, flush=True)
    for (nm, per), bt in bts.items():
        bt.to_parquet(FOUT / f"bt_{nm}_{per}.parquet")
    # by-year on the validation book (+ seen years)
    for nm in strategies:
        cat = pd.concat([bts[(nm, k)] for k in ["val", "y2025", "y2026"]])
        res["by_year"][nm] = {int(y): lib.sharpe_ci(b["net"])[0] for y, b in cat.groupby(cat.index.year)}
    # inference
    rj = json.loads((lib.OUT / "research.json").read_text(encoding="utf-8"))
    sr_std_daily = float(np.std(np.array(list(rj["candidates_sr_ann"].values())) / np.sqrt(365), ddof=1))
    N = lib.n_trials()
    N_cons = N + 2 * (8 + 8 - 2)  # counting every Ridge alpha and LightGBM grid point of experiment A as a trial
    res["dsr"] = {f"{nm}|{per}|{lab}": lib.deflated_sharpe(bts[(nm, per)]["net"], n, sr_std_daily)
                  for nm in strategies for per in ["val", "holdout"] for lab, n in [("ledger", N), ("conservative", N_cons)]}
    res["n_trials"] = dict(ledger=N, conservative=N_cons, sr_std_ann=sr_std_daily * np.sqrt(365))
    sr_v = res["perf"]["v3|val"]["net_sharpe"]
    from scipy.stats import norm
    res["min_trl_years"] = float(((norm.ppf(0.95) + norm.ppf(0.80)) / sr_v) ** 2) if sr_v and sr_v > 0 else None
    # Go / No-Go and outcome type (protocol section 7)
    icv, ich = res["ic"]["v3|val"], res["ic"]["v3|holdout"]
    pv, ph = res["perf"]["v3|val"], res["perf"]["v3|holdout"]
    go = dict(ic_ci_lo_gt_0=bool(ich["lo"] > 0) if not np.isnan(ich["lo"]) else False, net_sharpe_gt_0=bool(ph["net_sharpe"] > 0),
              dsr_gt_half=bool(res["dsr"]["v3|val|ledger"]["dsr"] > 0.5))
    go["GO"] = all(go.values())
    types = []
    if ich["ic"] < 0 or ph["gross_sharpe"] < 0:
        types.append("flips sign")
    elif ich["ic"] >= 0.5 * icv["ic"] and ph["net_sharpe"] >= 0.5 * pv["net_sharpe"] and ph["net_sharpe"] > 0:
        types.append("holds")
    else:
        types.append("decays")
    if ph["gross_sharpe"] > 0 and ph["net_sharpe"] <= 0:
        types.append("dies after costs")
    if not np.isnan(ich["lo"]) and ich["lo"] < 0 < ich["hi"] and ich["lo"] < icv["ic"] < ich["hi"]:
        types.append("never resolves")
    res["go"], res["outcome"] = go, types
    # attribution for the deployed model (holdout fold model)
    res["attribution"] = attribution(dep, ml, last, p, X, h)
    lib.jdump(res, FOUT / "final.json")
    if not DRY:
      lib.log_run("v3_holdout", f"{dep}-{'-'.join(cfg.values())}", dict(**cfg, model=dep, label=f"y{h}"),
                "holdout 2026-11-02..2026-12-06", "holdout",
                dict(ic=ich, net_sharpe=ph["net_sharpe"], gross_sharpe=ph["gross_sharpe"], go=go, outcome=types),
                "single look; no further tuning", False, 0, setup_version="v3", setup_file=SETUP_PATH)
    print(json.dumps(dict(go=go, outcome=types, holdout=ph, ic=ich), indent=1, default=float), flush=True)


def attribution(dep, ml, last, p, X, h) -> dict:
    """Feature attribution on the model used in the holdout fold, evaluated on its own training year (no holdout rows)."""
    import torch
    tr = p[(p["date"] >= lib.HOLD0 - pd.Timedelta(days=366)) & (p["date"] <= lib.train_end(lib.HOLD0, h)) & p["u_all"]]
    out = {}
    target = dep if dep != "rule" else ml
    names = [c[2:] for c in lib.XCOLS]
    if target == "lgbm":
        import shap
        ex = shap.TreeExplainer(last["lgbm"])
        sv = ex.shap_values(tr[lib.XCOLS].fillna(0))
        out["lgbm_shap_mean_abs"] = dict(zip(names, np.abs(sv).mean(0).tolist()))
        pd.DataFrame(sv, columns=names).to_parquet(FOUT / "shap_values.parquet")
        tr[lib.XCOLS].fillna(0).reset_index(drop=True).to_parquet(FOUT / "shap_X.parquet")
    if target == "ridge":
        m = last["ridge"]
        out["ridge_coef_x_std"] = dict(zip(names, (m.coef_ * tr[lib.XCOLS].fillna(0).std().to_numpy()).tolist()))
    # permutation importance (drop in mean daily IC) for the target model, model-agnostic
    def predict(Xdf, idx):
        if target == "lstm":
            Xs = X[idx].copy()
            return Xs
        return last[target].predict(Xdf)
    base_rows = tr.index.to_numpy()
    rng = np.random.default_rng(7)
    def ic_of(pred):
        d = pd.DataFrame({"date": tr["date"].to_numpy(), "p": pred, "y": tr[f"y{h}"].to_numpy(), "u_all": True})
        return float(lib.ic_series(d, "p", "y").mean())
    if target == "lstm":
        net = last["lstm"]; net.eval()
        def pr(Xs):
            with torch.no_grad():
                return net(torch.from_numpy(Xs)).numpy()
        base = ic_of(pr(X[base_rows]))
        imp = {}
        for j, n in enumerate(names):
            Xs = X[base_rows].copy(); Xs[:, :, j] = Xs[rng.permutation(len(Xs)), :, j]
            imp[n] = base - ic_of(pr(Xs))
    else:
        Xd = tr[lib.XCOLS].fillna(0)
        base = ic_of(last[target].predict(Xd))
        imp = {}
        for j, c in enumerate(lib.XCOLS):
            Xp = Xd.copy(); Xp[c] = rng.permutation(Xp[c].to_numpy())
            imp[names[j]] = base - ic_of(last[target].predict(Xp))
    out["target_model"] = target
    out["permutation_ic_drop"] = imp
    out["base_ic_train_year"] = base
    out["window"] = f"{tr['date'].min().date()}..{tr['date'].max().date()} (training rows of the holdout-fold model)"
    return out


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
