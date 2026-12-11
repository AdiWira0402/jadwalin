"""
Sesuatu yang bisa dibooking (Resource) dan transaksi booking.

Konsep OOP:
- Inheritance   : Resource (induk) -> Ruangan, SlotKonsultasi. Di database memakai
                  pola "multi-table inheritance": 1 tabel induk + 1 tabel per turunan.
- Polymorphism  : validasi_waktu(), pesan_bentrok(), kapasitas_bersamaan(),
                  boleh_dibooking_oleh() di-override di tiap turunan. BookingService
                  cukup memanggil resource.validasi_waktu(...) tanpa tahu jenisnya.
- Encapsulation : Booking.selesai dan Booking.status_tampil dihitung sendiri oleh objek.
- Enum          : StatusBooking dan JenisBooking, lengkap dengan method.
"""
import uuid

from django.conf import settings
from django.db import models

from apps.akun.models import PemakaiTipe
from apps.core import waktu


class StatusBooking(models.TextChoices):
    AKTIF = "AKTIF", "Aktif"
    MENUNGGU = "MENUNGGU", "Menunggu persetujuan"
    ANTRE = "ANTRE", "Antre"
    DITOLAK = "DITOLAK", "Ditolak"
    DIBATALKAN = "DIBATALKAN", "Dibatalkan"

    @classmethod
    def menempati_slot(cls):
        """Status yang membuat slot dianggap terisi."""
        return [cls.AKTIF, cls.MENUNGGU]

    @classmethod
    def masih_berjalan(cls):
        return [cls.AKTIF, cls.MENUNGGU, cls.ANTRE]


class JenisBooking(models.TextChoices):
    INSIDENTAL = "INSIDENTAL", "Insidental"
    TETAP = "TETAP", "Jadwal tetap"
    KONSULTASI = "KONSULTASI", "Konsultasi"


class Resource(models.Model):
    """Induk semua yang bisa dibooking. Jangan dibuat langsung, pakai turunannya."""

    nama = models.CharField(max_length=100)

    class Meta:
        ordering = ["nama"]

    def __str__(self):
        return self.nama

    def konkret(self):
        """Kembalikan objek turunan (Ruangan / SlotKonsultasi)."""
        for nama in ("ruangan", "slotkonsultasi"):
            anak = getattr(self, nama, None)
            if anak is not None:
                return anak
        return self

    # --- method yang di-override turunan -------------------------------
    def kapasitas_bersamaan(self):
        return 1

    def boleh_dibooking_oleh(self, user):
        return False

    def validasi_waktu(self, tanggal, mulai, selesai, jenis):
        """Kembalikan pesan error (str) atau None kalau waktu valid."""
        if selesai <= mulai:
            return "Jam selesai harus setelah jam mulai."
        if waktu.sudah_lewat(tanggal, mulai):
            return "Waktu yang sudah lewat tidak bisa dibooking."
        return None

    def pesan_bentrok(self, bentrok):
        return f"{self.nama} sudah terisi pada jam itu."

    @property
    def label_jenis(self):
        return "Resource"


class Ruangan(Resource):
    gedung = models.CharField(max_length=50)
    kapasitas = models.PositiveIntegerField()
    fasilitas = models.CharField(max_length=200, blank=True)
    aktif = models.BooleanField(default=True, help_text="Ruangan nonaktif tidak bisa dibooking")

    class Meta:
        ordering = ["gedung", "nama"]
        verbose_name_plural = "ruangan"

    def boleh_dibooking_oleh(self, user):
        return self.aktif and user.boleh_booking_ruangan()

    def validasi_waktu(self, tanggal, mulai, selesai, jenis):
        error = super().validasi_waktu(tanggal, mulai, selesai, jenis)
        if error:
            return error
        if mulai < waktu.jam_buka() or selesai > waktu.jam_tutup():
            return f"Ruangan hanya bisa dibooking {settings.JAM_BUKA}-{settings.JAM_TUTUP}."
        if jenis == JenisBooking.INSIDENTAL and waktu.durasi_jam(mulai, selesai) > settings.BATAS_JAM_INSIDENTAL:
            return f"Booking insidental maksimal {settings.BATAS_JAM_INSIDENTAL} jam."
        return None

    def pesan_bentrok(self, bentrok):
        if bentrok.jenis == JenisBooking.TETAP:
            return (f"{self.nama} dipakai jadwal kuliah tetap {bentrok.jam_mulai:%H.%M}-{bentrok.jam_selesai:%H.%M}. "
                    "Batalkan pertemuan itu dulu kalau memang kosong.")
        return f"{self.nama} sudah dibooking {bentrok.jam_mulai:%H.%M}-{bentrok.jam_selesai:%H.%M}."

    @property
    def label_jenis(self):
        return "Ruangan"


