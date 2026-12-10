from django.urls import path
from django.views.generic import TemplateView
from django.contrib.auth.views import LogoutView

app_name = "accounts"
urlpatterns = [
    path("login/", TemplateView.as_view(template_name="placeholder.html", extra_context={"title": "Login"}), name="login"),
    path("register/", TemplateView.as_view(template_name="placeholder.html", extra_context={"title": "Register"}), name="register"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
