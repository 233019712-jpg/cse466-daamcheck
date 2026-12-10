from django.test import TestCase
from django.urls import reverse

from .models import DailyPriceRecord


class StoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        values = dict(product_name="Green Chilli", wholesale_min=20, wholesale_max=20,
                      retail_min=25, retail_max=25, wholesale_mid=20, retail_mid=25,
                      markup_bdt=5, markup_pct=25, wholesale_spread=0, retail_spread=0)
        DailyPriceRecord.objects.create(date="2024-03-12", **values)
        DailyPriceRecord.objects.create(date="2026-12-08", is_fresh_data=True, **values)

    def test_home(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["fresh_count"], 1)
        self.assertEqual(response.context["historical_count"], 1)

    def test_story(self):
        response = self.client.get("/analysis/story/")
        for file in ("chart_01_price_trends.png", "chart_02_markup_comparison.png", "chart_03_monthly_seasonality.png",
                     "chart_04_volatility_2024_shock.png", "chart_05_ramadan_and_lag.png", "chart_06_spread_excess_markup.png"):
            self.assertContains(response, file)
        for chart in ("price-series-chart", "seasonal-markup-chart"):
            self.assertContains(response, chart)

    def test_series(self):
        url = reverse("analysis:price_series_api")
        self.assertEqual(self.client.get(url, {"include_fresh":"0"}).json()["dates"], ["2024-03-12"])
        data = self.client.get(url, {"year":"2026", "product":"All"}).json()["series"]["Green Chilli"]
        self.assertEqual(data["retail_mid"], [25])
        self.assertEqual(self.client.post(url).status_code, 405)

    def test_season(self):
        url = reverse("analysis:seasonal_markup_api")
        data = self.client.get(url, {"season":"ramadan"}).json()["results"]
        self.assertEqual(data, [dict(product_name="Green Chilli", avg_markup_bdt=5, avg_markup_pct=25, avg_retail_mid=25)])
        self.assertEqual(self.client.get(url, {"season":"ramadan", "year":"2026"}).json()["results"], [])

    def test_empty_chart_queries(self):
        DailyPriceRecord.objects.all().delete()
        self.assertEqual(self.client.get(reverse("analysis:seasonal_markup_api")).json(), {"results": []})
        data = self.client.get(reverse("analysis:price_series_api")).json()
        self.assertEqual(data, {key: [] for key in ("dates", "retail_mid", "wholesale_mid", "markup_bdt", "markup_pct")})

    def test_invalid_chart_filters(self):
        for name in ("price_series_api", "seasonal_markup_api"):
            url = reverse(f"analysis:{name}")
            for params in ({"year":"2019"}, {"product":"Unknown"}):
                with self.subTest(name=name, params=params):
                    self.assertEqual(self.client.get(url, params).status_code, 400)
        self.assertEqual(self.client.get(reverse("analysis:seasonal_markup_api"), {"scope":"both"}).status_code, 400)
        self.assertEqual(self.client.get(reverse("analysis:price_series_api"), {"include_fresh":"2"}).status_code, 400)

    def test_scope_and_nonfinite_numbers(self):
        DailyPriceRecord.objects.filter(is_fresh_data=True).update(markup_pct=float("inf"))
        url = reverse("analysis:seasonal_markup_api")
        self.assertEqual(self.client.get(url).json()["results"][0]["avg_markup_pct"], 25)
        self.assertIsNone(self.client.get(url, {"scope":"fresh"}).json()["results"][0]["avg_markup_pct"])
        self.assertEqual(self.client.get(reverse("analysis:price_series_api")).json()["markup_pct"], [25, None])
