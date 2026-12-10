"""Tes otomatis aturan bisnis utama. Jalankan: python manage.py test"""
from datetime import time, timedelta

from django.test import TestCase, override_settings

from apps.akademik.models import Fakultas, Jurusan, Kelas, MataKuliah, Pengampu, Prodi, Semester, TanggalLibur
from apps.akun.models import Role, User
from apps.core import waktu
from apps.master.importer import Importer

from .models import Booking, Ruangan, SlotKonsultasi, StatusBooking
from .services import BookingError, BookingService, DetailBooking

CEPAT = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"], AXES_ENABLED=False)


def buat_user(username, role, kelas=None, **kw):
    u = User.objects.create_user(username=username, password="rahasia-123", nama=username.title(),
                                 nomor_induk=username, role=role, kelas=kelas, **kw)
    return u.sebagai_peran()


@CEPAT
class DasarTes(TestCase):
    def setUp(self):
        fak = Fakultas.objects.create(kode="FTK", nama="Fakultas Teknik")
        jur = Jurusan.objects.create(nama="Teknik Informatika", fakultas=fak)
        self.prodi = Prodi.objects.create(kode="SI", nama="Sistem Informasi", jurusan=jur)
        self.kelas = Kelas.objects.create(prodi=self.prodi, angkatan=2025, label="IKI")
        self.kelas_lain = Kelas.objects.create(prodi=self.prodi, angkatan=2025, label="A")
        self.mk = MataKuliah.objects.create(kode="SI101", nama="Basis Data", sks=3, prodi=self.prodi)
        self.admin = buat_user("admin", Role.ADMIN)
        self.dosen = buat_user("dosen", Role.DOSEN)
        self.korti = buat_user("korti", Role.KORTI, self.kelas)
        self.korti2 = buat_user("korti2", Role.KORTI, self.kelas_lain)
        self.mhs = buat_user("mhs", Role.MAHASISWA, self.kelas)
        self.mhs_lain = buat_user("mhs2", Role.MAHASISWA, self.kelas_lain)
        self.org = buat_user("hmj", Role.ORGANISASI)
        Pengampu.objects.create(dosen=self.dosen, mata_kuliah=self.mk, kelas=self.kelas)
        self.r101 = Ruangan.objects.create(nama="R101", gedung="A", kapasitas=40)
        self.besok = waktu.hari_ini() + timedelta(days=1)
        self.s = BookingService()

    def booking(self, user, mulai=time(8, 0), selesai=time(10, 0), tanggal=None, antre=False, ruang=None):
        return self.s.buat_booking(user, ruang or self.r101, tanggal or self.besok, mulai, selesai,
                                   DetailBooking(keperluan="Kuliah pengganti", antre_jika_penuh=antre))


class PolymorphismTes(DasarTes):
    def test_hak_tiap_role_berbeda_tanpa_if_role(self):
        self.assertTrue(self.korti.butuh_persetujuan_jadwal_tetap())
        self.assertFalse(self.dosen.butuh_persetujuan_jadwal_tetap())
        self.assertFalse(self.mhs.boleh_booking_ruangan())
        self.assertTrue(self.org.boleh_booking_ruangan())
        self.assertFalse(self.org.boleh_buat_jadwal_tetap())
        self.assertIsInstance(self.korti, type(self.mhs))  # Korti turunan Mahasiswa

    def test_organisasi_selalu_memakai_namanya(self):
        b = self.booking(self.org)
        self.assertEqual((b.pemakai_tipe, b.pemakai), ("ORGANISASI", self.org.nama))

    def test_mahasiswa_tidak_bisa_booking_ruangan(self):
        with self.assertRaises(BookingError):
            self.booking(self.mhs)


