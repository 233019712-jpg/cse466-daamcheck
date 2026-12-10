from django.conf import settings
from django.db import models


class RetailPrediction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    reference_record = models.ForeignKey("analysis.DailyPriceRecord", on_delete=models.SET_NULL, null=True, blank=True)
    product_name = models.CharField(max_length=50)
    target_date = models.DateField()
    wholesale_min = models.FloatField()
    wholesale_max = models.FloatField()
    wholesale_mid = models.FloatField()
    quoted_retail_price = models.FloatField(null=True, blank=True)
    predicted_retail_price = models.FloatField()
    expected_band_low = models.FloatField()
    expected_band_high = models.FloatField()
    verdict = models.CharField(max_length=50)
    explanation = models.TextField(blank=True)
    model_version = models.CharField(max_length=40, default="v1.0")
    batch_id = models.UUIDField(null=True, blank=True, db_index=True)
    is_batch = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.product_name} · {self.target_date} · {self.verdict}"
