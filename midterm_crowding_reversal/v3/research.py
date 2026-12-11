"""v3 research run on 2021-2024 only (protocol_v3.md sections 3-4). Logs every trial in run_log.csv.

    python midterm_crowding_reversal/v3/research.py

Writes v3/outputs/research.json, wf_pred_h1.parquet, wf_pred_h7.parquet, bt_val_*.parquet.
Never reads a 2025+ row (lib.load_research asserts it).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

MODELS = ["rule", "ridge", "lgbm", "lstm"]
WIN = "2021Q1-2024Q4 WF (16 folds)"
PENDING: list = []  # ledger rows are written only after the whole run succeeds (a crash is a bug, not a trial)


def log(*a, **k):
    PENDING.append((a, k))


def signal_stats(pred: pd.DataFrame, p: pd.DataFrame, h: int) -> tuple[dict, dict]:
    d = pred.merge(p[["date", "symbol", "u_all", f"y{h}"]], on=["date", "symbol"])
    ics = {m: lib.ic_series(d, m, f"y{h}", mondays=(h == 7)) for m in MODELS}
    stats = {}
    for m, ic in ics.items():
        s = lib.nw(ic)
        f = ic.groupby(d.drop_duplicates("date").set_index("date").reindex(ic.index)["fold"]).mean()
        stats[m] = dict(ic=s["mean"], lo=s["lo"], hi=s["hi"], t=s["t"], n=s["n"], hit=float((ic > 0).mean()),
                        icir=float(ic.mean() / ic.std() * np.sqrt(365 if h == 1 else 52)),
                        pos_folds=int((f > 0).sum()), n_folds=int(f.notna().sum()),
                        by_year={int(y): float(v) for y, v in ic.groupby(ic.index.year).mean().items()})
    return stats, ics


def ladder(stats, ics) -> tuple[str, list]:
    adopted, steps = "rule", []
    for m in ["ridge", "lgbm", "lstm"]:
        diff = (ics[m] - ics[adopted]).dropna()
        s = lib.nw(diff)
        up = s["lo"] > 0
        steps.append(dict(candidate=m, vs=adopted, d_ic=s["mean"], lo=s["lo"], hi=s["hi"], upgrade=bool(up)))
        if up:
            adopted = m
    return adopted, steps


def main():
    p = lib.load_research()
    X, _ = lib.build_sequences(p)
    fl = lib.folds()
    res = {"A": {}, "B": {}}
    scores = {}
    for h in (1, 7):
        print(f"== Experiment A, label y{h}", flush=True)
        pred, info, _ = lib.walk_forward(p, h, fl, X_seq=X)
        pred.to_parquet(lib.OUT / f"wf_pred_h{h}.parquet", index=False)
        stats, ics = signal_stats(pred, p, h)
        adopted, steps = ladder(stats, ics)
        ml_best = max(["ridge", "lgbm", "lstm"], key=lambda m: stats[m]["ic"])
        res["A"][f"h{h}"] = dict(stats=stats, ladder=steps, adopted=adopted, ml_challenger=adopted if adopted != "rule" else ml_best,
                                 fold_info=info)
        for m in MODELS:
            log("v3_A_signal", f"y{h}_{m}", dict(label=f"y{h}", model=m, eval="daily IC" if h == 1 else "Monday IC"),
                        WIN, "signal", stats[m], f"ladder adopted={adopted}" if m == "lstm" else "ladder step",
                        True, 1)
        scores[h] = pred.set_index(["date", "symbol"])[MODELS]
        print(json.dumps({m: round(stats[m]["ic"], 4) for m in MODELS}), "adopted", adopted, flush=True)

    # -------- Experiment B: portfolio, sequential, net of tiered costs
    a7, a1 = res["A"]["h7"]["adopted"], res["A"]["h1"]["adopted"]
    p = p.set_index(["date", "symbol"])
    p["s7"] = scores[7][a7].reindex(p.index)
    p["s1"] = scores[1][a1].reindex(p.index)
    p = p.reset_index()
    cfg = dict(direction="LS", universe="u100", holding="band", weighting="equal")
    seen, all_bt = {}, {}

    def run(c):
        key = (c["direction"], c["universe"], c["holding"], c["weighting"])
        if key in seen:
            return seen[key], False
        score = "s1" if c["holding"] == "daily" else "s7"
        bt = lib.simulate(p, score, lib.VAL0, lib.VAL1, **c)
        h1, h2 = lib.halves(bt)
        m = lib.perf(bt); m.update(h1_sharpe=h1, h2_sharpe=h2, score=score)
        m["by_year"] = {int(y): lib.sharpe_ci(b["net"])[0] for y, b in bt.groupby(bt.index.year)}
        name = "-".join(key)
        bt.to_parquet(lib.OUT / f"bt_val_{name}.parquet")
        seen[key] = m; all_bt[name] = bt
        return m, True

    steps = [("B1_direction", "direction", ["LS", "LO", "SO", "SH"]),
             ("B2_universe", "universe", ["u_all", "u100", "top10"]),
             ("B3_holding", "holding", ["daily", "weekly", "band"]),
             ("B4_weighting", "weighting", ["equal", "inv_vol"])]
    for fam, key, cands in steps:
        print(f"== {fam}", flush=True)
        out = {}
        for v in cands:
            c = dict(cfg, **{key: v})
            m, new = run(c)
            out[v] = m
            if new:
                log(f"v3_{fam}", "-".join(c.values()), c, "2021-2024 validation", "portfolio",
                            {k: m[k] for k in ["net_sharpe", "net_lo", "net_hi", "gross_sharpe", "h1_sharpe", "h2_sharpe",
                                               "ann_net", "max_dd", "ann_turnover", "breakeven_bps"]},
                            "candidate", True, 1)
            print(f"  {v:8s} net SR {m['net_sharpe']:+.2f}  halves {m['h1_sharpe']:+.2f}/{m['h2_sharpe']:+.2f}  "
                  f"gross {m['gross_sharpe']:+.2f}  TO {m['ann_turnover']:.0f}x  BE {m['breakeven_bps']:.0f}bp", flush=True)
        ok = {v: m for v, m in out.items() if m["h1_sharpe"] > 0 and m["h2_sharpe"] > 0}
        pick = max(ok, key=lambda v: ok[v]["net_sharpe"]) if ok else cfg[key]
        res["B"][fam] = dict(results=out, eligible=list(ok), pick=pick, rule_used="best net SR with both halves > 0" if ok else "none eligible -> keep base")
        cfg[key] = pick
        print(f"  -> pick {pick}", flush=True)

    chosen = "-".join(cfg.values())
    bt = all_bt[chosen]
    ov = lib.overlay(bt)
    mo = lib.perf(ov)
    log("v3_overlay", "voltarget20+ladder", dict(vol_target=0.2, halve=0.1, stop=0.15, on=chosen),
                "2021-2024 validation", "portfolio", {k: mo[k] for k in ["net_sharpe", "max_dd", "ann_net"]},
                "report only (not selected)", True, 1)
    for a, k in PENDING:
        lib.log_run(*a, **k)
    srs = np.array([b["net"].mean() / b["net"].std() for b in all_bt.values()])
    N = lib.n_trials()
    dsr = lib.deflated_sharpe(bt["net"], N, float(np.std(srs, ddof=1)))
    res["chosen"] = dict(config=cfg, name=chosen, perf=seen[tuple(cfg.values())], overlay=mo, dsr=dsr,
                         n_trials_ledger=N, n_portfolio_candidates=len(all_bt),
                         beta=lib.beta_to_btc(bt["net"], p))
    res["candidates_sr_ann"] = {k: float(v * np.sqrt(365)) for k, v in zip(all_bt, srs)}
    lib.jdump(res, lib.OUT / "research.json")
    print(json.dumps(res["chosen"], indent=1, default=float))


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)  # torch + LightGBM OpenMP threads can hang interpreter shutdown on macOS
