"""Build the analysis table directly from the five original AgriPriceBD CSVs."""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
OUTPUT = ROOT / "data/processed/agriprice_clean.csv"
SUMMARY = ROOT / "scripts/cleaning_summary.txt"
SOURCES = ["chickpea", "cucumber", "garlic", "green_chilli", "sweet_pumpkin"]
COLUMNS = {
    "date": "date",
    "product name": "product_name",
    "measurement": "measurement",
    "wholesale price minimum": "wholesale_min",
    "wholesale price maximum": "wholesale_max",
    "retail price minimum": "retail_min",
    "retail price maximum": "retail_max",
}


def main():
    log = []
    parts = []
    for stem in SOURCES:
        paths = sorted(RAW.rglob(f"{stem}.csv"))
        if len(paths) != 1:
            raise ValueError(f"Expected one {stem}.csv, found {len(paths)}")
        part = pd.read_csv(paths[0], usecols=list(COLUMNS)).rename(columns=COLUMNS)
        parts.append(part[list(COLUMNS.values())])
        log.append(f"{paths[0].relative_to(ROOT)}: {len(part)} rows")

    data = pd.concat(parts, ignore_index=True)
    if data.isna().any().any():
        raise ValueError("Unexpected missing source values")
    data["date"] = pd.to_datetime(data["date"], format="%Y-%m-%d")
    log.append(f"Before: {len(data)} x {len(data.columns)}")
    for col in ["product_name", "measurement"]:
        log.append(f"Original {col} counts: {data[col].value_counts().to_dict()}")

    units = data.measurement.str.strip().str.lower()
    if not units.isin(["kg", "pcs"]).all():
        raise ValueError("Unexpected unit requires review")
    pieces = data.loc[units.eq("pcs")]
    log.append("Original pcs rows:\n" + pieces.to_string(index=False))
    # Compare against the same commodity on adjacent dates before relabeling.
    names = data.product_name.replace({"Green Chili": "Green Chilli"})

    def neighbors(label, sample):
        for idx, row in sample.iterrows():
            near = (data.date - row.date).abs().le(pd.Timedelta(days=3))
            log.append(
                f"{label}, +/-3 days around {row.date.date()}:\n"
                + data.loc[near & names.eq(names.at[idx])].to_string(index=False)
            )

    neighbors("Original unit check", pieces)
    for idx, row in pieces.iterrows():
        nearby = (data.date - row.date).abs().le(pd.Timedelta(days=1))
        peers = data.loc[nearby & names.eq(names.at[idx]) & units.eq("kg")]
        log.append("Adjacent kg observations:\n" + peers.to_string(index=False))
    data["measurement"] = "kg"
    data["product_name"] = names

    for market in ["wholesale", "retail"]:
        low, high = f"{market}_min", f"{market}_max"
        inverted = data[low].gt(data[high])
        sample = data.loc[inverted].head(1)
        neighbors(f"Before {market}-only swap", sample)
        # Use positional values so pandas does not align by the old column names.
        data.loc[inverted, [low, high]] = data.loc[inverted, [high, low]].to_numpy()
        neighbors(f"After {market}-only swap (other market untouched)", sample)
        log.append(f"{market} min/max rows swapped: {inverted.sum()}")

    invalid = data.retail_min.le(0) | data.retail_max.le(0)
    neighbors("Zero retail", data.loc[invalid])
    neighbors("Spike", data.loc[names.eq("Green Chilli") & data.date.eq("2024-11-05")])
    log.append(
        "Green Chilli retail midpoint: 75 -> 260 -> 105 BDT/kg on Nov 4-6. "
        "Isolated spike; digitisation error cannot be established from neighbors."
    )
    log.append(
        f"Dropped {invalid.sum()} nonpositive retail rows:\n"
        + data.loc[invalid].to_string(index=False)
    )
    data = data.loc[~invalid].copy()
    log.append(
        f"Retained rows with retail_min < wholesale_min: "
        f"{data.retail_min.lt(data.wholesale_min).sum()}"
    )

    data["wholesale_mid"] = (data.wholesale_min + data.wholesale_max) / 2.0
    data["retail_mid"] = (data.retail_min + data.retail_max) / 2.0
    if data.wholesale_mid.eq(0).any():
        raise ValueError("Zero wholesale midpoint prevents markup calculation")
    data["markup_bdt"] = data.retail_mid - data.wholesale_mid
    data["is_inverted_min_spread"] = data.retail_min.lt(data.wholesale_min)
    data["is_negative_markup"] = data.markup_bdt.lt(0)
    chilli = data.loc[data.product_name.eq("Green Chilli"), "retail_mid"]
    impact = 100 * (chilli.drop(pieces.index).mean() / chilli.mean() - 1)
    log.append(
        f"pcs prices are kg-scale; matching retail and wholesale bounds suggest "
        f"a unit typo. Excluding this row changes mean Green Chilli retail price by {impact:+.4f}%."
    )
    data["markup_pct"] = data.markup_bdt / data.wholesale_mid * 100.0
    data["wholesale_spread"] = data.wholesale_max - data.wholesale_min
    data["retail_spread"] = data.retail_max - data.retail_min
    data["year"] = data.date.dt.year
    data["month"] = data.date.dt.month
    data["day_of_week"] = data.date.dt.day_of_week  # Monday = 0, Sunday = 6.
    data = data.sort_values(["date", "product_name"])
    dates = pd.date_range(data.date.min(), data.date.max())
    log.append(
        f"{dates.min().date()} to {dates.max().date()}: {len(dates)} consecutive calendar days, "
        f"{len(dates.difference(data.date))} missing dates across products."
    )
    log.append("Final columns and pandas dtypes:\n" + data.dtypes.to_string())
    if data.isna().any().any():
        raise ValueError("Missing values in cleaned table")
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    data.to_csv(OUTPUT, index=False, date_format="%Y-%m-%d")
    log.extend(
        [
            f"Final product counts: {data.product_name.value_counts().to_dict()}",
            "Final measurement: kg",
            "Missing cells after cleaning: 0",
            f"Final shape: {len(data)} x {len(data.columns)}",
        ]
    )
    report = "\n".join(log) + "\n"
    SUMMARY.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
