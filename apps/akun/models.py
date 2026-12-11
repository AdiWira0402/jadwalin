"""
Pengguna Jadwalin.

Konsep OOP yang dipakai (bahan penjelasan ke dosen):
- Inheritance   : User (induk) -> Admin, Dosen, Mahasiswa, Organisasi.
                  Korti -> Mahasiswa (multilevel inheritance).
- Polymorphism  : setiap role meng-override method yang sama, misalnya
                  boleh_buat_jadwal_tetap(), butuh_persetujuan_jadwal_tetap(),
                  daftar_menu(), info_profil(). Kode lain cukup memanggil
                  user.boleh_buat_jadwal_tetap() tanpa if-else role.
- super()       : Korti.info_profil() memanggil super().info_profil() milik Mahasiswa.
- Factory       : User.kelas_peran(role) memilih class turunan yang tepat.

Di database semua role tetap disimpan di satu tabel (kolom role). Class turunan
memakai "proxy model" Django: datanya sama, perilakunya berbeda.
"""
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.menu import Menu


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Admin"
    DOSEN = "DOSEN", "Dosen"
    KORTI = "KORTI", "Korti"
    MAHASISWA = "MAHASISWA", "Mahasiswa"
    ORGANISASI = "ORGANISASI", "Organisasi"


class PemakaiTipe(models.TextChoices):
    KELAS = "KELAS", "Kelas"
    ORGANISASI = "ORGANISASI", "Organisasi"
    UMUM = "UMUM", "Umum"


class PenggunaManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra):
        extra.setdefault("role", Role.ADMIN)
        extra.setdefault("nama", username)
        extra.setdefault("nomor_induk", username)
        return super().create_superuser(username, email, password, **extra)


class ModeAI(models.TextChoices):
    TANYA = "TANYA", "Tanya dulu (saya klik Setujui)"
    LANGSUNG = "LANGSUNG", "Langsung jalankan kalau pilihannya jelas"


class User(AbstractUser):
    # first_name/last_name bawaan Django diganti satu kolom nama
    first_name = None
    last_name = None

    nama = models.CharField(max_length=100)
    nomor_induk = models.CharField("NIM / NIP / kode", max_length=30, db_index=True)
    role = models.CharField(max_length=12, choices=Role.choices, db_index=True)
    kelas = models.ForeignKey("akademik.Kelas", on_delete=models.PROTECT, null=True, blank=True,
                              related_name="anggota")
    penanggung_jawab = models.CharField(max_length=100, blank=True)
    no_hp = models.CharField("No. HP", max_length=20, blank=True)
    wajib_ganti_password = models.BooleanField(default=False)
    mode_profesional = models.BooleanField("Mode profesional (admin)", default=False,
                                           help_text="Tampilan padat mirip aplikasi desktop v4, untuk admin di laptop.")
    mode_ai = models.CharField("Izin asisten AI", max_length=10, choices=ModeAI.choices, default=ModeAI.TANYA)

    REQUIRED_FIELDS = ["email"]
    objects = PenggunaManager()

    class Meta:
        ordering = ["role", "nama"]
        verbose_name = "pengguna"
        verbose_name_plural = "pengguna"

    def __str__(self):
        return self.nama or self.username

    # ------------------------------------------------------------------
    # Factory: pilih class turunan sesuai role
    # ------------------------------------------------------------------
    @staticmethod
    def kelas_peran(role):
        return {
            Role.ADMIN: Admin,
            Role.DOSEN: Dosen,
            Role.KORTI: Korti,
            Role.MAHASISWA: Mahasiswa,
            Role.ORGANISASI: Organisasi,
        }.get(role, User)

    def sebagai_peran(self):
        """Ubah objek ini menjadi class turunannya (Dosen, Korti, ...) tanpa query baru."""
        kelas = User.kelas_peran(self.role)
        if self.__class__ is not kelas:
            self.__class__ = kelas
        return self

    def clean(self):
        super().clean()
        perlu_kelas = self.role in (Role.MAHASISWA, Role.KORTI)
        if perlu_kelas and not self.kelas_id:
            raise ValidationError({"kelas": "Mahasiswa dan korti wajib punya kelas."})
        if not perlu_kelas:
            self.kelas = None

    def save(self, *args, **kwargs):
        self.is_staff = self.role == Role.ADMIN
        super().save(*args, **kwargs)

    # ------------------------------------------------------------------
    # Perilaku bawaan (di-override oleh turunan)
    # ------------------------------------------------------------------
    @property
    def nama_role(self):
        return self.get_role_display()

    @property
    def inisial(self):
        kata = [k for k in (self.nama or self.username).replace(",", " ").split() if k[0].isalpha()]
        return "".join(k[0] for k in kata[:2]).upper() or "?"

    def daftar_menu(self):
        return [Menu.DASHBOARD, Menu.ASISTEN, Menu.ASISTEN, Menu.PROFIL]

    def label_nomor_induk(self):
        return "Nomor induk"

    def boleh_booking_ruangan(self):
        return False

    def boleh_buat_jadwal_tetap(self):
        return False

    def butuh_persetujuan_jadwal_tetap(self):
        return False

    def boleh_booking_konsultasi(self):
        return False

    def adalah_admin(self):
        return False

    def boleh_membatalkan(self, booking):
        """Pemilik booking boleh membatalkan miliknya sendiri."""
        return booking.user_id == self.pk

    def pemakai_default(self):
        """(tipe, nama) yang otomatis terisi di kolom 'Dipakai oleh'."""
        return (PemakaiTipe.UMUM, "")

    def info_profil(self):
        """Daftar (label, nilai) untuk kartu identitas di halaman Profil."""
        return [
            ("Username", self.username),
            (self.label_nomor_induk(), self.nomor_induk),
            ("Role", self.nama_role),
        ]


