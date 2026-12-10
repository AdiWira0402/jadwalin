from django.contrib import admin
from django.urls import include, path

from apps.core import views as core_views

admin.site.site_header = "Jadwalin - Admin Django"

urlpatterns = [
    path("", include("apps.core.urls")),
    path("akun/", include("apps.akun.urls")),
    path("booking/", include("apps.booking.urls")),
    path("master/", include("apps.master.urls")),
    path("api/v1/", include("apps.api.urls")),
    path("asisten/", include("apps.asisten.urls")),
    path("manifest.webmanifest", core_views.manifest, name="manifest"),
    path("sw.js", core_views.service_worker, name="sw"),
    path("django-admin/", admin.site.urls),
]

handler403 = "apps.core.errors.error_403"
handler404 = "apps.core.errors.error_404"
handler500 = "apps.core.errors.error_500"
