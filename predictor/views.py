import csv
from io import StringIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from analysis.models import DailyPriceRecord
from .batch_service import process_batch_csv
from .forms import BatchUploadForm, HistoryFilterForm, SinglePredictionForm
from .metadata import read_metadata
from .ml_engine import predict_single
from .models import RetailPrediction


# Real Karwan Bazar records from the 10 Sep 2026 DAM report (data/fresh/fresh_dam_records.csv);
# the quote is that day's published retail midpoint.
SAMPLE_PRESETS = [
    {"product": "Chickpea", "date": "2026-09-10", "wholesale": 98, "quote": 115},
    {"product": "Cucumber", "date": "2026-09-10", "wholesale": 50, "quote": 50},
    {"product": "Garlic Local", "date": "2026-09-10", "wholesale": 75, "quote": 100},
    {"product": "Green Chilli", "date": "2026-09-10", "wholesale": 110, "quote": 120},
    {"product": "Sweet Pumpkin", "date": "2026-09-10", "wholesale": 42, "quote": 50},
]


@require_GET
def model_card_view(request):
    metadata = read_metadata()
    winner = metadata.get("winning_model_name")
    fresh = metadata.get("fresh_data_evaluation", {})
    overall = metadata.get("all_model_test_metrics", {}).get(winner, {})
    historical = {"Overall": overall, **metadata.get("per_commodity_test_metrics", {})}
    observed = {row.get("commodity"): row for row in fresh.get("metrics", [])
                if row.get("model") == winner and row.get("commodity")}
    comparison = [(name, historical.get(name, {}), observed.get(name, {}))
                  for name in dict.fromkeys([*historical, *observed])]
    interval = fresh.get("production_date_bootstrap", {}).get("Model MAE", {})
    coverage = fresh.get("fresh_band_widths_and_coverage", {}).get("Overall", {})
    seasonal = fresh.get("season_matched_train_only", {})
    return render(request, "predictor/model_card.html", {
        "m": metadata, "fresh": fresh, "cv": metadata.get("train_oof_metrics", {}).get(winner, {}),
        "overall": overall, "comparison": comparison, "lower": interval.get("Lower 95%"), "upper": interval.get("Upper 95%"),
        "seasonal": seasonal.get("Sep-Dec 2024", {}), "seasonal_fresh": seasonal.get("Sep-Dec 2026", {}),
        "ablation": fresh.get("test_point_quote_ablation", {}).get("Collapsed minus original", {}),
        "abs_cover": coverage.get("Abs coverage %"), "rel_cover": coverage.get("Rel coverage %"),
    })


@login_required
def batch_predict_view(request):
    form = BatchUploadForm(request.POST, request.FILES) if request.method == "POST" else BatchUploadForm()
    result = None
    if request.method == "POST":
        request.session.pop("last_batch_uuid", None)
        request.session.pop("last_batch_ids", None)
    if request.method == "POST" and form.is_valid():
        try:
            result = process_batch_csv(form.cleaned_data["csv_file"], request.user)
        except ValueError as exc:
            form.add_error("csv_file", str(exc))
        else:
            if result["saved_ids"]:
                request.session["last_batch_uuid"] = result["batch_uuid"]
    return render(request, "predictor/batch_predict.html", {"form": form, "result": result})


@login_required
@require_GET
def batch_download_view(request):
    fields = ["target_date", "product_name", "wholesale_min", "wholesale_max", "wholesale_mid",
              "quoted_retail_price", "predicted_retail_price", "expected_band_low", "expected_band_high",
              "verdict", "model_version", "explanation"]
    batch_uuid = request.session.get("last_batch_uuid")
    records = RetailPrediction.objects.none()
    if batch_uuid:
        records = RetailPrediction.objects.filter(
            batch_id=batch_uuid, user=request.user, is_batch=True
        ).order_by("target_date", "product_name", "pk")

    def stream():
        yield "\ufeff"
        buffer = StringIO()
        writer = csv.writer(buffer)
        writer.writerow(fields)
        yield buffer.getvalue()
        for row in records.values_list(*fields).iterator():
            buffer.seek(0)
            buffer.truncate()
            writer.writerow(row)
            yield buffer.getvalue()

    return StreamingHttpResponse(stream(), content_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="daamcheck_batch_results.csv"'})


@login_required
@require_GET
def batch_sample_csv_view(request):
    sample = """product_name,date,wholesale_min,wholesale_max,quoted_retail_price
Chickpea,2026-09-10,98,98,115
Cucumber,2026-09-10,50,50,50
Garlic Local,2026-09-10,75,75,100
Green Chilli,2026-09-10,110,110,120
Sweet Pumpkin,2026-09-10,42,42,50
"""
    return HttpResponse("\ufeff" + sample, content_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="daamcheck_sample.csv"'})


@login_required
def predict_view(request):
    form = SinglePredictionForm(request.POST if request.method == "POST" else None)
    prediction = None
    if request.method == "POST" and form.is_valid():
        try:
            result = predict_single(**form.cleaned_data)
        except ValueError as exc:
            form.add_error(None, str(exc))
        else:
            warnings = result.pop("warnings")
            reference = DailyPriceRecord.objects.filter(
                date=result["target_date"], product_name=result["product_name"]
            ).order_by("-is_fresh_data").first()
            prediction = RetailPrediction.objects.create(user=request.user, reference_record=reference,
                                                         is_batch=False, **result)
            for warning in warnings:
                messages.warning(request, warning)
            return redirect(reverse("predictor:predict", query={"saved": prediction.pk}))
    elif request.method == "GET" and "saved" in request.GET:
        saved_id = request.GET["saved"]
        if not saved_id.isascii() or not saved_id.isdigit() or len(saved_id) > 19:
            raise Http404
        prediction = get_object_or_404(RetailPrediction, pk=int(saved_id), user=request.user)
    context = {"form": form, "prediction": prediction, "presets": SAMPLE_PRESETS}
    if prediction:
        mid = prediction.wholesale_mid
        context["markups"] = {
            "estimate": 100 * (prediction.predicted_retail_price / mid - 1),
            "quote": None if prediction.quoted_retail_price is None else 100 * (prediction.quoted_retail_price / mid - 1),
            "typical": read_metadata().get("train_median_markup_pct", {}).get(prediction.product_name),
        }
    return render(request, "predictor/predict.html", context)


@login_required
def history_view(request):
    records = RetailPrediction.objects.filter(user=request.user).order_by("-created_at", "-pk")
    form = HistoryFilterForm(request.GET)
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            term = data["q"]
            records = records.filter(Q(product_name__icontains=term) | Q(verdict__icontains=term)
                                     | Q(explanation__icontains=term) | Q(model_version__icontains=term))
        for field in ("product_name", "verdict"):
            if data[field]:
                records = records.filter(**{field: data[field]})
        if data["mode"] in ("batch", "single"):
            records = records.filter(is_batch=data["mode"] == "batch")
        if data["date_from"]:
            records = records.filter(target_date__gte=data["date_from"])
        if data["date_to"]:
            records = records.filter(target_date__lte=data["date_to"])
    else:
        messages.error(request, " ".join(form.non_field_errors()) or "Please correct the highlighted filters.")
        records = records.none()
    page = Paginator(records, 15).get_page(request.GET.get("page"))
    return render(request, "predictor/history.html", {"form": form, "page": page})