class BentrokDanAntreanTes(DasarTes):
    def test_bentrok_ditawari_antre_lalu_naik_otomatis(self):
        pertama = self.booking(self.korti)
        with self.assertRaises(BookingError) as ctx:
            self.booking(self.org, time(9, 0), time(11, 0))
        self.assertTrue(ctx.exception.bisa_antre)
        antre1 = self.booking(self.org, time(9, 0), time(11, 0), antre=True)
        antre2 = self.booking(self.dosen, time(9, 30), time(10, 30), antre=True)
        self.assertEqual(antre1.status, StatusBooking.ANTRE)
        self.assertEqual(antre1.posisi_antrean(), 1)
        self.assertEqual(antre2.posisi_antrean(), 2)
        self.s.batalkan(self.korti, pertama)
        antre1.refresh_from_db(); antre2.refresh_from_db()
        self.assertEqual(antre1.status, StatusBooking.AKTIF)   # yang duluan naik
        self.assertEqual(antre2.status, StatusBooking.ANTRE)   # masih bentrok dengan antre1

    def test_tidak_bisa_booking_dobel_sendiri(self):
        self.booking(self.korti)
        with self.assertRaises(BookingError):
            self.booking(self.korti, antre=True)

    def test_insidental_maksimal_4_jam_dan_jam_operasional(self):
        with self.assertRaises(BookingError):
            self.booking(self.korti, time(8, 0), time(13, 0))
        with self.assertRaises(BookingError):
            self.booking(self.korti, time(6, 0), time(7, 30))

    def test_waktu_lewat_ditolak(self):
        with self.assertRaises(BookingError):
            self.booking(self.korti, tanggal=waktu.hari_ini() - timedelta(days=1))

    def test_insidental_bentrok_jadwal_tetap_tidak_bisa_antre(self):
        self.s.buat_jadwal_tetap(self.dosen, self.r101, self.besok, time(8, 0), time(10, 0),
                                 DetailBooking(keperluan="Kuliah Basis Data"), jumlah_minggu=2)
        with self.assertRaises(BookingError) as ctx:
            self.booking(self.org, antre=True)
        self.assertFalse(ctx.exception.bisa_antre)


class JadwalTetapTes(DasarTes):
    def test_libur_dilewati_dan_semua_atau_tidak_sama_sekali(self):
        TanggalLibur.objects.create(tanggal=self.besok + timedelta(weeks=1), keterangan="Libur")
        jadwal, n = self.s.buat_jadwal_tetap(self.dosen, self.r101, self.besok, time(8, 0), time(10, 0),
                                             DetailBooking(keperluan="Kuliah"), jumlah_minggu=4)
        self.assertEqual(n, 3)
        self.booking(self.org, time(13, 0), time(15, 0), tanggal=self.besok + timedelta(weeks=2))
        sebelum = Booking.objects.count()
        with self.assertRaises(BookingError):
            self.s.buat_jadwal_tetap(self.dosen, self.r101, self.besok, time(13, 0), time(15, 0),
                                     DetailBooking(keperluan="Praktikum"), jumlah_minggu=4)
        self.assertEqual(Booking.objects.count(), sebelum)

    def test_korti_perlu_persetujuan_dan_tolak_membebaskan_slot(self):
        jadwal, _ = self.s.buat_jadwal_tetap(self.korti, self.r101, self.besok, time(8, 0), time(10, 0),
                                             DetailBooking(keperluan="Asistensi", kelas=self.kelas), jumlah_minggu=2)
        self.assertEqual(jadwal.status, StatusBooking.MENUNGGU)
        antre = self.booking(self.org, antre=True, tanggal=self.besok + timedelta(weeks=1))
        self.assertEqual(antre.status, StatusBooking.ANTRE)
        with self.assertRaises(BookingError):
            self.s.tolak(self.admin, jadwal, "")  # alasan wajib
        self.s.tolak(self.admin, jadwal, "Ruangan dipakai ujian")
        antre.refresh_from_db()
        self.assertEqual(antre.status, StatusBooking.AKTIF)

    def test_setujui(self):
        jadwal, _ = self.s.buat_jadwal_tetap(self.korti, self.r101, self.besok + timedelta(days=3), time(8, 0),
                                             time(10, 0), DetailBooking(keperluan="Asistensi"), jumlah_minggu=2)
        self.s.setujui(self.admin, jadwal)
        self.assertFalse(jadwal.pertemuan.exclude(status=StatusBooking.AKTIF).exists())

    def test_pengajuan_h_1_otomatis_ditolak(self):
        jadwal, _ = self.s.buat_jadwal_tetap(self.korti, self.r101, self.besok, time(8, 0), time(10, 0),
                                             DetailBooking(keperluan="Asistensi"), jumlah_minggu=2)
        self.assertEqual(self.s.tolak_kedaluwarsa(), 1)
        jadwal.refresh_from_db()
        self.assertEqual(jadwal.status, StatusBooking.DITOLAK)

    def test_tambah_libur_membatalkan_pertemuan(self):
        self.s.buat_jadwal_tetap(self.dosen, self.r101, self.besok, time(8, 0), time(10, 0),
                                 DetailBooking(keperluan="Kuliah"), jumlah_minggu=2)
        TanggalLibur.objects.create(tanggal=self.besok, keterangan="Libur mendadak")
        self.assertEqual(Booking.objects.get(tanggal=self.besok).status, StatusBooking.DIBATALKAN)


