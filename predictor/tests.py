from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import RetailPrediction
from .ml_engine import get_model_bundle, predict_single


class PredictionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("buyer")
        cls.other = get_user_model().objects.create_user("other")
        cls.data = dict(product_name="Chickpea", target_date="2026-09-10", wholesale_min=98, wholesale_max=98)

    def test_anonymous_redirect(self):
        for path in ("/predict/", "/predict/history/", "/predict/batch/", "/predict/model-card/"):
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
