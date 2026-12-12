"""Tes impor v1.1: nama file bebas, urutan otomatis, simpan yang valid, riwayat + batalkan."""
from django.urls import reverse

from apps.akademik.models import Kelas
from apps.akun.models import Role, User
from apps.booking.models import Ruangan
from apps.booking.tests import DasarTes
from django.core.files.uploadedfile import SimpleUploadedFile

from .importer import Importer, batalkan_impor, kenali_format
from .models import RiwayatImpor


class ImporV11Tes(DasarTes):
    def test_jenis_dikenali_dari_judul_kolom(self):
        self.assertEqual(kenali_format("data mahasiswa.csv", "nama,nim,kelas\n").nama_file, "users.csv")
        self.assertEqual(kenali_format("x.csv", "nama,gedung,kapasitas\n").nama_file, "ruangan.csv")
        self.assertEqual(kenali_format("x.csv", "kode,prodi,angkatan,label\n").nama_file, "kelas.csv")
        self.assertIsNone(kenali_format("x.csv", "foo,bar\n"))

    def test_urutan_otomatis_kelas_dulu_baru_users(self):
        # users diunggah duluan dan memakai kelas yang baru ada di file kedua
        h = Importer(self.admin, dry_run=False).jalankan({
            "mhs.csv": "nama,nim,kelas\nAyu,2601,SI-2026-B\n",
            "kelasbaru.csv": "kode,prodi,angkatan,label\nSI-2026-B,SI,2026,B\n"})
        self.assertFalse(h.error, h.error)
        u = User.objects.get(username="2601")
        self.assertEqual((u.role, u.kelas.kode), (Role.MAHASISWA, "SI-2026-B"))

    def test_login_dengan_minimal_kolom_dan_role_wajib_kalau_tanpa_kelas(self):
        h = Importer(self.admin, dry_run=True, sebagian=True).jalankan({"u.csv": "nama,nomor_induk,role\nX,99,\n"})
        self.assertTrue(h.gagal)
        self.assertIn("Saran", h.error[0])

    def test_simpan_yang_valid_saja_lalu_batalkan(self):
        r = Ruangan.objects.get(nama="R101")
        isi = "nama,gedung,kapasitas\nR501,C,30\nR502,C,abc\nR101,A,99\n"
        h = Importer(self.admin, dry_run=False, sebagian=True).jalankan({"ruang.csv": isi})
        self.assertTrue(h.disimpan)
        self.assertEqual((h.jumlah_valid, len(h.gagal)), (2, 1))
        self.assertTrue(Ruangan.objects.filter(nama="R501").exists())
        r.refresh_from_db()
        self.assertEqual(r.kapasitas, 99)
        riwayat = RiwayatImpor.objects.get(pk=h.riwayat_id)
        batalkan_impor(riwayat, self.admin)
        self.assertFalse(Ruangan.objects.filter(nama="R501").exists())
        r.refresh_from_db()
        self.assertEqual(r.kapasitas, 40)
        with self.assertRaises(ValueError):
            batalkan_impor(riwayat, self.admin)

    def test_batalkan_impor_yang_berisi_hapus(self):
        # Dulu error 500: pk objek yang dihapus tercatat 'None' sehingga batalkan gagal.
        Importer(self.admin, dry_run=False).jalankan({"r.csv": "nama,gedung,kapasitas\nR601,C,30\n"})
        h = Importer(self.admin, dry_run=False).jalankan(
            {"r.csv": "nama,gedung,kapasitas,aksi\nR601,C,30,HAPUS\nR602,C,30,\n"})
        self.assertTrue(h.disimpan)
        pesan = batalkan_impor(RiwayatImpor.objects.get(pk=h.riwayat_id), self.admin)
        self.assertFalse(Ruangan.objects.filter(nama__in=["R601", "R602"]).exists())
        self.assertTrue(any("tidak bisa dikembalikan" in p for p in pesan))

    def test_halaman_impor_pratinjau_simpan_valid_unduh_gagal(self):
        self.client.force_login(self.admin)
        url = reverse("master:impor", args=["paket"])
        f = SimpleUploadedFile("data apa saja.csv", b"nama,gedung,kapasitas\nR601,D,20\nR602,D,xx\n")
        resp = self.client.post(url, {"langkah": "pratinjau", "berkas": [f]})
        self.assertContains(resp, "valid saja")
        self.assertFalse(Ruangan.objects.filter(nama="R601").exists())
        resp = self.client.get(reverse("master:unduh_gagal"))
        self.assertIn("R602", resp.content.decode())
        resp = self.client.post(url, {"langkah": "simpan", "mode": "valid"})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(Ruangan.objects.filter(nama="R601").exists())
        self.assertContains(self.client.get(reverse("master:riwayat_impor")), "Batalkan impor")
        r = RiwayatImpor.objects.first()
        self.client.post(reverse("master:batalkan_impor", args=[r.pk]))
        self.assertFalse(Ruangan.objects.filter(nama="R601").exists())

    def test_template_dan_excel(self):
        import io

        from openpyxl import Workbook

        self.client.force_login(self.admin)
        resp = self.client.get(reverse("master:template", args=["users.csv"]))
        self.assertIn("username,password,nama", resp.content.decode("utf-8-sig"))
        wb = Workbook()
        wb.active.append(["kode", "prodi", "angkatan", "label"])
        wb.active.append(["SI-2027-A", "SI", 2027, "A"])
        buf = io.BytesIO()
        wb.save(buf)
        f = SimpleUploadedFile("kelas.xlsx", buf.getvalue())
        self.client.post(reverse("master:impor", args=["paket"]), {"langkah": "pratinjau", "berkas": [f]})
        self.client.post(reverse("master:impor", args=["paket"]), {"langkah": "simpan", "mode": "semua"})
        self.assertTrue(Kelas.objects.filter(angkatan=2027, label="A").exists())

    def test_alat_ai_banyak_file(self):
        from apps.asisten.alat import AjukanImpor

        alat = AjukanImpor()
        rencana = alat.siapkan(self.admin, {"file": [
            {"nama_file": "users.csv", "isi_csv": "nama,nim,kelas\nBudi,2602,SI-2026-C\n"},
            {"nama_file": "kelas.csv", "isi_csv": "kode,prodi,angkatan,label\nSI-2026-C,SI,2026,C\n"}]})
        pesan, _ = alat.eksekusi(self.admin, rencana["data"])
        self.assertIn("2 perubahan", pesan)
        with self.assertRaises(ValueError):
            alat.siapkan(self.admin, {"file": [{"nama_file": "r.csv", "isi_csv": "nama,gedung,kapasitas\nR9,A,x\nR8,A,5\n"}]})
        rencana = alat.siapkan(self.admin, {"simpan_yang_valid": True, "file": [
            {"nama_file": "r.csv", "isi_csv": "nama,gedung,kapasitas\nR9,A,x\nR8,A,5\n"}]})
        self.assertTrue(rencana["peringatan"])


