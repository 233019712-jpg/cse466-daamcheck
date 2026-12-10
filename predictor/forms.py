from datetime import date

from django import forms
from django.core.validators import MinValueValidator, MaxValueValidator

from .ml_engine import PRODUCTS, HIGH, LOW, NORMAL, ESTIMATE

PRODUCT_CHOICES = [(name, name) for name in PRODUCTS]


class BatchUploadForm(forms.Form):
    csv_file = forms.FileField(label="CSV file", widget=forms.FileInput(attrs={"class": "form-control", "accept": ".csv"}))


class SinglePredictionForm(forms.Form):
    product_name = forms.ChoiceField(choices=PRODUCT_CHOICES)
    target_date = forms.DateField(
        validators=[MinValueValidator(date(2015, 1, 1)), MaxValueValidator(date(2035, 12, 31))],
        widget=forms.DateInput(attrs={"type": "date", "min": "2015-01-01", "max": "2035-12-31"}),
    )
    wholesale_min = forms.FloatField(label="Wholesale minimum (BDT/kg)", min_value=.01, max_value=2000)
    wholesale_max = forms.FloatField(label="Wholesale maximum (BDT/kg)", min_value=.01, max_value=2000)
    quoted_retail_price = forms.FloatField(label="Quoted retail price (BDT/kg, optional)", required=False,
                                          min_value=.01, max_value=2500)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-select" if isinstance(field.widget, forms.Select) else "form-control"

    def clean(self):
        data = super().clean()
        low, high = data.get("wholesale_min"), data.get("wholesale_max")
        if low is not None and high is not None and low > high:
            self.add_error("wholesale_max", "Wholesale maximum must be at least the wholesale minimum.")
        return data


class HistoryFilterForm(forms.Form):
    q = forms.CharField(label="Search", required=False)
    product_name = forms.ChoiceField(choices=[("", "All commodities"), *PRODUCT_CHOICES], required=False)
    verdict = forms.ChoiceField(choices=[("", "All verdicts"), *((v, v) for v in (HIGH, LOW, NORMAL, ESTIMATE))], required=False)
    mode = forms.ChoiceField(choices=[("all", "All modes"), ("single", "Single"), ("batch", "Batch")], required=False)
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            small = "form-select form-select-sm" if isinstance(field.widget, forms.Select) else "form-control form-control-sm"
            field.widget.attrs["class"] = small

    def clean(self):
        data = super().clean()
        start, end = data.get("date_from"), data.get("date_to")
        if start and end and start > end:
            raise forms.ValidationError("Start date must be on or before the end date.")
        return data
