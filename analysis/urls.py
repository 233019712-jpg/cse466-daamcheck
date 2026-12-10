from django.urls import path
from django.views.generic import TemplateView
from .views import analyst_insights_view, home

app_name = "analysis"
urlpatterns = [
    path("analysis/analyst-insights/", analyst_insights_view, name="analyst_insights"),
    path("", home, name="home"),
    path("story/", TemplateView.as_view(template_name="placeholder.html", extra_context={"title": "Story"}), name="story"),
    path("model-card/", TemplateView.as_view(template_name="placeholder.html", extra_context={"title": "Model Card"}), name="model_card"),
]
