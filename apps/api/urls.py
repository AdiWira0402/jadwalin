from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token

from . import views

app_name = "api"
urlpatterns = [
    path("token/", obtain_auth_token, name="token"),
    path("saya/", views.saya, name="saya"),
    path("ruangan/", views.ruangan, name="ruangan"),
    path("ruang-kosong/", views.ruang_kosong, name="ruang_kosong"),
    path("jadwal-harian/", views.jadwal_harian, name="jadwal_harian"),
    path("booking/", views.booking, name="booking"),
    path("booking/<int:pk>/batal/", views.batal, name="batal"),
    path("konsultasi/", views.konsultasi, name="konsultasi"),
    path("konsultasi/<int:pk>/ambil/", views.ambil_konsultasi, name="ambil_konsultasi"),
    path("asisten/", views.asisten, name="asisten"),
    path("asisten/rencana/<uuid:pk>/<str:aksi>/", views.rencana, name="rencana"),
    path("notifikasi/", views.notifikasi, name="notifikasi"),
]
