from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "akun"
urlpatterns = [
    path("masuk/", views.LoginView.as_view(), name="login"),
    path("keluar/", auth_views.LogoutView.as_view(), name="logout"),
    path("profil/", views.profil, name="profil"),
    path("password-awal/", views.ganti_password_awal, name="ganti_password_awal"),
    path("jadwal-saya/", views.jadwal_saya, name="jadwal_saya"),
    path("lupa-password/", views.lupa_password, name="lupa_password"),
    path("permintaan-reset/", views.permintaan_reset, name="permintaan_reset"),
    path("permintaan-reset/<int:pk>/", views.proses_reset, name="proses_reset"),
    path("mode/", views.ganti_mode, name="ganti_mode"),
    path("notifikasi/", views.notifikasi, name="notifikasi"),
]
