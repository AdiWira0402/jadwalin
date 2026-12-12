"""Tes asisten AI, mesin penjadwal, pindah jadwal, dan notifikasi. Tidak butuh internet (memakai KlienPalsu)."""
import io
import json
from datetime import time, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.akademik.models import Kelas, MataKuliah, Pengampu
from apps.akun.models import ModeAI, Notifikasi, Role
from apps.booking.models import Booking, JadwalTetap, Ruangan, SlotKonsultasi, StatusBooking
from apps.booking.penjadwal import Batasan, MesinPenjadwal
from apps.booking.services import BookingError, DetailBooking
from apps.booking.tests import DasarTes, buat_user

from . import berkas
from .alat import alat_untuk
from .layanan import AsistenService
from .llm import KlienPalsu
from .models import PesanAI, RencanaAI


def panggil(nama, **arg):
    """Balasan palsu AI yang memanggil satu alat."""
    return {"content": None, "tool_calls": [{"id": "c1", "type": "function",
                                             "function": {"name": nama, "arguments": json.dumps(arg)}}]}


def jawab(teks):
    return {"content": teks}


class DasarAI(DasarTes):
    def setUp(self):
        super().setUp()
        self.lusa = self.besok + timedelta(days=1)
        self.r_kecil = Ruangan.objects.create(nama="R102", gedung="A", kapasitas=1)
        # Jadwal kuliah tetap kelas IKI (dosen mengampu) di R101, 3 minggu mulai besok jam 08.00-09.40
        self.jadwal, _ = self.s.buat_jadwal_tetap(
            self.admin, self.r101, self.besok, time(8, 0), time(9, 40),
            DetailBooking(keperluan="Basis Data", mata_kuliah=self.mk, kelas=self.kelas), jumlah_minggu=3)
        self.pertemuan1 = self.jadwal.pertemuan.order_by("tanggal").first()

    def batasan(self, **kw):
        dasar = dict(tanggal_dari=self.besok, tanggal_sampai=self.besok, durasi_menit=100,
                     jam_paling_awal=time(7, 0), jam_paling_akhir=time(12, 0), jumlah_pilihan=10)
        dasar.update(kw)
        return Batasan(**dasar)


class MesinPenjadwalTes(DasarAI):
    def test_tidak_memilih_jam_kuliah_kelas_atau_jam_sibuk_dosen(self):
        # dosen punya rapat jam 10.00-12.00 besok
        self.booking(self.dosen, time(10, 0), time(12, 0), ruang=self.r_kecil)
        hasil = MesinPenjadwal([self.dosen], [self.kelas], self.mk).cari(self.batasan())
        for k in hasil:
            self.assertFalse(k.mulai < time(9, 40) and k.selesai > time(8, 0), "bentrok kuliah kelas")
            self.assertFalse(k.mulai < time(12, 0) and k.selesai > time(10, 0), "bentrok rapat dosen")

    def test_jadwal_pribadi_mahasiswa_ikut_dicek(self):
        # korti (anggota kelas IKI) punya booking pribadi 07.00-12.00 di ruang lain -> kelas dianggap sibuk
        self.s.buat_booking(self.korti, self.r_kecil, self.besok, time(7, 0), time(11, 0),
                            DetailBooking(keperluan="Rapat himpunan"))
        hasil = MesinPenjadwal([], [self.kelas]).cari(self.batasan())
        self.assertTrue(all(k.mulai >= time(11, 0) for k in hasil))

    def test_kapasitas_kurang_hanya_peringatan(self):
        Ruangan.objects.exclude(pk=self.r_kecil.pk).update(aktif=False)
        hasil = MesinPenjadwal([], [self.kelas]).cari(self.batasan(tanggal_dari=self.lusa, tanggal_sampai=self.lusa))
        self.assertTrue(hasil)
        self.assertFalse(hasil[0].kapasitas_cukup)
        self.assertIn("Kapasitas", hasil[0].ke_dict()["peringatan"])

    def test_hari_dilarang(self):
        b = self.batasan(tanggal_sampai=self.besok + timedelta(days=6), hari_dilarang={self.besok.weekday()})
        self.assertTrue(all(k.tanggal != self.besok for k in MesinPenjadwal([self.dosen]).cari(b)))

    def test_susun_slot_konsultasi_menghindari_jam_sibuk(self):
        slot = MesinPenjadwal([self.dosen], [self.kelas], self.mk).susun_slot(
            self.batasan(jam_paling_awal=time(8, 0), jam_paling_akhir=time(11, 0)), 20, 60)
        self.assertEqual(len(slot), 3)                       # maksimal 60 menit per hari
        self.assertTrue(all(m >= time(9, 40) for _, m, _ in slot))


