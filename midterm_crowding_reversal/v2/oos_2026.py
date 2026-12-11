"""2026 out-of-sample run of the frozen v2 choice (protocol_v2.md section 6). No rule changes.

    python v2/oos_2026.py build   -> merge 2020-25 raw + 2026 raw, rebuild the panel with the v1 builder,
                                     check 2021-24 and 2025 reproduce v2_research.json / v2_oos.json
    python v2/oos_2026.py run     -> runs once (V2_OOS_2026.lock), writes v2_oos_2026.json, bt_oos_2026.parquet
"""
from __future__ import annotations
import importlib.util, json, sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
D26 = HERE / "data_2026"
OOS0, OOS1 = pd.Timestamp("2026-01-01", tz="UTC"), pd.Timestamp("2026-10-31", tz="UTC")

spec = importlib.util.spec_from_file_location("v2s", HERE / "v2_strategy.py")
v2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(v2)
v2.DATA = D26


def build():
    from data import build_panel as bp
    old = bp.load_raw()
    new = []
    for f in ["perps_1h.parquet", "premium_index_1h.parquet", "funding_rate.parquet"]:
        d = pd.read_parquet(D26 / "raw" / f); d["timestamp"] = pd.to_datetime(d["timestamp"], utc=True); new.append(d)
    merged = [pd.concat([o, n[n.timestamp > o.timestamp.max()]], ignore_index=True)
              .sort_values(["symbol", "timestamp"]).reset_index(drop=True) for o, n in zip(old, new)]
    bp.load_raw = lambda: merged
    panel = bp.build()
    panel[panel.date < "2025-01-01"].to_parquet(D26 / "panel.parquet", index=False)
    panel[panel.date >= "2025-01-01"].to_parquet(D26 / "panel_holdout.parquet", index=False)
    print("panel", panel.date.min().date(), "->", panel.date.max().date(), len(panel), "rows")
    # reproduction check (2021-24 and 2025 only; 2026 untouched)
    res, o25 = json.loads((HERE / "v2_research.json").read_text()), json.loads((HERE / "v2_oos.json").read_text())
    p = v2.load(True)
    sv = v2.perf(v2.simulate(p, "S1", "C2", "R", v2.VAL0, v2.VAL1))["net_sharpe"]
    s25 = v2.perf(v2.simulate(p, "S1", "C2", "R", v2.OOS0, v2.OOS1))["net_sharpe"]
    print(f"repro 2021-24 net Sharpe {sv:.4f} (frozen {res['candidates']['C2-R']['net_sharpe']:.4f}); "
          f"2025 {s25:.4f} (frozen {o25['perf_2025']['net_sharpe']:.4f})")


def run():
    res = json.loads((HERE / "v2_research.json").read_text())
    lock = HERE / "V2_OOS_2026.lock"
    if lock.exists(): raise SystemExit("v2 2026 OOS already run: " + lock.read_text())
    lock.write_text(pd.Timestamp.now(tz="UTC").isoformat())
    p = v2.load(True)
    des, dr = res["chosen"].split("-")
    bt = v2.simulate(p, res["signal"], des, dr, OOS0, OOS1)
    bt.to_parquet(HERE / "bt_oos_2026.parquet")
    s0 = v2.step0(p, OOS0, OOS1 - pd.Timedelta(days=7))
    q = {str(k): float((1 + b.net).prod() - 1) for k, b in bt.groupby(bt.index.quarter)}
    out = dict(note="2026-01-01..2026-10-31, first and only look; rules frozen in protocol_v2.md",
               chosen=res["chosen"], signal=res["signal"], perf_2026=v2.perf(bt), quarterly_net=q,
               avg_names=float(bt.n.mean()), signal_ic_2026={k: {kk: v[kk] for kk in ("mean", "lo", "hi", "n")} for k, v in s0.items()})
    (HERE / "v2_oos_2026.json").write_text(json.dumps(out, indent=1, default=float))
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    {"build": build, "run": run}[sys.argv[1]]()
