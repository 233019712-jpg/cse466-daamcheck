from django.contrib import admin

from .models import DailyPriceRecord


@admin.register(DailyPriceRecord)
class DailyPriceRecordAdmin(admin.ModelAdmin):
    list_display = ["date","product_name","wholesale_mid","retail_mid","is_fresh_data","market_name"]
    list_filter = ["is_fresh_data","product_name","is_negative_markup","is_inverted_min_spread"]
    search_fields = ["product_name","market_name"]
    date_hierarchy = "date"