class PindahJadwalTes(DasarAI):
    def test_pindah_satu_pertemuan_dan_notifikasi(self):
        baru = self.s.pindah_pertemuan(self.dosen, [self.pertemuan1], self.r101, self.besok, time(13, 0), time(14, 40))
        self.pertemuan1.refresh_from_db()
        self.assertEqual(self.pertemuan1.status, StatusBooking.DIBATALKAN)
        self.assertEqual(baru.pemakai, self.kelas.kode)
        self.assertEqual(Notifikasi.objects.filter(user=self.mhs).count(), 1)
        self.assertFalse(Notifikasi.objects.filter(user=self.dosen).exists())   # pelaku tidak dinotifikasi
        self.assertIn(baru, list(self.s.jadwal_rentang(self.mhs, self.besok, self.besok)))

    def test_mahasiswa_lain_tidak_boleh_memindah(self):
        dosen_lain = buat_user("dosen2", Role.DOSEN)
        with self.assertRaises(BookingError):
            self.s.pindah_pertemuan(dosen_lain, [self.pertemuan1], self.r101, self.besok, time(13, 0), time(14, 40))

    def test_kuliah_gabungan_terlihat_di_kedua_kelas(self):
        b = self.s.buat_booking(self.dosen, self.r101, self.lusa, time(13, 0), time(15, 0), DetailBooking(
            keperluan="Kuliah gabungan", pemakai_tipe="KELAS", pemakai=self.kelas.kode, kelas_tambahan=(self.kelas_lain,)))
        self.assertIn(b, list(self.s.jadwal_rentang(self.mhs_lain, self.lusa, self.lusa)))
        self.assertIn("+", b.pemakai_tampil)

    def test_pindah_permanen(self):
        baru, jumlah = self.s.pindah_jadwal_tetap(self.dosen, self.jadwal, self.lusa, time(13, 0), time(14, 40), self.r101)
        self.jadwal.refresh_from_db()
        self.assertEqual(self.jadwal.status, StatusBooking.DIBATALKAN)
        self.assertEqual(baru.status, StatusBooking.AKTIF)
        self.assertEqual(baru.kelas, self.kelas)
        self.assertGreaterEqual(jumlah, 1)
        self.assertTrue(Notifikasi.objects.filter(user=self.mhs).exists())


