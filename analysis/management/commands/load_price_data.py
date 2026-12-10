import csv
import math
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from analysis.models import DailyPriceRecord
from analysis.story import PRODUCTS


BOUND_FIELDS = ("wholesale_min", "wholesale_max", "retail_min", "retail_max")
PRICE_FIELDS = (*BOUND_FIELDS, "wholesale_mid", "retail_mid", "markup_bdt", "markup_pct")
KEY = ["date", "product_name", "is_fresh_data"]
DEFAULT_SOURCES = [("processed/agriprice_clean.csv", False), ("fresh/fresh_dam_records.csv", True)]


def number(row, name):
    value = float(row[name])
    if not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return value


def parse_row(row, fresh):
    if row.get("product_name") not in PRODUCTS:
        raise ValueError(f"unknown product_name {row.get('product_name')!r}; expected one of {', '.join(PRODUCTS)}")
    prices = {name: number(row, name) for name in BOUND_FIELDS}
    if min(prices.values()) <= 0:
        raise ValueError("prices must be positive BDT/kg values")
    for side in ("wholesale", "retail"):
        if prices[f"{side}_min"] > prices[f"{side}_max"]:
            raise ValueError(f"{side}_min must not exceed {side}_max")
    # Derived columns are optional so a freshly parsed DAM report needs only the four bounds.
    for side in ("wholesale", "retail"):
        key = f"{side}_mid"
        prices[key] = number(row, key) if (row.get(key) or "").strip() else (prices[f"{side}_min"] + prices[f"{side}_max"]) / 2
    prices["markup_bdt"] = (number(row, "markup_bdt") if (row.get("markup_bdt") or "").strip()
                            else prices["retail_mid"] - prices["wholesale_mid"])
    prices["markup_pct"] = (number(row, "markup_pct") if (row.get("markup_pct") or "").strip()
                            else 100 * prices["markup_bdt"] / prices["wholesale_mid"])
    record = DailyPriceRecord(
        date=date.fromisoformat(row["date"]), product_name=row["product_name"],
        measurement=row.get("measurement") or "kg", is_fresh_data=fresh, **prices,
        wholesale_spread=prices["wholesale_max"] - prices["wholesale_min"],
        retail_spread=prices["retail_max"] - prices["retail_min"],
        is_negative_markup=prices["retail_mid"] < prices["wholesale_mid"],
        is_inverted_min_spread=prices["retail_min"] < prices["wholesale_min"],
    )
    if fresh:
        market = (row.get("market_name") or row.get("market") or "").strip()
        if not market:
            raise ValueError("fresh records need a market or market_name column")
        record.market_name = market
    return record


def read_records(path, label, fresh):
    records, seen = [], set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = [name for name in ("date", "product_name", *BOUND_FIELDS) if name not in (reader.fieldnames or [])]
        if missing:
            raise CommandError(f"{label}: missing required columns: {', '.join(missing)}")
        for row in reader:
            try:
                record = parse_row(row, fresh)
            except (ValueError, KeyError, TypeError) as exc:
                raise CommandError(f"{label}, line {reader.line_num}: {exc}") from exc
            key = (record.date, record.product_name)
            if key in seen:
                raise CommandError(f"{label}, line {reader.line_num}: duplicate {record.product_name} on {record.date}")
            seen.add(key)
            records.append(record)
    if not records:
        raise CommandError(f"{label}: no data rows found")
    return records


class Command(BaseCommand):
    help = ("Insert or refresh historical and fresh price records from the project CSVs, or import a newly "
            "collected DAM-format CSV with --fresh-file.")

    def add_arguments(self, parser):
        parser.add_argument("--fresh-file", type=Path, metavar="PATH",
                            help="Import only this CSV as fresh DAM records (columns: date, market, product_name, "
                                 "wholesale_min, wholesale_max, retail_min, retail_max; midpoints and markups optional).")
        parser.add_argument("--dry-run", action="store_true", help="Validate the input and report counts without saving.")

    @transaction.atomic
    def handle(self, *args, **options):
        update_fields = [field.name for field in DailyPriceRecord._meta.fields
                         if not field.primary_key and field.name not in KEY]
        if options["fresh_file"]:
            path = options["fresh_file"]
            if not path.is_absolute() and not path.exists():
                path = settings.BASE_DIR / path
            if not path.is_file():
                raise CommandError(f"Fresh file not found: {options['fresh_file']}")
            sources = [(path, str(options["fresh_file"]), True)]
        else:
            sources = [(settings.BASE_DIR / "data" / source, source, fresh) for source, fresh in DEFAULT_SOURCES]
        for path, label, fresh in sources:
            records = read_records(path, label, fresh)
            existing = DailyPriceRecord.objects.filter(
                is_fresh_data=fresh, date__in={r.date for r in records},
                product_name__in={r.product_name for r in records},
            ).values_list("date", "product_name")
            updated = len({(r.date, r.product_name) for r in records} & set(existing))
            if options["dry_run"]:
                self.stdout.write(f"{label}: {len(records)} valid records ({len(records) - updated} new, "
                                  f"{updated} would update); nothing saved (dry run)")
                continue
            DailyPriceRecord.objects.bulk_create(records, batch_size=500, update_conflicts=True,
                                                 unique_fields=KEY, update_fields=update_fields)
            self.stdout.write(f"{label}: loaded {len(records)} records ({len(records) - updated} new, {updated} updated)")
