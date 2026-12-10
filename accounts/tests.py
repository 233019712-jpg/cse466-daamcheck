from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import UserProfile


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


class ErrorPageAndAdminTests(TestCase):
    @override_settings(DEBUG=False, ALLOWED_HOSTS=["*"])
    def test_custom_404_page(self):
        response = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "Page not found", status_code=404)

    def test_user_without_profile_gets_403_not_500(self):
        user = get_user_model().objects.create_user("no-profile")
        UserProfile.objects.filter(user=user).delete()
        self.client.force_login(get_user_model().objects.get(pk=user.pk))
        response = self.client.get(reverse("analysis:analyst_insights"))
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "403_role.html")

    def test_admin_changelists_and_profile_inline(self):
        admin_user = get_user_model().objects.create_superuser("site-admin", "admin@example.org", "Admin-pass-531!")
        self.client.force_login(admin_user)
        for name in ("accounts_userprofile", "analysis_dailypricerecord", "predictor_retailprediction"):
            with self.subTest(model=name):
                self.assertEqual(self.client.get(reverse(f"admin:{name}_changelist")).status_code, 200)
        change = self.client.get(reverse("admin:auth_user_change", args=[admin_user.pk]))
        self.assertContains(change, "DaamCheck profile")
        self.assertContains(change, 'name="userprofile-0-role"')
        self.assertEqual(self.client.get(reverse("admin:auth_user_add")).status_code, 200)
