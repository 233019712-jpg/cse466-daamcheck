from django.urls import path
from .views import PredictionPage

app_name = "predictor"
urlpatterns = [
    path("predict/", PredictionPage.as_view(extra_context={"title": "Predict"}), name="predict"),
    path("batch-predict/", PredictionPage.as_view(extra_context={"title": "Batch Predict"}), name="batch_predict"),
    path("history/", PredictionPage.as_view(extra_context={"title": "History"}), name="history"),
]
