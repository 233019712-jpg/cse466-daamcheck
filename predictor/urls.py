from django.urls import path
from .views import PredictionPage, batch_download_view, batch_predict_view, batch_sample_csv_view, history_view, predict_view

app_name = "predictor"
urlpatterns = [
    path("model-card/", PredictionPage.as_view(extra_context={"title": "Model Card"}), name="model_card"),
    path("", predict_view, name="predict"),
    path("batch/", batch_predict_view, name="batch_predict"),
    path("batch/download/", batch_download_view, name="batch_download"),
    path("batch/sample-csv/", batch_sample_csv_view, name="batch_sample_csv"),
    path("history/", history_view, name="history"),
]
