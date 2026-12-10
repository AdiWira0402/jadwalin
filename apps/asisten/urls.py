from django.urls import path

from . import views

app_name = "asisten"
urlpatterns = [
    path("", views.chat, name="chat"),
    path("status/", views.status, name="status"),
    path("rencana/<uuid:pk>/setujui/", views.setujui, name="setujui"),
    path("rencana/<uuid:pk>/batal/", views.batal, name="batal"),
    path("mode/", views.ganti_mode, name="ganti_mode"),
    path("hapus/", views.hapus_riwayat, name="hapus_riwayat"),
]
