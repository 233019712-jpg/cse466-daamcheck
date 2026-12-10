from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "DaamCheck Admin Portal"
urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("predictor/", include("predictor.urls")),
    path("", include("analysis.urls")),
]
