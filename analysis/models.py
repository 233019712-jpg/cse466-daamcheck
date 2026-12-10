from django.db import models


class DailyPriceRecord(models.Model):
    date = models.DateField(db_index=True)
    product_name = models.CharField(max_length=50, db_index=True)
    measurement = models.CharField(max_length=10, default="kg")
    wholesale_min = models.FloatField()
    wholesale_max = models.FloatField()
    retail_min = models.FloatField()
    retail_max = models.FloatField()
    wholesale_mid = models.FloatField()
    retail_mid = models.FloatField()
    markup_bdt = models.FloatField()
    markup_pct = models.FloatField()
    wholesale_spread = models.FloatField()
    retail_spread = models.FloatField()
    is_inverted_min_spread = models.BooleanField(default=False)
    is_negative_markup = models.BooleanField(default=False)
    is_fresh_data = models.BooleanField(default=False)
    market_name = models.CharField(max_length=100, default="National / DAM Bulletin")

    class Meta:
        unique_together = ("date", "product_name", "is_fresh_data")
        ordering = ["-date", "product_name"]

    def __str__(self):
        return f"{self.product_name} · {self.date}"
