import math

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Q, StdDev
from django.db.models.functions import ExtractYear

from accounts.decorators import analyst_required
from django.shortcuts import render

from predictor.metadata import read_metadata

from .story import METRICS, MONTHS, PRODUCTS, RAMADAN, YEARS
from .models import DailyPriceRecord


def home(request):
    counts = DailyPriceRecord.objects.aggregate(
        commodities=Count("product_name", distinct=True),
        historical_count=Count("pk", filter=Q(is_fresh_data=False)),
        fresh_count=Count("pk", filter=Q(is_fresh_data=True)),
    )
    metadata = read_metadata()
    winner = metadata.get("winning_model_name")
    fresh = metadata.get("fresh_data_evaluation", {})
    interval = fresh.get("production_date_bootstrap", {}).get("Model MAE", {})
    counts.update(mae=metadata.get("all_model_test_metrics", {}).get(winner, {}).get("MAE"),
                  cv_mae=metadata.get("train_oof_metrics", {}).get(winner, {}).get("MAE"),
                  fresh_mae=interval.get("Estimate"), lower=interval.get("Lower 95%"),
                  upper=interval.get("Upper 95%"), dates=fresh.get("dates"))
    return render(request, "analysis/home.html", counts)


@login_required
@analyst_required
def analyst_insights_view(request):
    rows = (DailyPriceRecord.objects.annotate(year=ExtractYear("date"))
            .values("year", "product_name", "is_fresh_data")
            .annotate(records=Count("pk"), markup_level_std=StdDev("markup_pct"),
                      negative_count=Count("pk", filter=Q(is_negative_markup=True)))
            .order_by("-year", "product_name", "is_fresh_data"))
    for row in rows:
        row["negative_share_pct"] = 100 * row["negative_count"] / row["records"]
    return render(request, "analysis/analyst_insights.html", {"rows": rows})


def clean_float(value):
    return float(value) if value is not None and math.isfinite(value) else None


def chart_json(data, status=200):
    return JsonResponse(data, status=status, json_dumps_params={"allow_nan": False})


def year_records(request):
    year = request.GET.get("year", "All")
    records = DailyPriceRecord.objects.all()
    if year == "All":
        return records
    if year not in YEARS:
        raise ValueError("Choose a year from 2020 to 2026.")
    return records.filter(date__year=int(year))


@require_GET
def price_series_api(request):
    product = request.GET.get("product", "Green Chilli")
    fresh = request.GET.get("include_fresh", "1")
    if product not in (*PRODUCTS, "All") or fresh not in ("0", "1"):
        return chart_json({"error": "Invalid product or fresh-data filter."}, status=400)
    try:
        records = year_records(request)
    except ValueError as exc:
        return chart_json({"error": str(exc)}, status=400)
    if fresh == "0":
        records = records.filter(is_fresh_data=False)
    if product != "All":
        records = records.filter(product_name=product)
    def empty():
        return {k: [] for k in ("dates", *METRICS)}
    series = {}
    for row in records.order_by("product_name", "date", "pk").values("product_name", "date", *METRICS):
        name = row["product_name"]
        if name not in series:
            series[name] = empty()
        series[name]["dates"].append(row["date"].isoformat())
        for key in METRICS:
            series[name][key].append(clean_float(row[key]))
    return chart_json({"series": series} if product == "All" else series.get(product, empty()))


@require_GET
def seasonal_markup_api(request):
    try:
        records = year_records(request)
    except ValueError as exc:
        return chart_json({"error": str(exc)}, status=400)
    scope = request.GET.get("scope", "historical")
    product = request.GET.get("product", "All")
    if scope not in ("historical", "fresh") or product not in (*PRODUCTS, "All"):
        return chart_json({"error": "Unknown scope or commodity."}, status=400)
    records = records.filter(is_fresh_data=(scope == "fresh"))
    if product != "All":
        records = records.filter(product_name=product)
    season = request.GET.get("season", "all")
    if season == "ramadan":
        window = Q()
        for start, end in RAMADAN:
            window |= Q(date__range=(start, end))
        records = records.filter(window)
    elif season in MONTHS:
        records = records.filter(date__month__in=MONTHS[season])
    elif season != "all":
        return chart_json({"error": "Unknown season."}, status=400)
    rows = records.values("product_name").annotate(avg_markup_pct=Avg("markup_pct"), avg_markup_bdt=Avg("markup_bdt"),
                                                  avg_retail_mid=Avg("retail_mid")).order_by("product_name")
    for row in rows:
        for key in ("avg_markup_pct", "avg_markup_bdt", "avg_retail_mid"):
            row[key] = clean_float(row[key])
    return chart_json({"results": list(rows)})


def story_view(request):
    summary = (settings.BASE_DIR / "scripts/eda_summary.txt").read_text(encoding="utf-8").strip().splitlines()
    return render(request, "analysis/story.html", {"years": YEARS, "products": PRODUCTS,
                  "answers": [line.partition(". ")[2] for line in summary if line.strip()]})
