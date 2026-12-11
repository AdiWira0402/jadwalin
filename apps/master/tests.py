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
