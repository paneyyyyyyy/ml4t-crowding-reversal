"""Model ladder on walk-forward folds: rule -> Ridge -> LightGBM.

Inputs are per-day ranks (fitted on nothing), so no scaler leaks across folds. Ridge's alpha
and LightGBM's grid are chosen on the last 20% of each training window (inner validation,
purged), then refit on the whole training window up to the purge.
"""

from __future__ import annotations

import itertools

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from src.config import SETUP
from src.cv import inner_split
from src.metrics import daily_ic

M = SETUP["models"]
ALPHAS = np.logspace(-3, 4, 8)
L = M["lightgbm"]
LGB_GRID = [dict(num_leaves=nl, min_child_samples=mc, feature_fraction=ff)
            for nl, mc, ff in itertools.product(L["num_leaves"], L["min_child_samples"], L["feature_fraction"])]


def _ic(dates, pred, y) -> float:
    d = pd.DataFrame({"date": dates, "p": pred, "y": y})
    ic = daily_ic(d, "p", "y")
    return float(ic.mean()) if len(ic) else -np.inf


def _lgb(params: dict, n_estimators: int | None = None):
    return lgb.LGBMRegressor(objective="l1", max_depth=L["max_depth"], learning_rate=L["learning_rate"],
                             n_estimators=n_estimators or L["n_estimators_max"], subsample=0.8, subsample_freq=1,
                             bagging_seed=7, feature_fraction_seed=7, random_state=7, verbose=-1, **params)


def fit_fold(D: pd.DataFrame, feats: list[str], fold) -> dict:
    """D has date, symbol, y and the model matrix columns; rows already restricted to tradable."""
    tr = D[(D["date"] >= fold.train_start) & (D["date"] <= fold.train_end)].dropna(subset=["y"])
    va = D[(D["date"] >= fold.val_start) & (D["date"] <= fold.val_end)]
    in_end, in_start = inner_split(tr["date"])
    fit, inn = tr[tr["date"] <= in_end], tr[tr["date"] >= in_start]
    Xf, Xi = fit[feats].fillna(0), inn[feats].fillna(0)

    ridge_scores = {a: _ic(inn["date"], Ridge(alpha=a).fit(Xf, fit["y"]).predict(Xi), inn["y"]) for a in ALPHAS}
    a_best = max(ridge_scores, key=ridge_scores.get)
    ridge = Ridge(alpha=a_best).fit(tr[feats].fillna(0), tr["y"])

    lgb_scores, best_iters = {}, {}
    for i, p in enumerate(LGB_GRID):
        m = _lgb(p).fit(Xf, fit["y"], eval_set=[(Xi, inn["y"])], eval_metric="l1",
                        callbacks=[lgb.early_stopping(L["early_stopping_rounds"], verbose=False)])
        best_iters[i] = max(int(m.best_iteration_ or 1), 10)
        lgb_scores[i] = _ic(inn["date"], m.predict(Xi, num_iteration=m.best_iteration_), inn["y"])
    g_best = max(lgb_scores, key=lgb_scores.get)
    gbm = _lgb(LGB_GRID[g_best], best_iters[g_best]).fit(tr[feats].fillna(0), tr["y"])

    # conformal: 90% quantile of |residual| on inner validation (models fitted on the fit part)
    r_in = np.abs(inn["y"] - Ridge(alpha=a_best).fit(Xf, fit["y"]).predict(Xi))
    g_in = np.abs(inn["y"] - _lgb(LGB_GRID[g_best], best_iters[g_best]).fit(Xf, fit["y"]).predict(Xi))
    Xv = va[feats].fillna(0)
    pred = va[["date", "symbol"]].copy()
    pred["rule"] = -va["funding_z_30d_raw"] if "funding_z_30d_raw" in va else -va["funding_z_30d"]
    pred["ridge"] = ridge.predict(Xv)
    pred["lgbm"] = gbm.predict(Xv)
    pred["fold"] = fold.fold
    yv = va["y"]
    cov = {}
    for name, q in [("ridge", np.quantile(r_in, 0.9)), ("lgbm", np.quantile(g_in, 0.9))]:
        ok = yv.notna()
        cov[name] = dict(q90=float(q), coverage=float((np.abs(yv[ok] - pred.loc[ok, name]) <= q).mean()))
    info = dict(fold=fold.fold, ridge_alpha=float(a_best), lgbm_grid=int(g_best), lgbm_params=LGB_GRID[g_best],
                lgbm_iters=best_iters[g_best], ridge_inner_ic={str(k): v for k, v in ridge_scores.items()},
                lgbm_inner_ic=lgb_scores, conformal=cov, n_train=len(tr), n_val=len(va),
                ridge_coef=dict(zip(feats, ridge.coef_.round(6))))
    return dict(pred=pred, info=info, gbm=gbm, Xv=Xv)
