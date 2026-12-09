"""
Struktur akademik: Fakultas -> Jurusan -> Prodi -> Kelas, mata kuliah,
pengampu, dan kalender (jam kuliah, semester, tanggal libur).

Konsep OOP:
- Encapsulation: validasi data ada di method clean() masing-masing class,
  jadi aturan tidak tersebar di tampilan.
- Static/class method: Kelas.semester_ke() menghitung nomor semester.
"""
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.db import models


class Fakultas(models.Model):
    kode = models.CharField(max_length=10, unique=True)
    nama = models.CharField(max_length=100)

    class Meta:
        ordering = ["kode"]
        verbose_name_plural = "fakultas"

    def __str__(self):
        return f"{self.kode} - {self.nama}"


class Jurusan(models.Model):
    nama = models.CharField(max_length=100, unique=True)
    fakultas = models.ForeignKey(Fakultas, on_delete=models.PROTECT, related_name="jurusan")

    class Meta:
        ordering = ["nama"]
        verbose_name_plural = "jurusan"

    def __str__(self):
        return self.nama


class Prodi(models.Model):
    kode = models.CharField(max_length=10, unique=True)
    nama = models.CharField(max_length=100)
    jurusan = models.ForeignKey(Jurusan, on_delete=models.PROTECT, related_name="prodi")

    class Meta:
        ordering = ["kode"]
        verbose_name_plural = "prodi"

    def __str__(self):
        return f"{self.kode} - {self.nama}"


class Kelas(models.Model):
    """Kelas = prodi + angkatan + label. Contoh tampil: "3 SI - IKI"."""

    kode = models.CharField(max_length=30, unique=True, editable=False)
    prodi = models.ForeignKey(Prodi, on_delete=models.PROTECT, related_name="kelas")
    angkatan = models.PositiveIntegerField()
    label = models.CharField(max_length=20, help_text="Contoh: A, B, IKI")

    class Meta:
        ordering = ["prodi__kode", "-angkatan", "label"]
        verbose_name_plural = "kelas"
        constraints = [
            models.UniqueConstraint(fields=["prodi", "angkatan", "label"], name="uk_kelas_prodi_angkatan_label")
        ]

    def __str__(self):
        return self.nama_tampil

    @staticmethod
    def semester_ke(angkatan, pada=None):
        """Agustus-Desember = semester ganjil, Januari-Juli = genap."""
        pada = pada or date.today()
        nilai = (pada.year - angkatan) * 2 + (1 if pada.month >= 8 else 0)
        return max(nilai, 1)

    @staticmethod
    def buat_kode(prodi_kode, angkatan, label):
        return f"{prodi_kode}-{angkatan}-{label}".upper()

    @property
    def nama_tampil(self):
        return f"{self.semester_ke(self.angkatan)} {self.prodi.kode} - {self.label}"

    def clean(self):
        tahun_ini = date.today().year
        if not 1990 <= (self.angkatan or 0) <= tahun_ini + 1:
            raise ValidationError({"angkatan": "Angkatan tidak masuk akal."})
        self.label = (self.label or "").strip().upper()
        if not self.label:
            raise ValidationError({"label": "Label wajib diisi."})

    def save(self, *args, **kwargs):
        self.label = self.label.strip().upper()
        self.kode = self.buat_kode(self.prodi.kode, self.angkatan, self.label)
        super().save(*args, **kwargs)


class MataKuliah(models.Model):
    kode = models.CharField(max_length=20, unique=True)
    nama = models.CharField(max_length=100)
    sks = models.PositiveSmallIntegerField()
    prodi = models.ForeignKey(Prodi, on_delete=models.SET_NULL, null=True, blank=True, related_name="mata_kuliah")

    class Meta:
        ordering = ["kode"]
        verbose_name = "mata kuliah"
        verbose_name_plural = "mata kuliah"

    def __str__(self):
        return f"{self.kode} {self.nama}"

    def clean(self):
        if not 1 <= (self.sks or 0) <= 24:
            raise ValidationError({"sks": "SKS harus 1 sampai 24."})


