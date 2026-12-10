from django.urls import path
from .views import PredictionPage

app_name = "predictor"
urlpatterns = [
    path("model-card/", PredictionPage.as_view(extra_context={"title": "Model Card"}), name="model_card"),
    path("", PredictionPage.as_view(extra_context={"title": "Predict"}), name="predict"),
    path("batch/", PredictionPage.as_view(extra_context={"title": "Batch Predict"}), name="batch_predict"),
    path("history/", PredictionPage.as_view(extra_context={"title": "History"}), name="history"),
]
