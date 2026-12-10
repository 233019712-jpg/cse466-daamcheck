from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "DaamCheck Admin Portal"
admin.site.site_title = "DaamCheck Admin"
admin.site.index_title = "DaamCheck Operations & Model Audit"
urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("predict/", include("predictor.urls")),
    path("", include("analysis.urls")),
]
