"""Single-day inference. Quotes are compared only after prediction."""
from datetime import date
from functools import lru_cache
import json
import math
from pathlib import Path

import joblib
import pandas as pd

from .feature_engineering import engineer_features

PRODUCTS = ("Chickpea", "Cucumber", "Garlic Local", "Green Chilli", "Sweet Pumpkin")
HIGH, LOW, NORMAL, ESTIMATE = ("Higher Than Usual", "Lower Than Usual", "Within Normal Range",
                               "Estimated (No Quote Provided)")
INPUTS = ["product_name", "date", "wholesale_min", "wholesale_max"]
DISCLAIMER = ("Disclaimer: this is a statistical estimate for market information only. It is not financial, "
              "legal or regulatory advice, and a quote outside the band is not proof of overcharging.")


@lru_cache(maxsize=1)
def get_model_bundle():
    directory = Path(__file__).resolve().parent / "ml_models"
    return (joblib.load(directory / "daamcheck_pipeline.joblib"),
            json.loads((directory / "model_metadata.json").read_text(encoding="utf-8")))


def optional_quote(value):
    if pd.isna(value) or (isinstance(value, str) and not value.strip()):
        return None
    price = float(value)
    return None if math.isnan(price) else price


def wholesale_mid_range(product, metadata):
    """Return (low, high, label) for the out-of-range advisory.

    The production pipeline was refit on every historical row (2020-2025), so the
    loaded historical DailyPriceRecord rows give the range it actually saw. The
    train-split bounds in model_metadata.json stay as a floor/ceiling and as the
    fallback when no historical rows are loaded (e.g. empty-DB unit tests).
    """
    bounds = metadata["train_wholesale_mid_ranges"][product]
    low, high = bounds["min"], bounds["max"]
    from django.db.models import Max, Min  # local import keeps the pure-pandas path importable
    from analysis.models import DailyPriceRecord
    seen = DailyPriceRecord.objects.filter(is_fresh_data=False, product_name=product).aggregate(
        low=Min("wholesale_mid"), high=Max("wholesale_mid"))
    if seen["low"] is None:
        return low, high, "train-split (2020–Jun 2024) range"
    return min(low, seen["low"]), max(high, seen["high"]), "full 2020–2025 historical wholesale range"


def input_warnings(product, low, high, metadata):
    warnings = []
    if low == high:
        warnings.append("Point quote entered (min == max): training data mostly contained wholesale ranges; "
                        "collapsing ranges increased average absolute error by about 0.48 BDT/kg.")
    range_low, range_high, label = wholesale_mid_range(product, metadata)
    if not range_low <= (low + high) / 2 <= range_high:
        warnings.append(f"Wholesale midpoint is outside the {label} "
                        f"({range_low:g}–{range_high:g} BDT/kg). Tree-based models do not "
                        "extrapolate beyond observed training bounds.")
    if high > 700:
        warnings.append("Price above 700 BDT/kg looks unusually high. Please check that you entered "
                        "BDT per kilogram rather than per quintal (100 kg).")
    return warnings


def predict_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Return input rows with model results attached, preserving order and index."""
    model, metadata = get_model_bundle()
    features = engineer_features(df[INPUTS])
    if not features.product_name.isin(PRODUCTS).all():
        raise ValueError("Unsupported commodity")
    if not (features.wholesale_min.between(.01, 2000) & features.wholesale_max.between(.01, 2000)
            & features.wholesale_min.le(features.wholesale_max)).all():
        raise ValueError("Wholesale bounds must be ordered and between 0.01 and 2000 BDT/kg")
    quotes = df.get("quoted_retail_price", pd.Series(index=df.index, dtype=float)).map(optional_quote)
    if not quotes.dropna().between(.01, 2500).all():
        raise ValueError("Quoted retail price must be between 0.01 and 2500 BDT/kg")

    results = []
    predictions = model.predict(features) if len(features) else []
    for product, mid, raw, quote in zip(features.product_name, features.wholesale_mid, predictions, quotes):
        raw_pred = float(raw)
        if not math.isfinite(raw_pred):
            raise ValueError("The model returned a non-finite price. No prediction was saved.")
        price = round(max(0.0, raw_pred), 2)
        calibration = metadata["oof_error_bands"][product]
        # half_width = max(predicted price x OOF p90 relative error, OOF MAE floor)
        width = max(price * calibration["oof_p90_rel_error"], calibration["oof_mae"])
        low, high = max(0.0, round(price - width, 2)), round(price + width, 2)
        markup = 100 * (price / mid - 1)
        typical = metadata["train_median_markup_pct"][product]
        explanation = (f"The estimated retail price is {price:.2f} BDT/kg, a {markup:.1f}% markup "
                       f"on the wholesale midpoint. The expected band is {low:.2f}–{high:.2f} BDT/kg. "
                       f"Historically, {product} retailed at a median {typical:.1f}% above wholesale "
                       "(2020–Jun 2024 training data).")
        verdict = ESTIMATE
        if pd.notna(quote):
            if quote > high:
                verdict, position = HIGH, "above"
            elif quote < low:
                verdict, position = LOW, "below"
            else:
                verdict, position = NORMAL, "within"
            implied = 100 * (quote / mid - 1)
            explanation += (f" Your quote of {quote:.2f} BDT/kg falls {position} the band "
                            f"and implies a {implied:.1f}% markup, {implied - typical:+.1f} percentage points "
                            "versus the historical median.")
        explanation += (" The band half-width is the larger of the out-of-fold 90th-percentile relative error "
                        "and the out-of-fold MAE floor. The relative half-width covered about 84% of 2024–25 "
                        "test prices and 65% of fresh 2026 Karwan Bazar prices amid markup shifts. "
                        f"{DISCLAIMER}")
        results.append((mid, price, low, high, verdict, explanation, metadata["model_version"]))
    columns = ["wholesale_mid", "predicted_retail_price", "expected_band_low", "expected_band_high",
               "verdict", "explanation", "model_version"]
    output = df.copy()
    output[columns] = pd.DataFrame(results, index=df.index, columns=columns)
    return output


def predict_single(product_name: str, target_date: date, wholesale_min: float, wholesale_max: float,
                   quoted_retail_price: float | None = None) -> dict:
    row = dict(product_name=product_name, date=target_date, wholesale_min=float(wholesale_min),
               wholesale_max=float(wholesale_max), quoted_retail_price=optional_quote(quoted_retail_price))
    result = predict_dataframe(pd.DataFrame([row])).iloc[0].to_dict()
    result["target_date"] = result.pop("date")
    result["warnings"] = input_warnings(product_name, row["wholesale_min"], row["wholesale_max"],
                                        get_model_bundle()[1])
    return result