class KonsultasiTes(DasarTes):
    def setUp(self):
        super().setUp()
        self.slot = SlotKonsultasi.objects.create(nama="Konsultasi", dosen=self.dosen, mata_kuliah=self.mk,
                                                  tanggal=self.besok, jam_mulai=time(10), jam_selesai=time(11),
                                                  kuota=1, lokasi="Ruang dosen", kode_akses="Rahasia")

    def test_kelas_diampu_langsung_kelas_lain_butuh_kode(self):
        self.s.ambil_konsultasi(self.mhs, self.slot)
        with self.assertRaises(BookingError):
            self.s.ambil_konsultasi(self.mhs_lain, self.slot)
        b = self.s.ambil_konsultasi(self.mhs_lain, self.slot, kode_akses="rahasia", antre=True)
        self.assertEqual(b.status, StatusBooking.ANTRE)  # kuota 1 sudah penuh

    def test_dosen_boleh_membatalkan_peserta_slotnya(self):
        b = self.s.ambil_konsultasi(self.mhs, self.slot)
        self.assertTrue(self.dosen.boleh_membatalkan(b))
        self.assertFalse(self.org.boleh_membatalkan(b))


class ImporCsvTes(DasarTes):
    def impor(self, nama, isi, dry=False):
        return Importer(self.admin, dry_run=dry).jalankan({nama: isi})

    def test_tambah_ubah_hapus_lewat_kunci(self):
        h = self.impor("ruangan.csv", "nama,gedung,kapasitas\nR201,B,30\nR202,B,25\n")
        self.assertEqual(h.file[0].ditambah, 2)
        h = self.impor("ruangan.csv", "nama;gedung;kapasitas;aksi\nR201;B;50;\nR202;B;25;HAPUS\n")
        self.assertEqual((h.file[0].diubah, h.file[0].dihapus), (1, 1))
        self.assertEqual(Ruangan.objects.get(nama="R201").kapasitas, 50)
        self.assertFalse(Ruangan.objects.filter(nama="R202").exists())

    def test_satu_error_tidak_ada_yang_disimpan(self):
        h = self.impor("ruangan.csv", "nama,gedung,kapasitas\nR301,C,30\nR302,C,abc\n")
        self.assertTrue(h.error)
        self.assertFalse(Ruangan.objects.filter(nama="R301").exists())

    def test_pratinjau_tidak_menyimpan(self):
        h = self.impor("ruangan.csv", "nama,gedung,kapasitas\nR401,C,30\n", dry=True)
        self.assertEqual(h.file[0].ditambah, 1)
        self.assertFalse(Ruangan.objects.filter(nama="R401").exists())

    def test_user_password_awal_dan_dinonaktifkan_kalau_punya_riwayat(self):
        self.impor("users.csv", "username,password,nama,nim,role,kelas\n25001,,Budi,25001,MAHASISWA,SI-IKI\n")
        u = User.objects.get(username="25001")
        self.assertTrue(u.check_password("25001"))
        self.assertTrue(u.wajib_ganti_password)
        self.assertEqual(u.kelas, self.kelas)  # SI-IKI + NIM 25.. -> angkatan 2025
        self.booking(self.korti)
        self.impor("users.csv", "username,nama,nomor_induk,role,kelas,aksi\nkorti,Korti,korti,KORTI,SI-2025-IKI,HAPUS\n")
        self.assertFalse(User.objects.get(username="korti").is_active)

    def test_jadwal_csv(self):
        from apps.akademik.models import JamKuliah

        JamKuliah.objects.create(kode="A", jam_mulai=time(7, 30), jam_selesai=time(8, 20))
        JamKuliah.objects.create(kode="B", jam_mulai=time(8, 30), jam_selesai=time(9, 20))
        Semester.objects.create(nama="Demo", tanggal_mulai=waktu.hari_ini(),
                                tanggal_selesai=waktu.hari_ini() + timedelta(weeks=4), aktif=True)
        hari = waktu.NAMA_HARI[self.besok.weekday()]
        h = self.impor("jadwal.csv", f"kode_mk,kelas,hari,sesi,ruangan,keterangan\nSI101,SI-2025-IKI,{hari},A-B,R101,\n")
        self.assertFalse(h.error, h.error)
        self.assertTrue(Booking.objects.filter(tanggal=self.besok, jam_mulai=time(7, 30), jam_selesai=time(9, 20)).exists())


