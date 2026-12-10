"""Validate a CSV before evaluating and persisting its valid rows together."""
import csv
import io
import math
import uuid
from datetime import datetime
from pathlib import Path


from analysis.models import DailyPriceRecord
from .forms import SinglePredictionForm
from .ml_engine import PRODUCTS, predict_single
from .models import RetailPrediction

MAX_BATCH_FILE_BYTES = 2 * 1024 * 1024
MAX_BATCH_ROWS = 2000
REQUIRED_COLUMNS = ["product_name", "date", "wholesale_min", "wholesale_max"]
OPTIONAL_COLUMNS = ["quoted_retail_price"]


def read_csv(upload):
    if Path(upload.name).suffix.lower() != ".csv":
        raise ValueError("Please upload a .csv file.")
    content = upload.read(MAX_BATCH_FILE_BYTES + 1)
    if len(content) > MAX_BATCH_FILE_BYTES:
        raise ValueError("The CSV file exceeds the 2 MB limit.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    try:
        headers = [name.strip().casefold() for name in reader.fieldnames or []]
        missing = [name for name in REQUIRED_COLUMNS if name not in headers]
        if missing:
            raise ValueError("Missing required columns: " + ", ".join(missing) + ". Ensure the file is comma-delimited UTF-8 CSV.")
        if len(set(headers)) != len(headers):
            raise ValueError("Duplicate column names in the CSV header.")
        reader.fieldnames = headers
        for number, row in enumerate(reader, start=2):
            if number - 1 > MAX_BATCH_ROWS:
                raise ValueError(f"Upload at most {MAX_BATCH_ROWS} data rows.")
            yield reader.line_num, row
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV near line {reader.line_num}: {exc}") from exc


def validate_row(row):
    if None in row:
        raise ValueError("More values than column headers.")
    data = {key: (value or "").strip() for key, value in row.items()}
    date_error = "Date must be in YYYY-MM-DD format (e.g. 2026-12-08)"
    try:
        day = datetime.strptime(data["date"], "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(date_error) from exc
    if day.isoformat() != data["date"]:
        raise ValueError(date_error)
    data["target_date"] = day
    aliases = {name.casefold(): name for name in PRODUCTS}
    aliases["green chili"] = "Green Chilli"
    data["product_name"] = aliases.get(data["product_name"].casefold(), data["product_name"])
    if data.get("quoted_retail_price", "").lower() == "nan":
        data["quoted_retail_price"] = ""
    form = SinglePredictionForm(data)
    if not form.is_valid():
        raise ValueError("; ".join(f"{key}: {error}" for key, errors in form.errors.items() for error in errors))
    clean = form.cleaned_data.copy()
    for key in ("wholesale_min", "wholesale_max", "quoted_retail_price"):
        if clean[key] is not None:
            clean[key] = float(clean[key])
            if not math.isfinite(clean[key]):
                raise ValueError(f"{key} must be finite.")
    return clean


def process_batch_csv(uploaded_file, user) -> dict:
    valid, errors = [], []
    for number, row in read_csv(uploaded_file):
        try:
            valid.append((number, row, validate_row(row)))
        except ValueError as exc:
            errors.append({"row": number, "reason": str(exc), "raw": row})
    total = len(valid) + len(errors)
    if not total:
        raise ValueError("The CSV must contain at least one data row.")

    batch_uuid = uuid.uuid4()
    records = []
    preview = []
    matches = DailyPriceRecord.objects.filter(
        date__in={data["target_date"] for _, _, data in valid},
        product_name__in={data["product_name"] for _, _, data in valid},
    ).order_by("-is_fresh_data", "-pk")
    references = {}
    for day, product, pk in matches.values_list("date", "product_name", "pk"):
        references.setdefault((day, product), pk)

    for number, raw, data in valid:
        try:
            result = predict_single(**data)
        except (ValueError, OverflowError) as exc:
            errors.append({"row": number, "reason": str(exc), "raw": raw})
            continue
        record = RetailPrediction(
            user=user, is_batch=True, batch_id=batch_uuid,
            reference_record_id=references.get((data["target_date"], data["product_name"])),
            target_date=data["target_date"], product_name=data["product_name"],
            wholesale_min=data["wholesale_min"], wholesale_max=data["wholesale_max"],
            quoted_retail_price=data["quoted_retail_price"], wholesale_mid=float(result["wholesale_mid"]),
            predicted_retail_price=float(result["predicted_retail_price"]),
            expected_band_low=float(result["expected_band_low"]), expected_band_high=float(result["expected_band_high"]),
            verdict=result["verdict"], explanation=result["explanation"], model_version=result["model_version"],
        )
        records.append(record)
        preview.append(result)

    RetailPrediction.objects.bulk_create(records, batch_size=500)
    quoted = [r for r in records if r.quoted_retail_price is not None]
    batch_eval = None
    if quoted:
        residuals = [r.predicted_retail_price - r.quoted_retail_price for r in quoted]
        covered = sum(r.expected_band_low <= r.quoted_retail_price <= r.expected_band_high for r in quoted)
        batch_eval = {"evaluated_count": len(quoted), "mae": sum(map(abs, residuals)) / len(quoted),
                      "rmse": math.sqrt(sum(e * e for e in residuals) / len(quoted)),
                      "band_coverage_pct": 100 * covered / len(quoted)}
    return {"batch_uuid": str(batch_uuid) if records else None, "saved_ids": [r.pk for r in records],
            "predictions": preview, "errors": sorted(errors, key=lambda e: e["row"]),
            "summary_stats": {"total": total, "saved": len(records), "skipped": len(errors)}, "batch_eval": batch_eval}