class PeranManager(PenggunaManager):
    use_in_migrations = False

    def __init__(self, *roles):
        super().__init__()
        self.roles = roles

    def get_queryset(self):
        return super().get_queryset().filter(role__in=self.roles)


class Admin(User):
    objects = PeranManager(Role.ADMIN)

    class Meta:
        proxy = True

    def daftar_menu(self):
        return [Menu.DASHBOARD, Menu.ASISTEN, Menu.CARI, Menu.BOOKING, Menu.JADWAL_TETAP,
                Menu.MASTER, Menu.RIWAYAT, Menu.PROFIL]

    def label_nomor_induk(self):
        return "ID pegawai"

    def boleh_booking_ruangan(self):
        return True

    def boleh_buat_jadwal_tetap(self):
        return True

    def adalah_admin(self):
        return True

    def boleh_membatalkan(self, booking):
        return True

    def info_profil(self):
        return super().info_profil() + [("Hak akses", "Semua data fakultas")]


class Dosen(User):
    objects = PeranManager(Role.DOSEN)

    class Meta:
        proxy = True

    def daftar_menu(self):
        return [Menu.DASHBOARD, Menu.ASISTEN, Menu.CARI, Menu.BOOKING, Menu.JADWAL_SAYA,
                Menu.KELOLA_SLOT, Menu.RIWAYAT, Menu.PROFIL]

    def label_nomor_induk(self):
        return "NIP"

    def boleh_booking_ruangan(self):
        return True

    def boleh_buat_jadwal_tetap(self):
        return True

    def boleh_membatalkan(self, booking):
        # Dosen juga boleh membatalkan peserta di slot konsultasi miliknya.
        if super().boleh_membatalkan(booking):
            return True
        slot = getattr(booking.resource, "slotkonsultasi", None)
        return slot is not None and slot.dosen_id == self.pk


class Mahasiswa(User):
    objects = PeranManager(Role.MAHASISWA, Role.KORTI)

    class Meta:
        proxy = True

    def daftar_menu(self):
        return [Menu.DASHBOARD, Menu.ASISTEN, Menu.JADWAL_SAYA, Menu.KONSULTASI, Menu.RIWAYAT, Menu.PROFIL]

    def label_nomor_induk(self):
        return "NIM"

    def boleh_booking_konsultasi(self):
        return True

    def info_profil(self):
        data = super().info_profil()
        if self.kelas_id:
            k = self.kelas
            data += [("Program studi", k.prodi.nama), ("Angkatan", k.angkatan), ("Kelas", k.nama_tampil)]
        return data


class Korti(Mahasiswa):
    """Korti adalah mahasiswa dengan hak tambahan: booking ruangan untuk kelasnya."""

    objects = PeranManager(Role.KORTI)

    class Meta:
        proxy = True

    def daftar_menu(self):
        return [Menu.DASHBOARD, Menu.ASISTEN, Menu.CARI, Menu.BOOKING, Menu.JADWAL_SAYA,
                Menu.KONSULTASI, Menu.RIWAYAT, Menu.PROFIL]

    def boleh_booking_ruangan(self):
        return True

    def boleh_buat_jadwal_tetap(self):
        return True

    def butuh_persetujuan_jadwal_tetap(self):
        return True  # korti hanya mahasiswa, jadwal tetapnya perlu disetujui admin

    def pemakai_default(self):
        return (PemakaiTipe.KELAS, self.kelas.kode if self.kelas_id else "")

    def info_profil(self):
        return super().info_profil() + [("Jabatan", "Koordinator tingkat (korti)")]