class AksesHalamanTes(DasarTes):
    def test_hak_akses_dicek_di_server(self):
        self.client.force_login(self.mhs)
        self.assertEqual(self.client.get("/master/").status_code, 403)
        self.assertEqual(self.client.get("/booking/baru/").status_code, 403)
        self.assertEqual(self.client.get("/akun/jadwal-saya/").status_code, 200)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/master/users/").status_code, 200)

    def test_belum_login_diarahkan_ke_login(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/akun/masuk/", r["Location"])

    def test_wajib_ganti_password_awal(self):
        self.mhs.wajib_ganti_password = True
        self.mhs.save()
        self.client.force_login(self.mhs)
        r = self.client.get("/")
        self.assertRedirects(r, "/akun/password-awal/")

    def test_header_keamanan(self):
        self.client.force_login(self.admin)
        r = self.client.get("/")
        self.assertIn("Content-Security-Policy", r.headers)
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")

    def test_form_booking_lewat_web_dan_antre(self):
        self.client.force_login(self.korti)
        data = {"ruangan": self.r101.pk, "tanggal": self.besok.isoformat(), "jam_mulai": "08:00", "jam_selesai": "10:00",
                "keperluan": "Kuliah pengganti", "pemakai_tipe": "KELAS", "pemakai_kelas": self.kelas.pk,
                "pengulangan": "SEKALI"}
        r = self.client.post("/booking/baru/", data)
        self.assertEqual(r.status_code, 302)
        self.client.force_login(self.org)
        data.update(pemakai_tipe="ORGANISASI", pemakai_nama="HMJ")
        data.pop("pengulangan")
        r = self.client.post("/booking/baru/", data)
        self.assertContains(r, "masuk antrean")
        r = self.client.post("/booking/baru/", {**data, "antre": "True"})
        self.assertEqual(Booking.objects.filter(user=self.org, status=StatusBooking.ANTRE).count(), 1)


class ApiTes(DasarTes):
    def test_token_dan_booking_lewat_api(self):
        r = self.client.post("/api/v1/token/", {"username": "korti", "password": "rahasia-123"})
        token = r.json()["token"]
        h = {"HTTP_AUTHORIZATION": f"Token {token}"}
        r = self.client.post("/api/v1/booking/", {"ruangan": self.r101.pk, "tanggal": self.besok.isoformat(),
                                                  "jam_mulai": "08:00", "jam_selesai": "09:00",
                                                  "keperluan": "Kerja kelompok"}, **h)
        self.assertEqual(r.status_code, 201, r.content)
        r = self.client.get("/api/v1/booking/", **h)
        self.assertEqual(len(r.json()), 1)


class FiturV2Tes(DasarTes):
    def test_lupa_password_tidak_mengubah_apa_pun_dan_dibatasi(self):
        hash_lama = User.objects.get(username="mhs").password
        for _ in range(3):
            r = self.client.post("/akun/lupa-password/", {"username": "mhs", "nama": "Mhs", "kontak": "0812"})
            self.assertContains(r, "Permintaan terkirim")
        r = self.client.post("/akun/lupa-password/", {"username": "mhs", "nama": "Mhs", "kontak": "0812"})
        self.assertContains(r, "Terlalu banyak permintaan")
        self.assertEqual(User.objects.get(username="mhs").password, hash_lama)
        r = self.client.post("/akun/lupa-password/", {"username": "tidak-ada", "nama": "X", "kontak": "1"},
                             REMOTE_ADDR="10.0.0.9")
        self.assertContains(r, "Permintaan terkirim")  # pesan sama, username tidak bisa ditebak

    def test_admin_memproses_reset(self):
        from apps.akun.models import PermintaanReset

        p = PermintaanReset.objects.create(username="mhs", nama="Mhs", kontak="0812", user=self.mhs)
        self.client.force_login(self.mhs)
        self.assertEqual(self.client.post(f"/akun/permintaan-reset/{p.pk}/", {"aksi": "reset"}).status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(f"/akun/permintaan-reset/{p.pk}/", {"aksi": "reset"})
        u = User.objects.get(username="mhs")
        self.assertTrue(u.check_password("mhs") and u.wajib_ganti_password)

    def test_lewati_ganti_password(self):
        self.mhs.wajib_ganti_password = True
        self.mhs.save()
        self.client.force_login(self.mhs)
        self.client.post("/akun/password-awal/", {"lewati": "1"})
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_password_minimal_6(self):
        self.client.force_login(self.mhs)
        self.client.post("/akun/profil/", {"old_password": "rahasia-123", "new_password1": "abc12",
                                          "new_password2": "abc12"})
        self.assertTrue(User.objects.get(username="mhs").check_password("rahasia-123"))
        self.client.post("/akun/profil/", {"old_password": "rahasia-123", "new_password1": "123456",
                                          "new_password2": "123456"})
        self.assertTrue(User.objects.get(username="mhs").check_password("123456"))

    def test_mode_profesional_hanya_admin(self):
        self.client.force_login(self.dosen)
        self.assertEqual(self.client.post("/akun/mode/").status_code, 403)
        self.client.force_login(self.admin)
        self.client.post("/akun/mode/")
        r = self.client.get("/master/users/?ubah=%d" % self.mhs.pk)
        self.assertContains(r, 'class="pro"')
        self.assertContains(r, "Simpan Perubahan")