class AsistenTes(DasarAI):
    def kirim(self, user, balasan, teks="halo"):
        return AsistenService(KlienPalsu(balasan)).kirim(user, teks)

    def test_tanya_jadwal(self):
        klien = KlienPalsu([panggil("jadwal_saya", tanggal_dari=str(self.besok)), jawab("Besok ada Basis Data.")])
        p = AsistenService(klien).kirim(self.mhs, "jadwalku besok?")
        self.assertEqual(p.isi, "Besok ada Basis Data.")
        hasil_alat = json.loads(klien.terkirim[1][-1]["content"])
        self.assertEqual(hasil_alat["jadwal"][0]["keperluan"], "Basis Data")

    def test_konteks_ringkas_berisi_jadwal_dan_id(self):
        """Instruksi sistem sudah memuat jadwal + id pertemuan, jadi AI tidak perlu memanggil alat dulu."""
        klien = KlienPalsu([jawab("Besok Basis Data.")])
        AsistenService(klien).kirim(self.dosen, "jadwalku besok?")
        sistem = klien.terkirim[0][0]["content"]
        self.assertIn("DATA USER", sistem)
        self.assertIn(f"id={self.pertemuan1.pk} jt={self.jadwal.pk}", sistem)
        self.assertIn(f"kelas={self.kelas.kode}", sistem)            # mata kuliah yang diampu
        self.assertEqual(len(klien.terkirim), 1)                      # cukup satu kali panggil AI

    def test_token_dicatat_dan_hasil_alat_dipadatkan(self):
        klien = KlienPalsu([{**panggil("jadwal_saya", tanggal_dari=str(self.besok)), "_token": 300},
                            {"content": "Ada.", "_token": 120}])
        p = AsistenService(klien).kirim(self.mhs, "jadwalku?")
        self.assertEqual(p.token, 420)
        self.assertEqual(AsistenService.token_hari_ini(self.mhs), 420)
        hasil = klien.terkirim[1][-1]["content"]
        self.assertNotIn(": ", hasil)          # JSON tanpa spasi
        self.assertNotIn("null", hasil)        # kolom kosong dibuang

    def test_alat_ubah_hanya_membuat_rencana_sampai_disetujui(self):
        arg = dict(ruangan="R101", tanggal=str(self.lusa), jam_mulai="13:00", jam_selesai="15:00",
                   keperluan="Kuliah tambahan", kelas=[self.kelas.kode])
        self.kirim(self.dosen, [panggil("ajukan_booking", **arg), jawab("Rencana dibuat.")])
        r = RencanaAI.objects.get()
        self.assertEqual(r.status, RencanaAI.Status.MENUNGGU)
        self.assertFalse(Booking.objects.filter(tanggal=self.lusa).exists())   # uji coba di-rollback
        AsistenService.jalankan_rencana(self.dosen, r)
        self.assertEqual(r.status, RencanaAI.Status.DIJALANKAN)
        self.assertTrue(Booking.objects.filter(tanggal=self.lusa, keperluan="Kuliah tambahan").exists())

    def test_korti_ajukan_jadwal_tetap_untuk_kelasnya(self):
        korti = buat_user("korti9", Role.KORTI, kelas=self.kelas)
        self.assertIn("ajukan_jadwal_tetap", alat_untuk(korti))
        self.assertNotIn("ajukan_jadwal_tetap", alat_untuk(self.mhs))
        senin = self.lusa + timedelta(days=7)
        self.kirim(korti, [panggil("ajukan_jadwal_tetap", ruangan="R101", mulai_tanggal=str(senin), jam_mulai="13:00",
                                   jam_selesai="14:40", keperluan="Kerja kelompok", jumlah_minggu=2), jawab("Rencana dibuat.")])
        r = RencanaAI.objects.get()
        self.assertEqual(r.data["kelas_id"], self.kelas.pk)
        AsistenService.jalankan_rencana(korti, r)
        self.assertEqual(r.status, RencanaAI.Status.DIJALANKAN, r.hasil)
        j = JadwalTetap.objects.get(keperluan="Kerja kelompok")
        self.assertEqual((j.kelas, j.status), (self.kelas, StatusBooking.MENUNGGU))   # menunggu admin

    def test_mode_langsung(self):
        self.dosen.mode_ai = ModeAI.LANGSUNG
        self.dosen.save()
        self.kirim(self.dosen, [panggil("ajukan_pindah_pertemuan", pertemuan_ids=[self.pertemuan1.pk], ruangan="R101",
                                        tanggal=str(self.lusa), jam_mulai="13:00", jam_selesai="14:40"), jawab("Sudah.")])
        self.assertEqual(RencanaAI.objects.get().status, RencanaAI.Status.DIJALANKAN)
        self.pertemuan1.refresh_from_db()
        self.assertEqual(self.pertemuan1.status, StatusBooking.DIBATALKAN)

    def test_rencana_bentrok_dengan_jadwal_kelas_ditolak(self):
        klien = KlienPalsu([panggil("ajukan_booking", ruangan="R102", tanggal=str(self.besok), jam_mulai="08:00",
                                    jam_selesai="09:00", keperluan="Asistensi", kelas=[self.kelas.kode]), jawab("Maaf.")])
        AsistenService(klien).kirim(self.dosen, "booking")
        self.assertIn("Bentrok", json.loads(klien.terkirim[1][-1]["content"])["error"])
        self.assertFalse(RencanaAI.objects.exists())

    def test_ai_tidak_bisa_melebihi_hak_user(self):
        klien = KlienPalsu([panggil("ajukan_booking", ruangan="R101", tanggal=str(self.lusa), jam_mulai="13:00",
                                    jam_selesai="14:00", keperluan="x"), jawab("Tidak bisa.")])
        AsistenService(klien).kirim(self.mhs, "booking ruang")
        self.assertIn("tidak tersedia", json.loads(klien.terkirim[1][-1]["content"])["error"])

    def test_cari_waktu_dari_pertemuan(self):
        klien = KlienPalsu([panggil("cari_waktu_kosong", pertemuan_ids=[self.pertemuan1.pk],
                                    tanggal_dari=str(self.besok), tanggal_sampai=str(self.besok),
                                    jam_paling_akhir="18:00"), jawab("Ini pilihannya.")])
        AsistenService(klien).kirim(self.dosen, "pindahkan kuliah besok")
        hasil = json.loads(klien.terkirim[1][-1]["content"])
        self.assertEqual(hasil["dicek_untuk"]["durasi_menit"], 100)
        self.assertTrue(hasil["pilihan"])
        self.assertTrue(all(p["jam_selesai"] <= "18:00" for p in hasil["pilihan"]))

    def test_susun_slot_lewat_ai(self):
        hari_kerja = self.besok
        while hari_kerja.weekday() >= 5:      # Sabtu/Minggu otomatis dilewati alat ini
            hari_kerja += timedelta(days=1)
        self.kirim(self.dosen, [panggil("susun_slot_konsultasi", tanggal_dari=str(hari_kerja), tanggal_sampai=str(hari_kerja),
                                        durasi_slot_menit=15, lokasi="Ruang dosen", maks_menit_per_hari=60),
                                jawab("Siap.")])
        r = RencanaAI.objects.get()
        AsistenService.jalankan_rencana(self.dosen, r)
        self.assertEqual(SlotKonsultasi.objects.filter(dosen=self.dosen).count(), 4)

    @override_settings(AI_KUOTA_HARIAN=1)
    def test_kuota_harian(self):
        self.kirim(self.mhs, [jawab("ok")])
        with self.assertRaises(ValueError):
            self.kirim(self.mhs, [jawab("ok")])

    def test_admin_impor_lewat_ai(self):
        csv_salah = "nama,gedung,kapasitas\nLab Baru,B,abc"
        csv_benar = "nama,gedung,kapasitas,fasilitas,aktif\nLab Baru,B,30,,ya"
        klien = KlienPalsu([panggil("ajukan_impor", nama_file="ruangan.csv", isi_csv=csv_salah),
                            panggil("ajukan_impor", nama_file="ruangan.csv", isi_csv=csv_benar), jawab("Siap diimpor.")])
        AsistenService(klien).kirim(self.admin, "tambahkan lab baru")
        self.assertIn("error", json.loads(klien.terkirim[1][-1]["content"]))
        r = RencanaAI.objects.get()
        self.assertFalse(Ruangan.objects.filter(nama="Lab Baru").exists())
        AsistenService.jalankan_rencana(self.admin, r)
        self.assertTrue(Ruangan.objects.filter(nama="Lab Baru", kapasitas=30).exists())