class Pengampu(models.Model):
    """Dosen X mengampu mata kuliah Y di kelas Z. Satu MK boleh lebih dari satu dosen."""

    dosen = models.ForeignKey("akun.User", on_delete=models.CASCADE, related_name="mengampu",
                              limit_choices_to={"role": "DOSEN"})
    mata_kuliah = models.ForeignKey(MataKuliah, on_delete=models.CASCADE, related_name="pengampu")
    kelas = models.ForeignKey(Kelas, on_delete=models.CASCADE, related_name="pengampu")

    class Meta:
        verbose_name_plural = "pengampu"
        ordering = ["kelas__kode", "mata_kuliah__kode"]
        constraints = [
            models.UniqueConstraint(fields=["mata_kuliah", "kelas", "dosen"], name="uk_pengampu")
        ]

    def __str__(self):
        return f"{self.dosen} - {self.mata_kuliah.kode} - {self.kelas}"

    def clean(self):
        if self.dosen_id and self.dosen.role != "DOSEN":
            raise ValidationError({"dosen": "User ini bukan dosen."})


class JamKuliah(models.Model):
    kode = models.CharField(max_length=2, unique=True)
    jam_mulai = models.TimeField()
    jam_selesai = models.TimeField()

    class Meta:
        ordering = ["jam_mulai"]
        verbose_name = "jam kuliah"
        verbose_name_plural = "jam kuliah"

    def __str__(self):
        return f"{self.kode} ({self.jam_mulai:%H.%M}-{self.jam_selesai:%H.%M})"

    def clean(self):
        if self.jam_mulai and self.jam_selesai and self.jam_selesai <= self.jam_mulai:
            raise ValidationError("Jam selesai harus setelah jam mulai.")

    @classmethod
    def rentang_sesi(cls, teks):
        """'A-C' -> (07:30, 10:20). Juga menerima '07:30-10:20'. Mengembalikan None jika tidak dikenal."""
        from apps.core.waktu import parse_jam

        teks = (teks or "").strip().upper().replace(" ", "")
        if not teks:
            return None
        bagian = teks.split("-")
        if len(bagian) == 2 and (":" in teks or "." in teks):
            try:
                return parse_jam(bagian[0]), parse_jam(bagian[1])
            except (ValueError, IndexError):
                return None
        awal = cls.objects.filter(kode=bagian[0]).first()
        akhir = cls.objects.filter(kode=bagian[-1]).first()
        if not awal or not akhir or akhir.jam_selesai <= awal.jam_mulai:
            return None
        return awal.jam_mulai, akhir.jam_selesai


class Semester(models.Model):
    nama = models.CharField(max_length=40, unique=True, help_text="Contoh: Genap 2026/2027")
    tanggal_mulai = models.DateField()
    tanggal_selesai = models.DateField()
    aktif = models.BooleanField(default=False)

    class Meta:
        ordering = ["-tanggal_mulai"]

    def __str__(self):
        return self.nama

    def clean(self):
        if self.tanggal_mulai and self.tanggal_selesai and self.tanggal_selesai <= self.tanggal_mulai:
            raise ValidationError("Tanggal selesai harus setelah tanggal mulai.")

    def save(self, *args, **kwargs):
        if not self.tanggal_selesai and self.tanggal_mulai:
            self.tanggal_selesai = self.tanggal_mulai + timedelta(weeks=16) - timedelta(days=1)
        super().save(*args, **kwargs)
        if self.aktif:
            Semester.objects.exclude(pk=self.pk).filter(aktif=True).update(aktif=False)

    @classmethod
    def aktif_sekarang(cls):
        return cls.objects.filter(aktif=True).first()


class TanggalLibur(models.Model):
    tanggal = models.DateField(unique=True)
    keterangan = models.CharField(max_length=100)

    class Meta:
        ordering = ["tanggal"]
        verbose_name = "tanggal libur"
        verbose_name_plural = "tanggal libur"

    def __str__(self):
        return f"{self.tanggal:%d-%m-%Y} {self.keterangan}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Menambah libur otomatis membatalkan pertemuan jadwal tetap pada tanggal itu.
        from apps.booking.services import BookingService

        BookingService().batalkan_karena_libur(self.tanggal, self.keterangan)