class SlotKonsultasi(Resource):
    dosen = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="slot_konsultasi")
    mata_kuliah = models.ForeignKey("akademik.MataKuliah", on_delete=models.SET_NULL, null=True, blank=True,
                                    help_text="Kosong = untuk semua kelas yang diampu")
    tanggal = models.DateField()
    jam_mulai = models.TimeField()
    jam_selesai = models.TimeField()
    kuota = models.PositiveSmallIntegerField(default=1)
    lokasi = models.CharField(max_length=100)
    kode_akses = models.CharField(max_length=20, blank=True,
                                  help_text="Untuk mahasiswa di luar kelas yang diampu (opsional)")

    class Meta:
        ordering = ["tanggal", "jam_mulai"]
        verbose_name = "slot konsultasi"
        verbose_name_plural = "slot konsultasi"

    def kapasitas_bersamaan(self):
        return self.kuota

    def boleh_dibooking_oleh(self, user):
        return user.boleh_booking_konsultasi()

    def validasi_waktu(self, tanggal, mulai, selesai, jenis):
        error = super().validasi_waktu(tanggal, mulai, selesai, jenis)
        if error:
            return error
        if (tanggal, mulai, selesai) != (self.tanggal, self.jam_mulai, self.jam_selesai):
            return "Konsultasi hanya bisa diambil sesuai jadwal slot."
        return None

    def pesan_bentrok(self, bentrok):
        return f"Kuota slot konsultasi ini ({self.kuota} orang) sudah penuh."

    @property
    def label_jenis(self):
        return "Konsultasi"

    def diampu_untuk(self, kelas):
        """True kalau dosen ini mengampu kelas tsb (sesuai MK slot kalau diisi)."""
        if kelas is None:
            return False
        q = self.dosen.mengampu.filter(kelas=kelas)
        if self.mata_kuliah_id:
            q = q.filter(mata_kuliah_id=self.mata_kuliah_id)
        return q.exists()

    def cek_kode_akses(self, kode):
        return bool(self.kode_akses) and (kode or "").strip().lower() == self.kode_akses.strip().lower()