class HalamanAsistenTes(DasarAI):
    def test_halaman_dan_api(self):
        self.client.force_login(self.mhs)
        with override_settings(AI_API_KEY=""):
            r = self.client.get("/asisten/")
            self.assertContains(r, "belum diaktifkan")
            r = self.client.get("/api/v1/asisten/")
            self.assertFalse(r.json()["aktif"])
        Notifikasi.kirim([self.mhs], "Tes")
        self.assertEqual(self.client.get("/api/v1/notifikasi/").json()["belum_dibaca"], 1)
        self.assertContains(self.client.get("/akun/notifikasi/"), "Tes")
        self.assertEqual(self.client.get("/api/v1/notifikasi/").json()["belum_dibaca"], 0)

    def test_rencana_orang_lain_tidak_bisa_disetujui(self):
        r = RencanaAI.objects.create(user=self.dosen, alat="ajukan_booking", judul="x", rincian="", data={})
        self.client.force_login(self.korti)
        self.assertEqual(self.client.post(f"/asisten/rencana/{r.pk}/setujui/").status_code, 404)

    def test_ekstrak_excel(self):
        from openpyxl import Workbook

        wb = Workbook()
        wb.active.append(["NIM", "Nama"])
        wb.active.append(["2451", "Budi"])
        buf = io.BytesIO()
        wb.save(buf)
        teks = berkas.ekstrak(SimpleUploadedFile("data.xlsx", buf.getvalue()))
        self.assertIn("2451,Budi", teks)


