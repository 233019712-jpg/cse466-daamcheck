from django.db.models import Count, Q
from django.shortcuts import render

from .models import DailyPriceRecord


def home(request):
    counts = DailyPriceRecord.objects.aggregate(
        historical_count=Count("pk", filter=Q(is_fresh_data=False)),
        fresh_count=Count("pk", filter=Q(is_fresh_data=True)),
    )
    return render(request, "analysis/home.html", counts)
