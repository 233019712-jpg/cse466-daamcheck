"""Read AgriPriceBD source tables and publish a reproducible plain-text audit."""

import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPORT = ROOT / "scripts" / "audit_report.txt"


def audit(frame, emit, detail=True):
    words = {c: set(re.findall(r"[a-z]+", str(c).lower())) for c in frame}
    products = [c for c in frame if words[c] & {"commodity", "product", "item"}]
    units = [c for c in frame if words[c] & {"measurement", "unit", "units"}]
    dates = [c for c in frame if "date" in words[c]]
    prices = {
        c: pd.to_numeric(frame[c], errors="coerce")
        for c in frame
        if words[c] & {"price", "wholesale", "retail"}
    }

    def rows(label, mask):
        emit(f"{label}: {mask.sum()}")
        if detail and mask.any():
            emit(frame.loc[mask].to_string())

    emit(f"Shape (rows, columns): {frame.shape}")
    if detail:
        emit("Exact column names and pandas dtypes")
        for col, dtype in frame.dtypes.items():
            emit(f"  {col!r}: {dtype}")
        emit("First 3 rows\n" + frame.head(3).to_string())
        emit("Last 3 rows\n" + frame.tail(3).to_string())
    emit("Missing values per column\n" + frame.isna().sum().to_string())
    for col in products + units:
        emit(f"Value counts for {col!r}")
        for value, count in frame[col].value_counts(dropna=False).items():
            emit(f"  {value!r}: {count}")

    emit(f"Exact duplicate rows beyond first occurrence: {frame.duplicated().sum()}")
    if not dates or not products:
        emit(
            "Duplicate date+product check unavailable (missing date or product column)"
        )
    for col in dates:
        days = pd.to_datetime(
            frame[col].astype("string"), format="mixed", errors="coerce"
        ).dt.normalize()
        rows(f"Unparseable non-null dates in {col!r}", days.isna() & frame[col].notna())
        observed = pd.DatetimeIndex(days.dropna().unique()).sort_values()
        if len(observed):
            first, last = observed[0], observed[-1]
            gaps = pd.date_range(first, last).difference(observed)
            emit(f"{col!r} min: {first.date()}  max: {last.date()}")
            emit(
                f"Missing calendar days ({len(gaps)}): "
                + ", ".join(gaps.strftime("%Y-%m-%d"))
            )
        else:
            emit(f"No parseable dates in {col!r} for range or calendar checks")
        for product in products:
            keys = pd.concat([days, frame[product]], axis=1).dropna()
            emit(
                f"Duplicate {col!r}+{product!r} rows beyond first valid key: {keys.duplicated().sum()}"
            )

    if not prices:
        emit("No price columns detected")
    for col, values in prices.items():
        rows(f"Non-numeric non-null {col!r}", values.isna() & frame[col].notna())
        rows(f"Zero {col!r}", values.eq(0))
        rows(f"Negative {col!r}", values.lt(0))

    bounds = {}
    for market in ("wholesale", "retail"):
        for bound, aliases in [
            ("min", {"min", "minimum"}),
            ("max", {"max", "maximum"}),
        ]:
            matches = [c for c in prices if market in words[c] and words[c] & aliases]
            if len(matches) == 1:
                bounds[f"{market}_{bound}"] = prices[matches[0]]
    for greater, lesser in [
        ("wholesale_min", "wholesale_max"),
        ("retail_min", "retail_max"),
        ("wholesale_min", "retail_min"),
    ]:
        rule = f"{greater} > {lesser}"
        if greater in bounds and lesser in bounds:
            rows(rule, bounds[greater].gt(bounds[lesser]))
        else:
            emit(f"{rule}: unavailable (missing or ambiguous columns)")


def main():
    files = sorted(
        p
        for p in RAW.rglob("*")
        if p.is_file() and p.suffix.lower() in {".csv", ".xlsx"}
    )
    frames = []
    failures = 0
    sys.stdout.reconfigure(errors="backslashreplace")
    with REPORT.open("w", encoding="utf-8") as report:

        def emit(message):
            print(message)
            print(message, file=report)

        emit("AgriPriceBD dataset audit | row indices start at 0 within each table")
        for path in files:
            emit(
                f"\nFile: {path.relative_to(ROOT)} ({path.stat().st_size / 1024:.2f} KB, 1024 bytes/KB)"
            )
            try:
                if path.suffix.lower() == ".csv":
                    tables = {None: pd.read_csv(path)}
                else:
                    tables = pd.read_excel(path, sheet_name=None)
                for sheet, frame in tables.items():
                    if sheet is not None:
                        emit(f"Sheet: {sheet!r}")
                    audit(frame, emit)
                    frames.append(frame)
            except Exception as exc:
                failures += 1
                emit(f"ERROR: {type(exc).__name__}: {exc}")

        emit("\nCombined summary across all successfully audited tables")
        emit(
            f"Files found: {len(files)} | Tables audited: {len(frames)} | Files with errors: {failures}"
        )
        if frames:
            audit(pd.concat(frames, ignore_index=True), emit, detail=False)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
