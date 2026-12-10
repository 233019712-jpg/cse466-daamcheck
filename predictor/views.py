from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import TemplateView

from analysis.models import DailyPriceRecord
from .forms import HistoryFilterForm, SinglePredictionForm
from .ml_engine import predict_single
from .models import RetailPrediction


class PredictionPage(LoginRequiredMixin, TemplateView):
    template_name = "placeholder.html"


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
    return render(request, "predictor/predict.html", {"form": form, "prediction": prediction})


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
