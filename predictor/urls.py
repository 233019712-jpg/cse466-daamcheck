from django.urls import path
from .views import PredictionPage, history_view, predict_view

app_name = "predictor"
urlpatterns = [
    path("model-card/", PredictionPage.as_view(extra_context={"title": "Model Card"}), name="model_card"),
    path("", predict_view, name="predict"),
    path("batch/", PredictionPage.as_view(extra_context={"title": "Batch Predict"}), name="batch_predict"),
    path("history/", history_view, name="history"),
]
