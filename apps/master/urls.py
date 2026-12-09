from django.urls import path

from . import views

app_name = "master"
urlpatterns = [
    path("", views.index, name="index"),
    path("impor/<slug:slug>/", views.impor, name="impor"),
    path("ekspor/<slug:slug>/", views.ekspor, name="ekspor"),
    path("<slug:slug>/", views.daftar, name="daftar"),
    path("<slug:slug>/tambah/", views.ubah, name="tambah"),
    path("<slug:slug>/aksi/", views.aksi_massal, name="aksi"),
    path("<slug:slug>/<int:pk>/", views.ubah, name="ubah"),
    path("<slug:slug>/<int:pk>/hapus/", views.hapus, name="hapus"),
]
