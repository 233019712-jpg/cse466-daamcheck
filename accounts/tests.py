from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class AccountTests(TestCase):
    def test_registration_creates_selected_profile(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "analyst", "email": "analyst@example.org", "role": "analyst",
            "organization": "Market research", "password1": "Pass-example-531!",
            "password2": "Pass-example-531!", "is_staff": "on", "is_superuser": "on",
        })
        self.assertRedirects(response, reverse("analysis:home"))
        user = get_user_model().objects.get(username="analyst")
        self.assertEqual((user.userprofile.role, user.userprofile.organization), ("analyst", "Market research"))
        self.assertFalse(user.is_superuser or user.is_staff)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))

    def test_general_user_forbidden(self):
        self.client.force_login(get_user_model().objects.create_user("general"))
        self.assertContains(self.client.get("/analysis/analyst-insights/"), "Market Analyst", status_code=403)

    def test_analyst_allowed(self):
        user = get_user_model().objects.create_user("researcher")
        user.userprofile.role = "analyst"
        user.userprofile.save()
        self.client.force_login(user)
        self.assertEqual(self.client.get("/analysis/analyst-insights/").status_code, 200)

    def test_logout_requires_post(self):
        self.client.force_login(get_user_model().objects.create_user("member"))
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("accounts:logout")), reverse("analysis:home"))
        self.assertNotIn("_auth_user_id", self.client.session)
