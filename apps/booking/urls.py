from django.urls import path

from . import views

app_name = "booking"
urlpatterns = [
    path("cari/", views.cari, name="cari"),
    path("baru/", views.baru, name="baru"),
    path("riwayat/", views.riwayat, name="riwayat"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/batal/", views.batal, name="batal"),
    path("<int:pk>/hapus/", views.hapus, name="hapus"),
    path("jadwal-tetap/", views.jadwal_tetap, name="jadwal_tetap"),
    path("jadwal-tetap/<uuid:pk>/batal-sisa/", views.batal_sisa, name="batal_sisa"),
    path("jadwal-tetap/<uuid:pk>/setujui/", views.jadwal_setujui, name="jadwal_setujui"),
    path("jadwal-tetap/<uuid:pk>/tolak/", views.jadwal_tolak, name="jadwal_tolak"),
    path("jadwal-tetap/<uuid:pk>/hapus/", views.jadwal_hapus, name="jadwal_hapus"),
    path("konsultasi/", views.konsultasi, name="konsultasi"),
    path("konsultasi/<int:pk>/ambil/", views.ambil_slot, name="ambil_slot"),
    path("slot/", views.slot_saya, name="slot_saya"),
    path("slot/<int:pk>/", views.slot_detail, name="slot_detail"),
    path("slot/<int:pk>/hapus/", views.slot_hapus, name="slot_hapus"),
]