class LoginNomorIndukTes(DasarTes):
    def test_login_username_atau_nim(self):
        from django.contrib.auth import authenticate
        from django.test import RequestFactory

        u = User.objects.get(username="dosen")
        u.nomor_induk = "198701012020"
        u.save()
        req = RequestFactory().post("/")
        self.assertEqual(authenticate(req, username="198701012020", password="rahasia-123"), u)
        self.assertEqual(authenticate(req, username="DOSEN", password="rahasia-123"), u)
        self.assertIsNone(authenticate(req, username="198701012020", password="salah"))
        resp = self.client.post("/api/v1/token/", {"username": "198701012020", "password": "rahasia-123"})
        self.assertEqual(resp.status_code, 200)


class CariRuangTes(DasarTes):
    def test_sesi_opsional_mengatur_jam_mulai_dan_durasi(self):
        from datetime import time

        from apps.akademik.models import JamKuliah
        from apps.booking.forms import CariRuangForm

        for kode, a, b in [("A", time(7, 30), time(8, 20)), ("B", time(8, 30), time(9, 20)), ("C", time(9, 30), time(10, 20))]:
            JamKuliah.objects.get_or_create(kode=kode, defaults={"jam_mulai": a, "jam_selesai": b})
        f = CariRuangForm({"tanggal": self.besok, "durasi": 60, "sesi": "A", "sesi_selesai": "C"})
        self.assertTrue(f.is_valid(), f.errors)
        self.assertEqual((f.cleaned_data["jam_mulai"], f.cleaned_data["durasi"]), (time(7, 30), 170))
        f = CariRuangForm({"tanggal": self.besok, "durasi": 60, "sesi": "B"})
        self.assertTrue(f.is_valid(), f.errors)
        self.assertEqual((f.cleaned_data["jam_mulai"], f.cleaned_data["durasi"]), (time(8, 30), 50))
        self.assertFalse(CariRuangForm({"tanggal": self.besok, "durasi": 60, "sesi": "C", "sesi_selesai": "A"}).is_valid())
        self.client.force_login(self.korti)
        self.assertContains(self.client.get(reverse("booking:cari")), "Sesi mulai")

    def test_pilih_ruangan_mencari_waktu_kosong(self):
        from datetime import time

        from apps.booking.services import BookingService

        self.booking(self.korti, mulai=time(8), selesai=time(10))
        celah = BookingService().waktu_kosong_ruangan(Ruangan.objects.filter(nama="R101"), self.besok, self.besok, 60)
        self.assertEqual([(c["mulai"], c["selesai"]) for c in celah][:2], [(time(7), time(8)), (time(10), time(23, 20))])
        lama = BookingService().waktu_kosong_ruangan(Ruangan.objects.all(), self.besok, self.besok, 60, urut="lama")
        self.assertEqual(lama[0]["selesai"], time(23, 20))
        self.client.force_login(self.korti)
        resp = self.client.get(reverse("booking:cari"), {"tanggal": self.besok, "gedung": "A", "durasi": 60})
        self.assertContains(resp, "waktu kosong")
        self.assertContains(resp, 'data-gedung="A"')
        resp = self.client.get(reverse("booking:cari"), {"tanggal": self.besok, "jam_mulai": "08:30", "durasi": 60})
        self.assertContains(resp, "0 ruangan kosong")
        resp = self.client.get(reverse("booking:cari"), {"tanggal": self.besok, "jam_mulai": "13:00", "durasi": 60})
        self.assertContains(resp, "1 ruangan kosong")
        self.assertContains(resp, "jam_selesai=14:00")


