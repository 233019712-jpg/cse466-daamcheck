from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = "analysis"
urlpatterns = [
    path("", views.home, name="home"),
    path("analysis/analyst-insights/", views.analyst_insights_view, name="analyst_insights"),
    path("analysis/story/", views.story_view, name="story"),
    path("story/", RedirectView.as_view(pattern_name="analysis:story")),
    path("model-card/", RedirectView.as_view(pattern_name="predictor:model_card"), name="model_card"),
    path("analysis/api/price-series/", views.price_series_api, name="price_series_api"),
    path("analysis/api/seasonal-markup/", views.seasonal_markup_api, name="seasonal_markup_api"),
]