class Organisasi(User):
    objects = PeranManager(Role.ORGANISASI)

    class Meta:
        proxy = True

    def daftar_menu(self):
        return [Menu.DASHBOARD, Menu.ASISTEN, Menu.CARI, Menu.BOOKING, Menu.JADWAL_SAYA, Menu.RIWAYAT, Menu.PROFIL]

    def label_nomor_induk(self):
        return "Kode organisasi"

    def boleh_booking_ruangan(self):
        return True

    def pemakai_default(self):
        return (PemakaiTipe.ORGANISASI, self.nama)

    def info_profil(self):
        return super().info_profil() + [
            ("Penanggung jawab", self.penanggung_jawab or "-"),
            ("No. HP", self.no_hp or "-"),
        ]


class LogAktivitas(models.Model):
    """Catatan aktivitas penting (audit log) untuk keamanan dan penelusuran."""

    waktu = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    aksi = models.CharField(max_length=50)
    detail = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-waktu"]
        verbose_name_plural = "log aktivitas"

    def __str__(self):
        return f"{self.waktu:%Y-%m-%d %H:%M} {self.user} {self.aksi}"

    @classmethod
    def catat(cls, user, aksi, detail=""):
        import logging

        logging.getLogger("jadwalin.audit").info("%s %s %s", getattr(user, "username", "-"), aksi, detail)
        return cls.objects.create(user=user if getattr(user, "pk", None) else None, aksi=aksi, detail=detail[:500])


class PermintaanReset(models.Model):
    """Permintaan reset password dari halaman login.

    Demi keamanan, permintaan ini TIDAK mengubah apa pun secara otomatis.
    Admin wajib memastikan dulu bahwa yang meminta benar pemilik akun
    (misalnya lewat WhatsApp resmi prodi atau bertemu langsung), baru menekan Reset.
    """

    class Status(models.TextChoices):
        BARU = "BARU", "Baru"
        SELESAI = "SELESAI", "Sudah direset"
        DITOLAK = "DITOLAK", "Ditolak"

    username = models.CharField("Username / NIM / NIP", max_length=150)
    nama = models.CharField(max_length=100)
    kontak = models.CharField("No. HP / email yang bisa dihubungi", max_length=100)
    pesan = models.CharField(max_length=300, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name="permintaan_reset")
    ip = models.GenericIPAddressField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.BARU, db_index=True)
    dibuat_pada = models.DateTimeField(auto_now_add=True)
    diproses_oleh = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    diproses_pada = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-dibuat_pada"]
        verbose_name_plural = "permintaan reset password"

    def __str__(self):
        return f"{self.username} ({self.get_status_display()})"


class Notifikasi(models.Model):
    """Pemberitahuan di dalam aplikasi (ikon lonceng), misalnya saat jadwal kuliah dipindah."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifikasi")
    judul = models.CharField(max_length=120)
    isi = models.CharField(max_length=500, blank=True)
    tautan = models.CharField(max_length=200, blank=True)
    dibaca = models.BooleanField(default=False, db_index=True)
    dibuat_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-dibuat_pada"]
        verbose_name_plural = "notifikasi"

    def __str__(self):
        return f"{self.user} {self.judul}"

    @classmethod
    def kirim(cls, users, judul, isi="", tautan="", kecuali=None):
        """Kirim ke banyak user sekaligus (satu query bulk insert)."""
        kecuali_id = getattr(kecuali, "pk", None)
        daftar = [cls(user=u, judul=judul[:120], isi=isi[:500], tautan=tautan[:200])
                  for u in {u.pk: u for u in users}.values() if u.pk != kecuali_id]
        cls.objects.bulk_create(daftar)
        if daftar:
            # Push notification ke HP (aplikasi Flutter). Berjalan di thread latar, tidak memperlambat request.
            from . import push
            push.kirim_latar([n.user_id for n in daftar], judul[:120], isi[:500], tautan[:200])
        return len(daftar)

    @classmethod
    def kirim_ke_kelas(cls, kelas_list, judul, isi="", tautan="", dosen=(), kecuali=None):
        """Semua mahasiswa di kelas-kelas tsb + dosen yang disebut."""
        users = list(User.objects.filter(kelas__in=kelas_list)) + list(dosen)
        return cls.kirim(users, judul, isi, tautan, kecuali=kecuali)


class Perangkat(models.Model):
    """HP yang memasang aplikasi Jadwalin. Token FCM dipakai untuk mengirim push notification."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="perangkat")
    token = models.CharField(max_length=300, unique=True)
    platform = models.CharField(max_length=20, default="android")
    dibuat_pada = models.DateTimeField(auto_now_add=True)
    terakhir_aktif = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "perangkat"

    def __str__(self):
        return f"{self.user} {self.platform}"
