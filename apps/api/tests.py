"""Tes API untuk aplikasi mobile Flutter (v3.2)."""
from datetime import timedelta
from unittest import mock

from django.test import override_settings

from apps.akun.models import Notifikasi, Perangkat
from apps.booking.models import JadwalTetap, StatusBooking
from apps.booking.tests import DasarTes
from apps.core import waktu


class ApiMobileTes(DasarTes):
    def masuk(self, username):
        token = self.client.post("/api/v1/token/", {"username": username, "password": "rahasia-123"}).json()["token"]
        return {"HTTP_AUTHORIZATION": f"Token {token}"}

    def test_versi_tanpa_login_dan_saya(self):
        self.assertEqual(self.client.get("/api/v1/versi/").status_code, 200)
        r = self.client.get("/api/v1/saya/", **self.masuk("dosen")).json()
        self.assertEqual(r["role"], "DOSEN")
        self.assertEqual(r["mata_kuliah_terkait"][0]["mata_kuliah"], "Basis Data")
        self.assertFalse(r["adalah_admin"])

    def test_korti_ajukan_jadwal_tetap_lalu_admin_setujui_dari_hp(self):
        h = self.masuk("korti")
        senin = waktu.senin_dari(waktu.hari_ini()) + timedelta(days=7)
        r = self.client.post("/api/v1/jadwal-tetap/", {"ruangan": self.r101.pk, "tanggal_mulai": senin.isoformat(),
                             "jam_mulai": "13:00", "jam_selesai": "15:00", "keperluan": "Kerja kelompok",
                             "jumlah_minggu": 2}, **h)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["status"], StatusBooking.MENUNGGU)
        # korti biasa tidak boleh membuka menu admin
        self.assertEqual(self.client.get("/api/v1/admin/ringkasan/", **h).status_code, 403)
        ha = self.masuk("admin")
        self.assertEqual(self.client.get("/api/v1/admin/ringkasan/", **ha).json()["pengajuan_menunggu"], 1)
        for jenis in ["booking", "ruangan", "antrean", "reset", "pengguna"]:
            d = self.client.get(f"/api/v1/admin/ringkasan/{jenis}/", **ha)
            self.assertEqual(d.status_code, 200, d.content)
            self.assertIn("item", d.json())
        self.assertTrue(any(i["ket"] != "0" for i in self.client.get("/api/v1/admin/ringkasan/pengguna/", **ha).json()["item"]))
        self.assertEqual(self.client.get("/api/v1/admin/ringkasan/booking/", **h).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/jam-kuliah/", **h).status_code, 200)
        daftar = self.client.get("/api/v1/admin/pengajuan/", **ha).json()
        self.assertEqual(daftar[0]["jumlah_pertemuan"], 2)
        r = self.client.post(f"/api/v1/admin/pengajuan/{daftar[0]['id']}/setujui/", **ha)
        self.assertEqual(r.json()["status"], StatusBooking.AKTIF)
        self.assertTrue(Notifikasi.objects.filter(user=self.korti, judul__contains="disetujui").exists())
        jadwal = self.client.get(f"/api/v1/jadwal/?dari={senin}&sampai={senin + timedelta(days=13)}", **h).json()
        self.assertEqual(len(jadwal["jadwal"]), 2)

    def test_tolak_wajib_alasan(self):
        j, _ = self.s.buat_jadwal_tetap(self.korti, self.r101, self.besok + timedelta(days=7),
                                        *map(waktu.parse_jam, ["13:00", "15:00"]),
                                        __import__("apps.booking.services", fromlist=["x"]).DetailBooking("Rapat"),
                                        jumlah_minggu=1)
        ha = self.masuk("admin")
        self.assertEqual(self.client.post(f"/api/v1/admin/pengajuan/{j.pk}/tolak/", **ha).status_code, 400)
        r = self.client.post(f"/api/v1/admin/pengajuan/{j.pk}/tolak/", {"alasan": "Ruang dipakai ujian"}, **ha)
        self.assertEqual(r.json()["status"], StatusBooking.DITOLAK)

    def test_ganti_password_riwayat_dan_keluar(self):
        h = self.masuk("mhs")
        self.assertEqual(self.client.post("/api/v1/password/", {"lama": "salah", "baru": "baru-123"}, **h).status_code, 400)
        self.assertEqual(self.client.post("/api/v1/password/", {"lama": "rahasia-123", "baru": "baru-123"}, **h).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/riwayat/", **h).json()["booking"], [])
        self.client.post("/api/v1/perangkat/", {"token": "tok-hp-1"}, **h)
        self.assertTrue(Perangkat.objects.filter(user=self.mhs, token="tok-hp-1").exists())
        self.client.post("/api/v1/keluar/", {"token_perangkat": "tok-hp-1"}, **h)
        self.assertFalse(Perangkat.objects.exists())
        self.assertEqual(self.client.get("/api/v1/saya/", **h).status_code, 401)   # token sudah dihapus

    @override_settings(FCM_KREDENSIAL='{"x": 1}')
    def test_notifikasi_mengirim_push_setelah_commit(self):
        Perangkat.objects.create(user=self.mhs, token="tok")
        with mock.patch("apps.akun.push.kirim_ke_token", return_value=True) as kirim, \
                mock.patch("threading.Thread") as thread:
            thread.side_effect = lambda target, daemon: mock.Mock(start=target)
            with self.captureOnCommitCallbacks(execute=True):
                Notifikasi.kirim([self.mhs], "Jadwal dipindah", "Basis Data pindah ke Rabu")
        kirim.assert_called_once_with("tok", "Jadwal dipindah", "Basis Data pindah ke Rabu", "")

    def test_asisten_status_tanpa_proses(self):
        r = self.client.get("/api/v1/asisten/status/", **self.masuk("mhs")).json()
        self.assertFalse(r["proses"])
        self.assertEqual(r["kuota"]["sisa"], r["kuota"]["total"])