class KlienGeminiTes(DasarAI):
    def test_alur_panggil_alat_format_gemini(self):
        from unittest import mock

        from . import llm

        balasan = [
            {"candidates": [{"content": {"role": "model", "parts": [
                {"functionCall": {"name": "hari_libur", "args": {}}, "thoughtSignature": "sig123"}]}}]},
            {"candidates": [{"content": {"role": "model", "parts": [{"text": "Tidak ada libur."}]}}]},
        ]
        terkirim = []

        def palsu(url, badan, header, timeout):
            terkirim.append((url, json.loads(json.dumps(badan)), header))
            return balasan.pop(0)

        with mock.patch.object(llm, "_kirim_json", palsu):
            p = AsistenService(llm.KlienGemini("AQ.kunci", "gemini-3.8-flash")).kirim(self.mhs, "libur?")
            self.assertEqual(PesanAI.objects.filter(user=self.mhs).count(), 2)
        self.assertEqual(p.isi, "Tidak ada libur.")
        url, badan, header = terkirim[1]
        self.assertIn("gemini-3.8-flash:generateContent", url)
        self.assertEqual(header, {"x-goog-api-key": "AQ.kunci"})       # bukan Authorization: Bearer
        self.assertEqual(badan["contents"][-2]["parts"][0]["thoughtSignature"], "sig123")
        self.assertEqual(badan["contents"][-1]["parts"][0]["functionResponse"]["name"], "hari_libur")
        self.assertIn("systemInstruction", badan)
        tanpa_param = [f for f in badan["tools"][0]["functionDeclarations"] if f["name"] == "format_csv"]
        self.assertEqual(tanpa_param, [])   # alat admin tidak diberikan ke mahasiswa


class ProsesLatarTes(DasarAI):
    def test_gagal_tidak_memotong_kuota_dan_tercatat(self):
        from .llm import AIError

        class KlienRusak(KlienPalsu):
            def ngobrol(self, pesan, alat):
                raise AIError("Server AI sedang sibuk (error 503).")

        with self.assertRaises(AIError):
            AsistenService(KlienRusak([])).kirim(self.mhs, "halo")
        p = PesanAI.objects.get(user=self.mhs)
        self.assertEqual((p.status, p.galat), (PesanAI.Status.GAGAL, "Server AI sedang sibuk (error 503)."))
        self.assertEqual(AsistenService.terpakai_hari_ini(self.mhs), 0)

    def test_satu_pesan_satu_waktu_dan_macet_dibersihkan(self):
        from django.utils import timezone

        layanan = AsistenService(KlienPalsu([]))
        p = layanan.buat_pesan(self.mhs, "halo")
        with self.assertRaises(ValueError):
            layanan.buat_pesan(self.mhs, "lagi")            # masih diproses
        self.client.force_login(self.mhs)
        self.assertTrue(self.client.get("/asisten/status/").json()["proses"])
        PesanAI.objects.filter(pk=p.pk).update(dibuat_pada=timezone.now() - timedelta(minutes=10))
        self.assertFalse(self.client.get("/asisten/status/").json()["proses"])
        p.refresh_from_db()
        self.assertEqual(p.status, PesanAI.Status.GAGAL)

    def test_token_csrf_kedaluwarsa_kembali_ke_halaman(self):
        from django.test import Client

        c = Client(enforce_csrf_checks=True)
        c.force_login(self.mhs)
        r = c.post("/asisten/", {"pesan": "halo"}, HTTP_REFERER="http://testserver/asisten/")
        self.assertRedirects(r, "http://testserver/asisten/", fetch_redirect_response=False)


