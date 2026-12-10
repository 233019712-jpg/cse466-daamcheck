from django.contrib import admin

from .models import RetailPrediction


@admin.register(RetailPrediction)
class RetailPredictionAdmin(admin.ModelAdmin):
    list_display = ["target_date","product_name","user","predicted_retail_price","verdict","is_batch"]
    list_filter = ["is_batch","verdict","product_name","model_version"]
    search_fields = ["user__username","product_name"]
    date_hierarchy = "target_date"
    raw_id_fields = ["user", "reference_record"]
