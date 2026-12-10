import csv
from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from analysis.models import DailyPriceRecord


PRICE_FIELDS = ("wholesale_min", "wholesale_max", "retail_min", "retail_max",
                "wholesale_mid", "retail_mid", "markup_bdt", "markup_pct")
KEY = ["date", "product_name", "is_fresh_data"]


def parse_row(row, fresh):
    prices = {name: float(row[name]) for name in PRICE_FIELDS}
    record = DailyPriceRecord(
        date=date.fromisoformat(row["date"]), product_name=row["product_name"],
        measurement=row.get("measurement", "kg"), is_fresh_data=fresh, **prices,
        wholesale_spread=prices["wholesale_max"] - prices["wholesale_min"],
        retail_spread=prices["retail_max"] - prices["retail_min"],
        is_negative_markup=prices["retail_mid"] < prices["wholesale_mid"],
        is_inverted_min_spread=prices["retail_min"] < prices["wholesale_min"],
    )
    if fresh:
        record.market_name = row.get("market_name") or row["market"]
    return record


class Command(BaseCommand):
    help = "Insert or refresh historical and fresh price records from the project CSVs."

    @transaction.atomic
    def handle(self, *args, **options):
        update_fields = [field.name for field in DailyPriceRecord._meta.fields
                         if not field.primary_key and field.name not in KEY]
        for source, fresh in [("processed/agriprice_clean.csv", False), ("fresh/fresh_dam_records.csv", True)]:
            path = settings.BASE_DIR / "data" / source
            records = []
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                for row in reader:
                    try:
                        records.append(parse_row(row, fresh))
                    except (ValueError, KeyError) as exc:
                        raise CommandError(f"{source}, line {reader.line_num}: {exc}") from exc
            DailyPriceRecord.objects.bulk_create(records, batch_size=500, update_conflicts=True,
                                                 unique_fields=KEY, update_fields=update_fields)
            self.stdout.write(f"{source}: loaded {len(records)} records")
