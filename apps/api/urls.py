from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token

from . import master, views

app_name = "api"
urlpatterns = [
    path("token/", obtain_auth_token, name="token"),
    path("saya/", views.saya, name="saya"),
    path("ruangan/", views.ruangan, name="ruangan"),
    path("ruang-kosong/", views.ruang_kosong, name="ruang_kosong"),
    path("waktu-kosong/", views.waktu_kosong, name="waktu_kosong"),
    path("ruangan/<int:pk>/jadwal/", views.jadwal_ruangan, name="jadwal_ruangan"),
    path("jadwal-harian/", views.jadwal_harian, name="jadwal_harian"),
    path("kelas/", views.daftar_kelas, name="kelas"),
    path("booking/", views.booking, name="booking"),
    path("booking/<int:pk>/batal/", views.batal, name="batal"),
    path("konsultasi/", views.konsultasi, name="konsultasi"),
    path("konsultasi/saya/", views.konsultasi_saya, name="konsultasi_saya"),
    path("konsultasi/<int:pk>/", views.konsultasi_detail, name="konsultasi_detail"),
    path("konsultasi/<int:pk>/ambil/", views.ambil_konsultasi, name="ambil_konsultasi"),
    path("asisten/", views.asisten, name="asisten"),
    path("asisten/rencana/<uuid:pk>/<str:aksi>/", views.rencana, name="rencana"),
    path("notifikasi/", views.notifikasi, name="notifikasi"),
    # aplikasi mobile
    path("versi/", views.versi, name="versi"),
    path("keluar/", views.keluar, name="keluar"),
    path("password/", views.ganti_password, name="password"),
    path("perangkat/", views.perangkat, name="perangkat"),
    path("jadwal/", views.jadwal, name="jadwal"),
    path("riwayat/", views.riwayat, name="riwayat"),
    path("jadwal-tetap/", views.jadwal_tetap, name="jadwal_tetap"),
    path("asisten/kirim/", views.asisten_kirim, name="asisten_kirim"),
    path("asisten/status/", views.asisten_status, name="asisten_status"),
    path("asisten/mode/", views.asisten_mode, name="asisten_mode"),
    path("asisten/hapus/", views.asisten_hapus, name="asisten_hapus"),
    path("jam-kuliah/", views.jam_kuliah, name="jam_kuliah"),
    path("admin/ringkasan/", views.admin_ringkasan, name="admin_ringkasan"),
    path("admin/ringkasan/<str:jenis>/", views.admin_ringkasan_detail, name="admin_ringkasan_detail"),
    path("admin/master/", master.daftar_entitas, name="master_entitas"),
    path("admin/master/<slug:slug>/", master.daftar, name="master_daftar"),
    path("admin/master/<slug:slug>/baru/", master.ubah, name="master_baru"),
    path("admin/master/<slug:slug>/<int:pk>/", master.ubah, name="master_ubah"),
    path("admin/pengajuan/", views.admin_pengajuan, name="admin_pengajuan"),
    path("admin/pengajuan/<uuid:pk>/<str:aksi>/", views.admin_proses, name="admin_proses"),
]