class BookingKelasBertingkatTes(DasarTes):
    def _kirim(self, **kw):
        data = {"ruangan": self.r101.pk, "tanggal": self.besok, "jam_mulai": "13:00", "jam_selesai": "14:00",
                "keperluan": "Kuliah pengganti", "pemakai_tipe": "KELAS", "pengulangan": "SEKALI", **kw}
        return self.client.post(reverse("booking:baru"), data)

    def test_kelasku_gabungan_dan_kelas_lain(self):
        from apps.booking.models import Booking

        self.client.force_login(self.dosen)
        resp = self.client.get(reverse("booking:baru"))
        self.assertContains(resp, "Kelas gabungan")
        self._kirim(pilihan_kelas="GABUNGAN", pemakai_kelas=self.kelas.pk, kelas_gabungan=[self.kelas_lain.pk])
        b = Booking.objects.get(jam_mulai="13:00")
        self.assertEqual((b.pemakai, list(b.kelas_tambahan.all())), (self.kelas.kode, [self.kelas_lain]))
        resp = self._kirim(pilihan_kelas="GABUNGAN", pemakai_kelas=self.kelas.pk, jam_mulai="15:00", jam_selesai="16:00")
        self.assertContains(resp, "minimal satu kelas")
        self._kirim(pilihan_kelas="LAIN", kelas_lain=self.kelas_lain.pk, jam_mulai="16:00", jam_selesai="17:00")
        self.assertEqual(Booking.objects.get(jam_mulai="16:00").pemakai, self.kelas_lain.kode)


