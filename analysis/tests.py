import csv
import os
import tempfile
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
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

    def test_fresh_winter_requires_explicit_scope(self):
        url = reverse("analysis:seasonal_markup_api")
        filters = {"year": "2026", "season": "winter", "product": "Green Chilli"}
        self.assertEqual(self.client.get(url, filters).json()["results"], [])
        fresh = self.client.get(url, {**filters, "scope": "fresh"})
        self.assertEqual(fresh.json()["results"], [
            {"product_name": "Green Chilli", "avg_markup_pct": 25, "avg_markup_bdt": 5, "avg_retail_mid": 25}
        ])
        summer = self.client.get(url, {**filters, "scope": "fresh", "season": "monsoon"})
        self.assertEqual(summer.json()["results"], [])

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


class StoryActionAndAnalystTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        values = dict(product_name="Cucumber", wholesale_min=40, wholesale_max=40, retail_min=50, retail_max=50,
                      wholesale_mid=40, retail_mid=50, markup_bdt=10, markup_pct=25, wholesale_spread=0, retail_spread=0)
        DailyPriceRecord.objects.create(date="2023-01-05", **values)
        DailyPriceRecord.objects.create(date="2026-09-10", is_fresh_data=True, market_name="Karwan Bazar", **values)
        cls.analyst = get_user_model().objects.create_user("market-analyst")
        cls.analyst.userprofile.role = "analyst"
        cls.analyst.userprofile.save()

    def test_story_has_storyline_and_audience_actions(self):
        response = self.client.get(reverse("analysis:story"))
        for text in ("1 · Context", "3 · Six findings", "4 · What you should do",
                     "Households", "Mess and hostel managers", "Small grocers"):
            self.assertContains(response, text)

    def test_analyst_chart_data_and_csv_export(self):
        self.client.force_login(self.analyst)
        response = self.client.get(reverse("analysis:analyst_insights"))
        chart = response.context["chart"]["Cucumber"]
        self.assertEqual(chart["year"], [2023, 2026])
        self.assertEqual(chart["source"], ["Historical", "Fresh DAM"])
        self.assertContains(response, 'id="analyst-data"')
        export = self.client.get(reverse("analysis:analyst_insights"), {"format": "csv"})
        self.assertEqual(export["Content-Type"], "text/csv; charset=utf-8")
        rows = list(csv.reader(StringIO(export.content.decode("utf-8-sig"))))
        self.assertEqual(rows[0][:3], ["year", "product_name", "is_fresh_data"])
        self.assertEqual(len(rows), 3)

    def test_analyst_csv_still_requires_analyst_role(self):
        self.client.force_login(get_user_model().objects.create_user("general-reader"))
        self.assertEqual(self.client.get(reverse("analysis:analyst_insights"), {"format": "csv"}).status_code, 403)


class FreshFileLoaderTests(TestCase):
    header = "date,market,product_name,wholesale_min,wholesale_max,retail_min,retail_max\n"

    def write(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def load(self, *args):
        out = StringIO()
        call_command("load_price_data", *args, stdout=out)
        return out.getvalue()

    def test_imports_bounds_only_file_and_derives_markups(self):
        path = self.write(self.header + "2026-12-20,Karwan Bazar,Garlic Local,80,80,90,110\n")
        self.assertIn("1 new, 0 updated", self.load("--fresh-file", path))
        record = DailyPriceRecord.objects.get()
        self.assertTrue(record.is_fresh_data)
        self.assertEqual((record.wholesale_mid, record.retail_mid, record.markup_bdt), (80, 100, 20))
        self.assertAlmostEqual(record.markup_pct, 25)
        self.assertEqual(record.market_name, "Karwan Bazar")
        self.assertIn("0 new, 1 updated", self.load("--fresh-file", path))
        self.assertEqual(DailyPriceRecord.objects.count(), 1)

    def test_dry_run_saves_nothing(self):
        path = self.write(self.header + "2026-12-20,Karwan Bazar,Cucumber,50,50,50,60\n")
        self.assertIn("nothing saved (dry run)", self.load("--fresh-file", path, "--dry-run"))
        self.assertFalse(DailyPriceRecord.objects.exists())

    def test_rejects_bad_rows_with_line_numbers(self):
        cases = {
            "Mango": (self.header + "2026-12-20,Karwan Bazar,Mango,50,50,50,60\n", "line 2: unknown product_name"),
            "inverted": (self.header + "2026-12-20,Karwan Bazar,Cucumber,60,50,50,60\n", "wholesale_min must not exceed"),
            "zero": (self.header + "2026-12-20,Karwan Bazar,Cucumber,0,50,50,60\n", "prices must be positive"),
            "market": (self.header + "2026-12-20,,Cucumber,50,50,50,60\n", "need a market"),
            "duplicate": (self.header + "2026-12-20,Karwan Bazar,Cucumber,50,50,50,60\n" * 2, "line 3: duplicate Cucumber"),
            "columns": ("date,product_name,wholesale_min\n2026-12-20,Cucumber,50\n", "missing required columns"),
        }
        for name, (text, message) in cases.items():
            with self.subTest(name), self.assertRaisesMessage(CommandError, message):
                self.load("--fresh-file", self.write(text))
        self.assertFalse(DailyPriceRecord.objects.exists())

    def test_missing_file(self):
        with self.assertRaisesMessage(CommandError, "Fresh file not found"):
            self.load("--fresh-file", "data/fresh/does_not_exist.csv")
