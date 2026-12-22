from unittest.mock import patch
import csv
from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import RetailPrediction
from .ml_engine import PRODUCTS, get_model_bundle, predict_single


class PredictionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("buyer")
        cls.other = get_user_model().objects.create_user("other")
        cls.data = dict(product_name="Chickpea", target_date="2026-09-10", wholesale_min=98, wholesale_max=98)

    def test_anonymous_redirect(self):
        for path in ("/predict/", "/predict/history/", "/predict/batch/"):
            self.assertRedirects(self.client.get(path), reverse("accounts:login") + "?next=" + path)

    def test_inverted_bounds(self):
        self.client.force_login(self.user)
        response = self.client.post("/predict/", {**self.data, "wholesale_max": 90})
        self.assertContains(response, "Wholesale maximum must be at least")
        self.assertFalse(RetailPrediction.objects.exists())

    def test_verdict_without_leakage(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.post("/predict/", self.data).status_code, 302)
        first = RetailPrediction.objects.get(user=self.user)
        self.assertIsNone(first.quoted_retail_price)
        self.assertEqual(first.verdict, "Estimated (No Quote Provided)")
        for quote, verdict in [(2500, "Higher Than Usual"), (first.predicted_retail_price, "Within Normal Range"),
                               (.01, "Lower Than Usual")]:
            response = self.client.post("/predict/", {**self.data, "quoted_retail_price": quote}, follow=True)
            self.assertContains(response, verdict)
            record = RetailPrediction.objects.latest("pk")
            self.assertEqual(record.user, self.user)
            self.assertEqual(record.predicted_retail_price, first.predicted_retail_price)
            self.assertEqual(record.verdict, verdict)

    def test_history_is_private(self):
        self.client.force_login(self.other)
        self.client.post("/predict/", self.data)
        self.client.force_login(self.user)
        self.client.post("/predict/", {**self.data, "product_name": "Cucumber"})
        response = self.client.get("/predict/history/")
        self.assertEqual([r.user_id for r in response.context["page"]], [self.user.pk])

    def test_saved_result_refresh_and_ownership(self):
        self.client.force_login(self.user)
        response = self.client.post("/predict/", self.data)
        prediction = RetailPrediction.objects.get()
        url = f"/predict/?saved={prediction.pk}"
        self.assertRedirects(response, url, fetch_redirect_response=False)
        self.assertContains(self.client.get(url), "Point quote entered")
        self.assertEqual(self.client.get(url).context["prediction"], prediction)
        self.assertEqual(RetailPrediction.objects.count(), 1)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_invalid_history_dates(self):
        self.client.force_login(self.user)
        response = self.client.get("/predict/history/", {"date_from": "2026-12-10", "date_to": "2026-12-09"})
        self.assertContains(response, "Start date must be on or before")
        self.assertContains(self.client.get("/predict/history/", {"date_to": "invalid"}), "Enter a valid date")

    def test_invalid_inputs_and_nonfinite_prediction(self):
        self.client.force_login(self.user)
        for key, value in [("wholesale_min", "NaN"), ("quoted_retail_price", "inf"),
                           ("wholesale_max", 2001), ("target_date", "2036-01-01"), ("target_date", "2014-12-31")]:
            response = self.client.post("/predict/", {**self.data, key: value})
            self.assertIn(key, response.context["form"].errors)
        with patch.object(get_model_bundle()[0], "predict", return_value=[float("nan")]):
            self.assertContains(self.client.post("/predict/", self.data), "non-finite price")
        self.assertFalse(RetailPrediction.objects.exists())

    def test_optional_quote_casts_and_advisories(self):
        for quote in [None, "  ", float("nan")]:
            result = predict_single("Chickpea", self.data["target_date"], "800", "800", quote)
            self.assertIsNone(result["quoted_retail_price"])
            self.assertIsInstance(result["wholesale_min"], float)
            self.assertEqual(len(result["warnings"]), 3)