class AksesDataPublikTes(DasarAI):
    """AI boleh membaca jadwal siapa pun (data publik), tapi data pribadi hanya untuk admin."""

    def jalan(self, user, nama, **arg):
        return alat_untuk(user)[nama].jalankan(user, arg)

    def test_mahasiswa_kelas_lain_bisa_melihat_jadwal_dosen_kelas_dan_ruangan(self):
        u = self.mhs_lain
        hasil = self.jalan(u, "jadwal_dosen", dosen=self.dosen.username, tanggal_dari=str(self.besok))
        self.assertEqual(hasil["jadwal"][0]["ruangan"], "R101")
        self.assertIn(self.dosen.nama, hasil["jadwal"][0]["dosen"])
        hasil = self.jalan(u, "jadwal_kelas", kelas=self.kelas.kode, tanggal_dari=str(self.besok))
        self.assertEqual(hasil["jadwal"][0]["mata_kuliah"], "Basis Data")
        hasil = self.jalan(u, "jadwal_ruangan", ruangan="R101", tanggal_dari=str(self.besok),
                           tanggal_sampai=str(self.besok + timedelta(days=14)))
        self.assertEqual(len(hasil["terisi"]), 3)          # 3 pertemuan jadwal tetap
        kosong = self.jalan(u, "waktu_kosong_ruangan", ruangan="R101", tanggal_dari=str(self.besok),
                            tanggal_sampai=str(self.besok), durasi_menit=60)
        self.assertTrue(all(not k["jam"].startswith("08:00") for k in kosong["kosong"]))

    def test_info_mata_kuliah_dan_daftar_kelas(self):
        hasil = self.jalan(self.mhs_lain, "info_mata_kuliah", kata_kunci="basis")
        kelas = hasil[0]["kelas"][0]
        self.assertIn(self.dosen.nama, kelas["dosen"])
        self.assertTrue(kelas["jadwal"])
        kode = [k["kelas"] for k in self.jalan(self.mhs_lain, "daftar_kelas", kata_kunci="IKI")]
        self.assertIn(self.kelas.kode, kode)

    def test_data_pribadi_hanya_untuk_admin(self):
        self.mhs.email, self.mhs.no_hp = "mhs@contoh.id", "0812"
        self.mhs.save()
        biasa = self.jalan(self.mhs_lain, "cari_orang", kata_kunci=self.mhs.nama)[0]
        self.assertNotIn("email", biasa)
        self.assertNotIn("nomor_induk", biasa)
        self.assertNotIn("no_hp", biasa)
        admin = self.jalan(self.admin, "cari_orang", kata_kunci=self.mhs.nama)[0]
        self.assertEqual((admin["email"], admin["no_hp"]), ("mhs@contoh.id", "0812"))
        dosen = self.jalan(self.mhs_lain, "cari_orang", role="DOSEN")[0]
        self.assertTrue(dosen["mengampu"])

    def test_alat_ubah_tetap_mengikuti_hak(self):
        self.assertNotIn("ajukan_booking", alat_untuk(self.mhs_lain))
        self.assertNotIn("ajukan_impor", alat_untuk(self.dosen))
        for nama in ["jadwal_dosen", "jadwal_kelas", "info_mata_kuliah", "cari_orang", "waktu_kosong_ruangan"]:
            self.assertIn(nama, alat_untuk(self.mhs_lain))
