"""Point-in-time checks.

``PITValidator`` and ``leakage_corr_scale_invariant`` are copied from
02_financial_data_universe/14_point_in_time_validation.py (Section 7, "PIT Validator
Walkthrough"), with LEAK_THRESHOLD and MAX_GAP_DAYS kept at the notebook's declared values.
The one addition is ``return_shaped=True``: the notebook's docstring says return-shaped
features should be passed through directly instead of through pct_change, and every
feature here is return- or z-shaped.
"""

from __future__ import annotations

import polars as pl

LEAK_THRESHOLD = 0.30  # |corr| above which the validator flags a feature (Ch.02 value)
MAX_GAP_DAYS = 5


def leakage_corr_scale_invariant(df: pl.DataFrame, feature: str, price: str = "close",
                                 return_shaped: bool = False) -> float:
    """Correlation between a feature's own return and the next price return."""
    feat = pl.col(feature) if return_shaped else pl.col(feature).pct_change()
    enriched = (
        df.with_columns(
            feat.alias("feat_ret"),
            (pl.col(price).shift(-1) / pl.col(price) - 1).alias("next_ret"),
        )
        .drop_nulls(["feat_ret", "next_ret"])
        .filter(pl.col("feat_ret").is_finite() & pl.col("next_ret").is_finite())
    )
    if enriched.is_empty():
        return float("nan")
    return float(enriched.select(pl.corr("feat_ret", "next_ret")).item())


class PITValidator:
    """Point-in-time validation for daily price-and-feature panels."""

    def __init__(self, df: pl.DataFrame, date_col: str = "timestamp"):
        self.df = df
        self.date_col = date_col
        self.violations: list[dict] = []

    def check_future_leakage(self, feature_col: str, price_col: str = "close",
                             return_shaped: bool = False) -> dict:
        corr = leakage_corr_scale_invariant(self.df, feature_col, price_col, return_shaped)
        severity = "HIGH" if abs(corr) > LEAK_THRESHOLD else "LOW"
        result = {
            "feature": feature_col,
            "scale_invariant_corr": round(corr, 4),
            "severity": severity,
            "violation": severity == "HIGH",
        }
        if result["violation"]:
            self.violations.append(result)
        return result

    def check_date_gaps(self, max_gap_days: int = MAX_GAP_DAYS) -> dict:
        gaps = (
            self.df.sort(self.date_col)
            .with_columns(pl.col(self.date_col).diff().dt.total_days().alias("gap_days"))
            .filter(pl.col("gap_days") > max_gap_days)
        )
        return {
            "rows": len(self.df),
            "gaps_above_threshold": len(gaps),
            "max_gap_days": int(gaps["gap_days"].max()) if len(gaps) > 0 else 0,
        }

    def check_monotonic_dates(self) -> dict:
        diffs = self.df[self.date_col].diff().drop_nulls().dt.total_days()
        is_sorted = bool((diffs >= 0).all())
        return {"is_monotonic": is_sorted, "violation": not is_sorted}