class BatchPredictionTests(TestCase):
    header = "product_name,date,wholesale_min,wholesale_max,quoted_retail_price"
    valid = ["Green Chili,2026-09-10,110,110,120", "Cucumber,2026-09-10,50,50,NaN"]

    def setUp(self):
        self.user = get_user_model().objects.create_user("batch-buyer")
        self.client.force_login(self.user)

    def upload(self, lines):
        file = SimpleUploadedFile("prices.csv", "\n".join(lines).encode("utf-8-sig"))
        return self.client.post(reverse("predictor:batch_predict"), {"csv_file": file})

    def download(self):
        response = self.client.get(reverse("predictor:batch_download"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        payload = b"".join(response.streaming_content)
        self.assertTrue(payload.startswith(b"\xef\xbb\xbf"))
        return list(csv.DictReader(StringIO(payload.decode("utf-8-sig"))))

    def test_valid_upload_metrics_and_download(self):
        response = self.upload([self.header, *self.valid])
        self.assertContains(response, "Download Audit Results CSV")
        records = RetailPrediction.objects.filter(user=self.user, is_batch=True)
        self.assertEqual(records.count(), 2)
        quoted = records.get(product_name="Green Chilli")
        self.assertIsNone(records.get(product_name="Cucumber").quoted_retail_price)
        metrics = response.context["result"]["batch_eval"]
        self.assertEqual(metrics["evaluated_count"], 1)
        self.assertAlmostEqual(metrics["mae"], abs(quoted.predicted_retail_price - 120))
        self.assertAlmostEqual(metrics["rmse"], metrics["mae"])
        self.assertEqual(metrics["band_coverage_pct"], 100 * (quoted.expected_band_low <= 120 <= quoted.expected_band_high))
        self.assertEqual([r["product_name"] for r in self.download()], ["Cucumber", "Green Chilli"])

    def test_all_invalid_rows_clear_previous_download_but_keep_history(self):
        self.upload([self.header, *self.valid])
        previous = self.client.session["last_batch_uuid"]
        response = self.upload([self.header, "Cucumber,2026-09-10,65,50,70"])
        self.assertEqual(response.context["result"]["summary_stats"], {"total": 1, "saved": 0, "skipped": 1})
        self.assertNotIn("last_batch_uuid", self.client.session)
        self.assertEqual(self.download(), [])
        self.assertEqual(RetailPrediction.objects.filter(user=self.user, batch_id=previous).count(), 2)

    def test_mixed_upload(self):
        response = self.upload([self.header, *self.valid, "Chickpea,2026-09-10,150,100,", "Mango,2026-09-10,50,60,"])
        self.assertContains(response, "Row 4")
        self.assertContains(response, "Row 5")
        self.assertContains(response, "Mango")
        self.assertEqual(response.context["result"]["summary_stats"], {"total": 4, "saved": 2, "skipped": 2})
        self.assertEqual(RetailPrediction.objects.count(), 2)

    def test_missing_header(self):
        response = self.upload(["product_name,wholesale_max", "Chickpea,110"])
        self.assertContains(response, "Missing required columns: date, wholesale_min")
        self.assertFalse(RetailPrediction.objects.exists())

    def test_download_rechecks_ownership(self):
        self.upload([self.header, *self.valid])
        batch_uuid = self.client.session["last_batch_uuid"]
        self.client.force_login(get_user_model().objects.create_user("different-buyer"))
        session = self.client.session
        session["last_batch_uuid"] = batch_uuid
        session.save()
        self.assertEqual(self.download(), [])

    def test_sample_and_limits(self):
        with patch("pathlib.Path.open", side_effect=AssertionError("Unexpected disk read")):
            response = self.client.get(reverse("predictor:batch_sample_csv"))
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        lines = response.content.decode("utf-8-sig").splitlines()
        self.assertEqual(lines[0], self.header)
        self.assertEqual(len(lines), 6)
        response = self.upload([self.header] + self.valid * 1000 + self.valid[:1])
        self.assertContains(response, "at most 2000")
        self.assertFalse(RetailPrediction.objects.exists())

    def test_strict_dates_and_casefolded_names(self):
        response = self.upload([self.header.upper(), "", "green chili,05/06/2026,100,100,",
                                " green CHILI ,2026-06-05,100,100,"])
        self.assertContains(response, "Row 3")
        self.assertContains(response, "Date must be in YYYY-MM-DD format")
        self.assertContains(response, "Point quote entered")
        self.assertEqual(RetailPrediction.objects.get().product_name, "Green Chilli")

    def test_latest_batch_and_failed_reupload(self):
        self.upload([self.header, *self.valid])
        first = self.client.session["last_batch_uuid"]
        self.upload([self.header, self.valid[1]])
        self.assertNotEqual(first, self.client.session["last_batch_uuid"])
        self.assertEqual([r["product_name"] for r in self.download()], ["Cucumber"])
        self.upload(["wrong,columns"])
        self.assertNotIn("last_batch_uuid", self.client.session)
        self.assertEqual(self.download(), [])


class ModelCardTests(TestCase):
    def test_public_model_card(self):
        from .metadata import read_metadata
        m = read_metadata()
        score = m["all_model_test_metrics"][m["winning_model_name"]]["MAE"]
        response = self.client.get("/predict/model-card/")
        self.assertContains(response, f"{score:.2f}")
        self.assertContains(response, m["winning_model_name"])
        self.assertContains(response, "fresh_vs_test_comparison.png")

    def test_model_card_missing_optional_metadata(self):
        with patch("predictor.views.read_metadata", return_value={}):
            response = self.client.get(reverse("predictor:model_card"))
        self.assertContains(response, "N/A")

    def test_card_uses_archived_train_only_results(self):
        from .metadata import read_metadata
        meta = read_metadata()
        winner = meta["winning_model_name"]
        response = self.client.get(reverse("predictor:model_card"))
        rows = {name:(old, fresh) for name, old, fresh in response.context["comparison"]}
        self.assertEqual(rows["Overall"][0], meta["all_model_test_metrics"][winner])
        for product, metrics in meta["per_commodity_test_metrics"].items():
            self.assertEqual(rows[product][0], metrics)
        self.assertContains(response, "6.711")
        self.assertContains(response, "Fresh MAPE (%)")
        self.assertContains(response, "n = 13 dates, 65 rows")


class TrainingRangeWarningTests(TestCase):
    RANGE = "outside the"

    def range_warnings(self, low, high, day="2025-05-01"):
        return [w for w in predict_single("Chickpea", day, low, high)["warnings"] if self.RANGE in w]

    def test_fallback_uses_train_split_range_when_db_is_empty(self):
        warnings = self.range_warnings(110, 115)
        self.assertEqual(len(warnings), 1)
        self.assertIn("train-split (2020–Jun 2024) range", warnings[0])

    def test_full_history_range_prevents_false_warning(self):
        call_command("load_price_data", stdout=StringIO())
        for day in ("2025-05-01", "2026-09-10"):
            with self.subTest(day=day):
                self.assertEqual(self.range_warnings(110, 115, day), [])
        warnings = self.range_warnings(130, 130)
        self.assertEqual(len(warnings), 1)
        self.assertIn("full 2020–2025 historical wholesale range (56.5–127.5 BDT/kg)", warnings[0])


class ExplanationAndPresetTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("context-buyer")
        self.client.force_login(self.user)

    def test_explanation_has_markup_context_and_disclaimer(self):
        typical = get_model_bundle()[1]["train_median_markup_pct"]["Chickpea"]
        result = predict_single("Chickpea", "2026-09-10", 98, 98, 115)
        implied = 100 * (115 / 98 - 1)
        self.assertIn(f"median {typical:.1f}% above wholesale", result["explanation"])
        self.assertIn(f"implies a {implied:.1f}% markup, {implied - typical:+.1f} percentage points", result["explanation"])
        self.assertIn("not financial, legal or regulatory advice", result["explanation"])
        self.assertNotIn("Your quote", predict_single("Chickpea", "2026-09-10", 98, 98)["explanation"])

    def test_result_card_shows_markup_comparison(self):
        response = self.client.post("/predict/", {"product_name": "Garlic Local", "target_date": "2026-09-10",
                                                  "wholesale_min": 75, "wholesale_max": 75, "quoted_retail_price": 100},
                                    follow=True)
        markups = response.context["markups"]
        self.assertAlmostEqual(markups["quote"], 100 * (100 / 75 - 1))
        self.assertEqual(markups["typical"], get_model_bundle()[1]["train_median_markup_pct"]["Garlic Local"])
        self.assertContains(response, "Historical median for Garlic Local")

    def test_five_real_presets_match_fresh_records(self):
        response = self.client.get("/predict/")
        presets = response.context["presets"]
        self.assertEqual([p["product"] for p in presets], list(PRODUCTS))
        text = (settings.BASE_DIR / "data/fresh/fresh_dam_records.csv").read_text(encoding="utf-8-sig")
        fresh = {(r["product_name"], r["date"]): r for r in csv.DictReader(StringIO(text))}
        for preset in presets:
            row = fresh[(preset["product"], preset["date"])]
            self.assertEqual(float(row["wholesale_min"]), preset["wholesale"])
            self.assertEqual(float(row["retail_mid"]), preset["quote"])
        self.assertContains(response, 'class="btn btn-outline-secondary btn-sm sample"', count=5)
