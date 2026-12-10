"""Exercise the grading demo through HTTP, the bundled CSVs and the real model."""
import csv
import json
import re
from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase

from analysis.models import DailyPriceRecord
from predictor.metadata import read_metadata
from predictor.models import RetailPrediction


class GradingJourneyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_price_data", stdout=StringIO())

    def test_loader_reuses_existing_records(self):
        before = list(DailyPriceRecord.objects.order_by("pk").values_list("pk", flat=True))
        call_command("load_price_data", stdout=StringIO())
        self.assertEqual(DailyPriceRecord.objects.filter(is_fresh_data=False).count(), 8891)
        self.assertEqual(DailyPriceRecord.objects.filter(is_fresh_data=True).count(), 65)
        self.assertEqual(list(DailyPriceRecord.objects.order_by("pk").values_list("pk", flat=True)), before)

    def test_general_user_grading_journey(self):
        password = "Market-demo-2026!"
        response = self.client.post("/accounts/register/", {
            "username": "demo-buyer", "email": "buyer@example.org", "role": "general",
            "password1": password, "password2": password,
        })
        self.assertRedirects(response, "/")
        buyer = get_user_model().objects.get(username="demo-buyer")
        self.assertEqual(self.client.session["_auth_user_id"], str(buyer.pk))
        self.assertEqual(buyer.userprofile.role, "general")
        self.assertEqual(self.client.get("/analysis/analyst-insights/").status_code, 403)

        response = self.client.post("/predict/", {
            "product_name": "Chickpea", "target_date": "2026-09-10",
            "wholesale_min": 98, "wholesale_max": 98, "quoted_retail_price": 115,
        }, follow=True)
        single = RetailPrediction.objects.get(user=buyer, is_batch=False)
        self.assertEqual(response.redirect_chain, [(f"/predict/?saved={single.pk}", 302)])
        self.assertEqual(response.context["prediction"], single)
        self.assertEqual(single.model_version, read_metadata()["model_version"])
        self.assertTrue(single.reference_record.is_fresh_data)

        path = settings.BASE_DIR / "data/fresh/fresh_demo_batch_upload.csv"
        with path.open("rb") as upload:
            response = self.client.post("/predict/batch/", {"csv_file": upload})
        self.assertEqual(response.context["result"]["summary_stats"], {"total": 65, "saved": 65, "skipped": 0})
        batch = RetailPrediction.objects.filter(user=buyer, is_batch=True, batch_id=self.client.session["last_batch_uuid"])
        self.assertEqual(batch.count(), 65)
        self.assertEqual(batch.filter(reference_record__is_fresh_data=True).count(), 65)
        download = self.client.get("/predict/batch/download/")
        self.assertEqual(download.status_code, 200)
        payload = b"".join(download.streaming_content)
        self.assertTrue(payload.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.DictReader(StringIO(payload.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 65)
        self.assertCountEqual([(r["target_date"], r["product_name"]) for r in rows],
                              [(r.target_date.isoformat(), r.product_name) for r in batch])

        filters = {"q": "Chickpea", "product_name": "Chickpea", "mode": "batch", "date_from": "2026-09-01"}
        page = self.client.get("/predict/history/", filters).context["page"]
        self.assertEqual(page.paginator.count, 13)
        self.assertTrue(all(r.is_batch and r.product_name == "Chickpea" and r.user_id == buyer.pk for r in page))
        other = Client()
        other.force_login(get_user_model().objects.create_user("other-buyer"))
        self.assertEqual(other.get("/predict/history/").context["page"].paginator.count, 0)
        self.assertEqual(other.get(f"/predict/?saved={single.pk}").status_code, 404)

        for url in ["/analysis/story/", "/predict/model-card/"]:
            self.assertEqual(self.client.get(url).status_code, 200)
        for url, key in [("/analysis/api/price-series/", "dates"), ("/analysis/api/seasonal-markup/", "results")]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            data = response.json()
            json.dumps(data, allow_nan=False)
            self.assertTrue(data[key])
        self.assertRedirects(self.client.post("/accounts/logout/"), "/")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.get("/predict/history/"), "/accounts/login/?next=/predict/history/")

    def test_registration_enforces_rendered_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        url = "/accounts/register/"
        form = client.get(url)
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', form.content.decode())
        self.assertIsNotNone(token, "Registration form must render a CSRF token")
        data = {"username": "csrf-buyer", "email": "csrf@example.org", "role": "general",
                "password1": "Market-demo-2026!", "password2": "Market-demo-2026!"}
        self.assertEqual(client.post(url, data).status_code, 403)
        self.assertFalse(get_user_model().objects.filter(username="csrf-buyer").exists())
        self.assertRedirects(client.post(url, {**data, "csrfmiddlewaretoken": token.group(1)}), "/")
        self.assertIn("_auth_user_id", client.session)
