from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, StdDev
from django.db.models.functions import ExtractYear

from accounts.decorators import analyst_required
from django.shortcuts import render

from .models import DailyPriceRecord


def home(request):
    counts = DailyPriceRecord.objects.aggregate(
        historical_count=Count("pk", filter=Q(is_fresh_data=False)),
        fresh_count=Count("pk", filter=Q(is_fresh_data=True)),
    )
    return render(request, "analysis/home.html", counts)


@login_required
@analyst_required
def analyst_insights_view(request):
    rows = (DailyPriceRecord.objects.annotate(year=ExtractYear("date"))
            .values("year", "product_name", "is_fresh_data")
            .annotate(records=Count("pk"), volatility=StdDev("markup_pct"),
                      negative_count=Count("pk", filter=Q(is_negative_markup=True)))
            .order_by("-year", "product_name", "is_fresh_data"))
    return render(request, "analysis/analyst_insights.html", {"rows": rows})