class ApiMasterTes(DasarTes):
    def test_daftar_cari_tambah_ubah_hapus(self):
        from rest_framework.authtoken.models import Token

        h = {"HTTP_AUTHORIZATION": "Token " + Token.objects.create(user=self.admin).key}
        self.assertEqual(self.client.get("/api/v1/admin/master/", **h).status_code, 200)
        d = self.client.get("/api/v1/admin/master/ruangan/", {"q": "R10"}, **h).json()
        self.assertEqual(d["total"], 1)
        f = self.client.get("/api/v1/admin/master/ruangan/baru/", **h).json()
        self.assertIn("kapasitas", [x["nama"] for x in f["field"]])
        r = self.client.post("/api/v1/admin/master/ruangan/baru/", {"nama": "R777", "gedung": "Z", "kapasitas": 9,
                                                                    "aktif": True}, content_type="application/json", **h)
        self.assertEqual(r.status_code, 200, r.content)
        pk = r.json()["id"]
        r = self.client.post(f"/api/v1/admin/master/ruangan/{pk}/", {"nama": "R777", "gedung": "Z", "kapasitas": "x"},
                             content_type="application/json", **h)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.delete(f"/api/v1/admin/master/ruangan/{pk}/", **h).status_code, 200)
        f = self.client.get(f"/api/v1/admin/master/users/{self.mhs.pk}/", **h).json()
        self.assertIn("password_baru", [x["nama"] for x in f["field"]])
        hk = {"HTTP_AUTHORIZATION": "Token " + Token.objects.create(user=self.korti).key}
        self.assertEqual(self.client.get("/api/v1/admin/master/", **hk).status_code, 403)


class FiturV12Tes(DasarTes):
    def _h(self, user):
        from rest_framework.authtoken.models import Token

        return {"HTTP_AUTHORIZATION": "Token " + Token.objects.get_or_create(user=user)[0].key}

    def test_api_cari_ruang_dan_jadwal_ruangan(self):
        from datetime import time

        self.booking(self.korti, mulai=time(8), selesai=time(10))
        h = self._h(self.dosen)
        d = self.client.get("/api/v1/waktu-kosong/", {"dari": self.besok, "jam_mulai": "09:00", "durasi": 60}, **h).json()
        self.assertEqual(d, [])
        d = self.client.get("/api/v1/waktu-kosong/", {"dari": self.besok, "jam_mulai": "10:00", "durasi": 100}, **h).json()
        self.assertEqual((d[0]["usul_mulai"], d[0]["usul_selesai"]), ("10:00", "11:40"))
        d = self.client.get(f"/api/v1/ruangan/{self.r101.pk}/jadwal/", {"dari": self.besok, "sampai": self.besok}, **h).json()
        self.assertEqual(len(d["jadwal"]), 1)

    def test_konsultasi_dosen_lewat_api(self):
        h = self._h(self.dosen)
        r = self.client.post("/api/v1/konsultasi/saya/", {"tanggal": str(self.besok), "jam_mulai": "10:00",
                                                          "jam_selesai": "11:00", "kuota": 3, "lokasi": "R. Dosen"},
                             content_type="application/json", **h)
        self.assertEqual(r.status_code, 201, r.content)
        slot = self.client.get("/api/v1/konsultasi/saya/", **h).json()[0]
        self.assertEqual(self.client.get(f"/api/v1/konsultasi/{slot['id']}/", **h).json(), [])
        self.assertEqual(self.client.get("/api/v1/konsultasi/saya/", **self._h(self.mhs)).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/v1/konsultasi/{slot['id']}/", **h).status_code, 200)

    def test_master_filter_dan_urut(self):
        h = self._h(self.admin)
        d = self.client.get("/api/v1/admin/master/users/", {"role": "KORTI", "urut": "nama"}, **h).json()
        self.assertEqual(d["total"], 2)
        self.assertIn("role", [f["param"] for f in d["saringan"]["filter"]])
        self.assertIn("angkatan", [u[0] for u in d["saringan"]["urut"]])
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("master:daftar", args=["users"]), {"urut": "role"}), "Urut: Role")

    def test_profil_dosen_satu_baris_per_mk(self):
        from apps.akademik.models import Pengampu

        Pengampu.objects.create(dosen=self.dosen, mata_kuliah=self.mk, kelas=self.kelas_lain)
        self.client.force_login(self.dosen)
        html = self.client.get(reverse("akun:profil")).content.decode()
        self.assertEqual(html.count("<b>Basis Data</b>"), 1)


class VersiRilisTes(DasarTes):
    def test_tag_manual_dengan_titik_tetap_terbaca(self):
        from apps.core.rilis import versi_dari_tag
        for tag in ["v1.2.2", "v.1.2.2", "V 1.2.2", "1.2.2"]:
            self.assertEqual(versi_dari_tag(tag), "1.2.2")
