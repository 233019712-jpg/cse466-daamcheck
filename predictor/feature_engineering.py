"""Deterministic wholesale and calendar inputs shared by training and inference."""

import numpy as np
import pandas as pd

CATEGORICAL_FEATURES = ["product_name"]
NUMERIC_FEATURES = [
    "wholesale_min",
    "wholesale_max",
    "wholesale_mid",
    "wholesale_spread",
    "wholesale_spread_pct",
    "month",
    "day_of_week",
    "day_of_year",
    "month_sin",
    "month_cos",
]


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Build model inputs from local market dates and wholesale quotes."""
    date = pd.to_datetime(df["date"], errors="raise", format="mixed")
    x = df[["product_name", "wholesale_min", "wholesale_max"]].copy()
    if x.isna().any().any() or date.isna().any():
        raise ValueError("Product, date and both wholesale bounds are required")
    x["product_name"] = x.product_name.astype(str)
    bounds = ["wholesale_min", "wholesale_max"]
    x[bounds] = x[bounds].astype(float)
    if not np.isfinite(x[bounds]).all().all():
        raise ValueError("Wholesale bounds must be finite")
    x["wholesale_mid"] = (x.wholesale_min + x.wholesale_max) / 2.0
    x["wholesale_spread"] = x.wholesale_max - x.wholesale_min
    x["wholesale_spread_pct"] = (
        x.wholesale_spread / x.wholesale_mid.replace(0, np.nan)
    ).fillna(0.0)
    x["month"] = date.dt.month
    x["day_of_week"] = date.dt.day_of_week
    x["day_of_year"] = date.dt.day_of_year
    angle = 2 * np.pi * x.month / 12.0
    x["month_sin"] = np.sin(angle)
    x["month_cos"] = np.cos(angle)
    return x[CATEGORICAL_FEATURES + NUMERIC_FEATURES]