class JadwalTetap(models.Model):
    """Satu rangkaian jadwal mingguan. Pertemuannya disimpan di Booking (jadwal_tetap = ini)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ruangan = models.ForeignKey(Ruangan, on_delete=models.CASCADE, related_name="jadwal_tetap")
    pemohon = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="jadwal_tetap")
    hari = models.PositiveSmallIntegerField(help_text="0 = Senin ... 6 = Minggu")
    jam_mulai = models.TimeField()
    jam_selesai = models.TimeField()
    sesi = models.CharField(max_length=10, blank=True)
    keperluan = models.CharField(max_length=200)
    mata_kuliah = models.ForeignKey("akademik.MataKuliah", on_delete=models.SET_NULL, null=True, blank=True)
    kelas = models.ForeignKey("akademik.Kelas", on_delete=models.SET_NULL, null=True, blank=True)
    pemakai_tipe = models.CharField(max_length=12, choices=PemakaiTipe.choices, default=PemakaiTipe.KELAS)
    pemakai = models.CharField(max_length=100, blank=True)
    semester = models.ForeignKey("akademik.Semester", on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=12, choices=StatusBooking.choices, default=StatusBooking.AKTIF)
    catatan = models.CharField(max_length=200, blank=True)
    dibuat_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["hari", "jam_mulai"]
        verbose_name = "jadwal tetap"
        verbose_name_plural = "jadwal tetap"

    def __str__(self):
        return f"{self.nama_hari} {self.jam_mulai:%H.%M} {self.ruangan} {self.keperluan}"

    @property
    def nama_hari(self):
        return waktu.NAMA_HARI[self.hari]

    def dosen_pengampu(self):
        if not (self.mata_kuliah_id and self.kelas_id):
            return []
        return [p.dosen for p in self.mata_kuliah.pengampu.filter(kelas_id=self.kelas_id).select_related("dosen")]


class Booking(models.Model):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="booking")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="booking")
    tanggal = models.DateField()
    jam_mulai = models.TimeField()
    jam_selesai = models.TimeField()
    keperluan = models.CharField(max_length=200)
    jenis = models.CharField(max_length=12, choices=JenisBooking.choices, default=JenisBooking.INSIDENTAL)
    jadwal_tetap = models.ForeignKey(JadwalTetap, on_delete=models.CASCADE, null=True, blank=True,
                                     related_name="pertemuan")
    status = models.CharField(max_length=12, choices=StatusBooking.choices, default=StatusBooking.AKTIF)
    mata_kuliah = models.ForeignKey("akademik.MataKuliah", on_delete=models.SET_NULL, null=True, blank=True)
    pemakai_tipe = models.CharField(max_length=12, choices=PemakaiTipe.choices, blank=True)
    pemakai = models.CharField("dipakai oleh", max_length=100, blank=True)
    kelas_tambahan = models.ManyToManyField("akademik.Kelas", blank=True, related_name="booking_gabungan",
                                            help_text="Kelas lain yang ikut (kuliah gabungan)")
    catatan = models.CharField(max_length=200, blank=True)
    dibuat_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-tanggal", "-jam_mulai"]
        # Index = struktur B-tree di database. Query "jadwal tanggal X" atau "jadwal kelas Y"
        # langsung melompat ke barisnya tanpa membaca seluruh tabel.
        indexes = [
            models.Index(fields=["resource", "tanggal", "status"], name="idx_cek_bentrok"),
            models.Index(fields=["tanggal", "jam_mulai"], name="idx_booking_tanggal"),
            models.Index(fields=["pemakai_tipe", "pemakai", "tanggal"], name="idx_booking_pemakai"),
            models.Index(fields=["mata_kuliah", "tanggal"], name="idx_booking_mk"),
        ]

    def __str__(self):
        return f"{self.resource} {self.tanggal} {self.jam_mulai:%H.%M}-{self.jam_selesai:%H.%M}"

    @property
    def hari(self):
        return waktu.hari_dari(self.tanggal)

    @property
    def selesai(self):
        """Booking aktif yang waktunya sudah lewat dianggap Selesai (tidak disimpan di database)."""
        return self.status == StatusBooking.AKTIF and waktu.sudah_lewat(self.tanggal, self.jam_selesai)

    @property
    def sudah_lewat(self):
        return waktu.sudah_lewat(self.tanggal, self.jam_mulai)

    @property
    def status_tampil(self):
        return "Selesai" if self.selesai else self.get_status_display()

    @property
    def kelas_css(self):
        if self.selesai or self.status in (StatusBooking.DIBATALKAN, StatusBooking.DITOLAK):
            return "mati"
        return self.status.lower()

    @property
    def bisa_dibatalkan(self):
        return self.status in StatusBooking.masih_berjalan() and not self.sudah_lewat

    @property
    def pemakai_tampil(self):
        if self.pemakai_tipe == PemakaiTipe.KELAS and self.pemakai:
            from apps.akademik.models import Kelas

            k = Kelas.objects.filter(kode=self.pemakai).select_related("prodi").first()
            nama = k.nama_tampil if k else self.pemakai
            if self.pk:
                lain = [x.nama_tampil for x in self.kelas_tambahan.select_related("prodi")]
                if lain:
                    nama = " + ".join([nama] + lain)
            return nama
        return self.pemakai or "-"

    def posisi_antrean(self):
        if self.status != StatusBooking.ANTRE:
            return None
        return Booking.objects.filter(
            resource_id=self.resource_id, tanggal=self.tanggal, status=StatusBooking.ANTRE,
            jam_mulai__lt=self.jam_selesai, jam_selesai__gt=self.jam_mulai, id__lt=self.id,
        ).count() + 1
