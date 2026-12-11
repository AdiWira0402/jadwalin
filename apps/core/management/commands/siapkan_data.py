"""
Mengisi database dengan data awal.

    python manage.py siapkan_data                 # admin + data dummy FTK
    python manage.py siapkan_data --demo          # + contoh booking, antrean, pengajuan korti, konsultasi
    python manage.py siapkan_data --folder path   # impor paket CSV lain
    python manage.py siapkan_data --jika-kosong   # dipakai saat deploy: hanya jalan kalau database masih kosong

Semua nama, NIM, dan NIP di data contoh FIKTIF.
"""
import os
from datetime import time, timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.akademik.models import Semester
from apps.akun.models import PemakaiTipe, Role, User
from apps.booking.models import Ruangan, SlotKonsultasi
from apps.booking.services import BookingError, BookingService, DetailBooking
from apps.core import waktu
from apps.master.importer import Importer


class Command(BaseCommand):
    help = "Isi data awal Jadwalin (admin, data dummy FTK, dan contoh booking)."

    def add_arguments(self, parser):
        parser.add_argument("--folder", default=str(settings.BASE_DIR / "data" / "contoh"))
        parser.add_argument("--admin-password", default=os.getenv("ADMIN_PASSWORD") or "admin12345")
        parser.add_argument("--jika-kosong", action="store_true",
                            help="Lewati kalau sudah ada user (aman dijalankan di setiap deploy).")
        parser.add_argument("--demo", action="store_true",
                            help="Tambah contoh booking dan matikan kewajiban ganti password (khusus demo).")

    def handle(self, *args, **o):
        if o["jika_kosong"] and User.objects.exists():
            self.stdout.write("Database sudah berisi data, siapkan_data dilewati.")
            return
        # Satu transaksi: kalau gagal di tengah jalan, tidak ada data setengah jadi (termasuk akun admin),
        # jadi --jika-kosong akan mencoba lagi dari awal pada kesempatan berikutnya.
        with transaction.atomic():
            self._isi(o)

    def _isi(self, o):
        folder = Path(o["folder"])
        if not folder.is_dir():
            raise CommandError(f"Folder {folder} tidak ada.")

        admin = User.objects.filter(username="admin").first()
        if not admin:
            admin = User.objects.create_superuser("admin", "", o["admin_password"], nama="Admin Fakultas",
                                                  nomor_induk="ADM-001", wajib_ganti_password=not o["demo"])
            self.stdout.write("Akun admin dibuat (username: admin).")
        admin.sebagai_peran()

        if not Semester.aktif_sekarang():
            senin = waktu.awal_minggu_ini()
            Semester.objects.create(nama=f"Semester berjalan {senin.year}", tanggal_mulai=senin,
                                    tanggal_selesai=senin + timedelta(weeks=16) - timedelta(days=1), aktif=True)
            self.stdout.write("Semester aktif dibuat (16 minggu mulai minggu ini).")

        file_teks = {p.name.lower(): p.read_text(encoding="utf-8-sig") for p in folder.glob("*.csv")}
        self.stdout.write(f"Mengimpor {len(file_teks)} file CSV (hash password butuh waktu sebentar)...")
        hasil = Importer(admin, dry_run=False).jalankan(file_teks)
        for f in hasil.file:
            self.stdout.write(f"  {f.nama_file:18} baru {f.ditambah:4}  diubah {f.diubah:3}  sama {f.dilewati:4}")
        if hasil.error:
            for e in hasil.error[:20]:
                self.stderr.write("  " + e)
            raise CommandError("Impor gagal, tidak ada yang disimpan.")

        if o["demo"]:
            User.objects.update(wajib_ganti_password=False)
            self._contoh_demo(admin)
        self.stdout.write(self.style.SUCCESS("Selesai."))

    @transaction.atomic
    def _contoh_demo(self, admin):
        s = BookingService()
        org, dibuat = User.objects.get_or_create(username="hmj.ti", defaults=dict(
            nama="HMJ Teknik Informatika", nomor_induk="ORG-HMJTI", role=Role.ORGANISASI,
            penanggung_jawab="Ketua HMJ", no_hp="081200000000"))
        if dibuat:
            org.set_password("hmj.ti12345")
            org.save()
        org.sebagai_peran()
        korti = User.objects.filter(role=Role.KORTI).order_by("username").first().sebagai_peran()
        korti2 = User.objects.filter(role=Role.KORTI).order_by("username")[1].sebagai_peran()
        dosen = User.objects.filter(username="ayu.anggreni").first() or User.objects.filter(role=Role.DOSEN).first()
        dosen.sebagai_peran()

        hari_ini = waktu.hari_ini()
        besok = hari_ini + timedelta(days=1)
        aula = Ruangan.objects.filter(nama__icontains="Aula").first() or Ruangan.objects.last()
        contoh = [
            (org, aula, besok, time(15, 0), time(17, 0), "Rapat kerja HMJ", PemakaiTipe.ORGANISASI, org.nama),
            (korti, Ruangan.objects.order_by("nama")[2], besok, time(13, 30), time(15, 0), "Kuliah pengganti",
             PemakaiTipe.KELAS, korti.kelas.kode),
        ]
        for user, ruang, tgl, m, sl, kep, tipe, pem in contoh:
            try:
                s.buat_booking(user, ruang, tgl, m, sl, DetailBooking(keperluan=kep, pemakai_tipe=tipe, pemakai=pem))
            except BookingError as e:
                self.stdout.write(f"  lewati contoh: {e.pesan}")
        try:  # contoh antrean: korti2 antre di Aula yang sudah dipakai HMJ
            s.buat_booking(korti2, aula, besok, time(15, 30), time(16, 30),
                           DetailBooking(keperluan="Latihan presentasi", antre_jika_penuh=True))
        except BookingError as e:
            self.stdout.write(f"  lewati antrean: {e.pesan}")
        try:  # contoh pengajuan jadwal tetap korti (menunggu persetujuan admin)
            mulai = hari_ini + timedelta(days=7)
            ruang = Ruangan.objects.order_by("-kapasitas").first()
            s.buat_jadwal_tetap(korti, ruang, mulai, time(19, 30), time(21, 20),
                                DetailBooking(keperluan="Asistensi praktikum", kelas=korti.kelas), jumlah_minggu=4)
        except BookingError as e:
            self.stdout.write(f"  lewati pengajuan: {e.pesan}")
        for i, jam in enumerate([time(10, 0), time(13, 0)]):
            SlotKonsultasi.objects.get_or_create(
                dosen=dosen, tanggal=hari_ini + timedelta(days=2 + i), jam_mulai=jam,
                defaults=dict(nama=f"Konsultasi {dosen.nama}", jam_selesai=time(jam.hour + 1, 0), kuota=3,
                              lokasi="Ruang Dosen Lt. 2", kode_akses="KONSUL"))
        self.stdout.write("Contoh demo dibuat: organisasi hmj.ti / hmj.ti12345, booking, antrean, pengajuan korti, slot konsultasi.")
