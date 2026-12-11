"""
Format CSV untuk impor/ekspor massal.

Cara kerja (dipakai juga untuk edit & hapus massal):
- Baris dicocokkan lewat KUNCI ALAMI (username, kode, nama ruangan, ...), bukan id
  database. Jadi file dari laptop/database lain tetap cocok, karena id otomatis
  bisa berbeda di tiap database tapi kodenya sama.
- Kunci sudah ada  -> data DIPERBARUI (kalau isinya berbeda) atau dilewati.
- Kunci belum ada  -> data BARU.
- Kolom aksi = HAPUS -> data DIHAPUS (user yang punya riwayat dinonaktifkan).

Konsep OOP:
- Abstract class + Template Method: FormatCsv menentukan alur (cari -> isi -> simpan).
  Turunan hanya mengisi bagian yang berbeda: cari(), isi(), ke_baris().
- Polymorphism: Importer memproses daftar FormatCsv tanpa tahu jenis datanya.
"""
import re
from abc import ABC, abstractmethod
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.forms.models import model_to_dict

from apps.akademik.models import (Fakultas, JamKuliah, Jurusan, Kelas, MataKuliah, Pengampu, Prodi, Semester,
                                  TanggalLibur)
from apps.akun.models import PemakaiTipe, Role, User
from apps.booking.models import JadwalTetap, Ruangan, StatusBooking
from apps.core import waktu

YA = {"ya", "y", "yes", "true", "1", "aktif"}
TIDAK = {"tidak", "t", "no", "false", "0", "nonaktif"}


def ya_tidak(teks, default=True):
    t = (teks or "").strip().lower()
    if not t:
        return default
    if t in YA:
        return True
    if t in TIDAK:
        return False
    raise ValueError(f"Isi '{teks}' harus ya/tidak.")


def wajib(row, kolom):
    nilai = (row.get(kolom) or "").strip()
    if not nilai:
        raise ValueError(f"Kolom '{kolom}' wajib diisi.")
    return nilai


def angka(row, kolom, wajib_isi=True):
    nilai = (row.get(kolom) or "").strip()
    if not nilai and not wajib_isi:
        return None
    try:
        return int(nilai)
    except ValueError:
        raise ValueError(f"Kolom '{kolom}' harus angka, bukan '{nilai}'.")


class FormatCsv(ABC):
    nama_file = ""
    judul = ""
    kolom = []          # urutan kolom saat ekspor (tanpa 'aksi')
    kunci = ""          # penjelasan kunci untuk halaman bantuan
    contoh = ""         # contoh 1 baris
    contoh_lain = []    # baris contoh tambahan untuk file template
    alias_kolom = []    # nama kolom lain yang juga dikenali (untuk menebak jenis file)
    catatan = ""
    model = None
    bisa_ubah = True

    def __init__(self, dry_run=False, user=None):
        self.dry_run = dry_run
        self.user = user

    # --- yang wajib diisi turunan ---------------------------------------
    @abstractmethod
    def cari(self, row):
        """Cari objek yang sudah ada berdasarkan kunci alami. None kalau belum ada."""

    @abstractmethod
    def isi(self, obj, row):
        """Isi objek (baru kalau obj None) dari baris CSV. Kembalikan objek belum disimpan."""

    @abstractmethod
    def ke_baris(self, obj):
        """Ubah objek menjadi list nilai sesuai self.kolom."""

    # --- perilaku bawaan (boleh di-override) ----------------------------
    def queryset(self):
        return self.model.objects.all()

    def snapshot(self, obj):
        return model_to_dict(obj) if obj is not None and obj.pk else None

    def simpan(self, obj):
        obj.full_clean(validate_unique=True)
        obj.save()

    def hapus(self, obj):
        obj.delete()
        return "dihapus"


class FakultasCsv(FormatCsv):
    nama_file, judul, model = "fakultas.csv", "Fakultas", Fakultas
    kolom, kunci, contoh = ["kode", "nama"], "kode", "FTK,Fakultas Teknik dan Kejuruan"

    def cari(self, row):
        return Fakultas.objects.filter(kode__iexact=wajib(row, "kode")).first()

    def isi(self, obj, row):
        obj = obj or Fakultas()
        obj.kode, obj.nama = wajib(row, "kode").upper(), wajib(row, "nama")
        return obj

    def ke_baris(self, o):
        return [o.kode, o.nama]


class JurusanCsv(FormatCsv):
    nama_file, judul, model = "jurusan.csv", "Jurusan", Jurusan
    kolom, kunci, contoh = ["nama", "fakultas"], "nama", "Teknik Informatika,FTK"

    def cari(self, row):
        return Jurusan.objects.filter(nama__iexact=wajib(row, "nama")).first()

    def isi(self, obj, row):
        obj = obj or Jurusan()
        obj.nama = wajib(row, "nama")
        kode = wajib(row, "fakultas")
        obj.fakultas = Fakultas.objects.filter(kode__iexact=kode).first()
        if not obj.fakultas:
            raise ValueError(f"Fakultas '{kode}' tidak ada.")
        return obj

    def ke_baris(self, o):
        return [o.nama, o.fakultas.kode]


class ProdiCsv(FormatCsv):
    nama_file, judul, model = "prodi.csv", "Prodi", Prodi
    kolom, kunci, contoh = ["kode", "nama", "jurusan"], "kode", "SI,Sistem Informasi,Teknik Informatika"

    def cari(self, row):
        return Prodi.objects.filter(kode__iexact=wajib(row, "kode")).first()

    def isi(self, obj, row):
        obj = obj or Prodi()
        obj.kode, obj.nama = wajib(row, "kode").upper(), wajib(row, "nama")
        nama = wajib(row, "jurusan")
        obj.jurusan = Jurusan.objects.filter(nama__iexact=nama).first()
        if not obj.jurusan:
            raise ValueError(f"Jurusan '{nama}' tidak ada.")
        return obj

    def ke_baris(self, o):
        return [o.kode, o.nama, o.jurusan.nama]


def cari_kelas(teks, nomor_induk=""):
    """Terima 'SI-2025-IKI', '3 SI - IKI', atau 'SI-IKI' (angkatan ditebak dari 2 digit awal NIM)."""
    t = (teks or "").strip().upper()
    if not t:
        return None
    k = Kelas.objects.filter(kode=t.replace(" ", "")).first()
    if k:
        return k
    m = re.fullmatch(r"(\d+)\s+([A-Z0-9]+)\s*-\s*([A-Z0-9]+)", t)
    if m:
        semester, prodi, label = int(m.group(1)), m.group(2), m.group(3)
        for kelas in Kelas.objects.filter(prodi__kode=prodi, label=label):
            if Kelas.semester_ke(kelas.angkatan) == semester:
                return kelas
        return None
    m = re.fullmatch(r"([A-Z0-9]+)\s*-\s*([A-Z0-9]+)", t)
    if m and re.match(r"\d{2}", nomor_induk or ""):
        angkatan = 2000 + int(nomor_induk[:2])
        return Kelas.objects.filter(prodi__kode=m.group(1), angkatan=angkatan, label=m.group(2)).first()
    return None


class KelasCsv(FormatCsv):
    nama_file, judul, model = "kelas.csv", "Kelas", Kelas
    kolom, kunci = ["kode", "prodi", "angkatan", "label"], "prodi + angkatan + label (kode dibuat otomatis)"
    contoh = "SI-2025-IKI,SI,2025,IKI"
    catatan = "Kolom kode boleh kosong. Nama tampil seperti '3 SI - IKI' dihitung otomatis dari angkatan."

    def _bagian(self, row):
        prodi_kode = wajib(row, "prodi").upper()
        prodi = Prodi.objects.filter(kode=prodi_kode).first()
        if not prodi:
            raise ValueError(f"Prodi '{prodi_kode}' tidak ada.")
        return prodi, angka(row, "angkatan"), wajib(row, "label").upper()

    def cari(self, row):
        kode = (row.get("kode") or "").strip().upper()
        if kode:
            return Kelas.objects.filter(kode=kode).first()
        prodi, angkatan, label = self._bagian(row)
        return Kelas.objects.filter(prodi=prodi, angkatan=angkatan, label=label).first()

    def isi(self, obj, row):
        obj = obj or Kelas()
        obj.prodi, obj.angkatan, obj.label = self._bagian(row)
        return obj

    def ke_baris(self, o):
        return [o.kode, o.prodi.kode, o.angkatan, o.label]


class MataKuliahCsv(FormatCsv):
    nama_file, judul, model = "mata_kuliah.csv", "Mata Kuliah", MataKuliah
    kolom, kunci, contoh = ["kode", "nama", "sks", "prodi"], "kode", "PTI101,Algoritma dan Pemrograman,3,PTI"
    catatan = "Kolom prodi opsional (untuk filter)."

    def cari(self, row):
        return MataKuliah.objects.filter(kode__iexact=wajib(row, "kode")).first()

    def isi(self, obj, row):
        obj = obj or MataKuliah()
        obj.kode, obj.nama, obj.sks = wajib(row, "kode").upper(), wajib(row, "nama"), angka(row, "sks")
        prodi = (row.get("prodi") or "").strip().upper()
        if not prodi:
            # tebak dari awalan kode, misalnya PTI101 -> PTI
            m = re.match(r"[A-Z]+", obj.kode)
            obj.prodi = Prodi.objects.filter(kode=m.group(0)).first() if m else None
        else:
            obj.prodi = Prodi.objects.filter(kode=prodi).first()
            if not obj.prodi:
                raise ValueError(f"Prodi '{prodi}' tidak ada.")
        return obj

    def ke_baris(self, o):
        return [o.kode, o.nama, o.sks, o.prodi.kode if o.prodi_id else ""]


class RuanganCsv(FormatCsv):
    nama_file, judul, model = "ruangan.csv", "Ruangan", Ruangan
    kolom, kunci = ["nama", "gedung", "kapasitas", "fasilitas", "aktif"], "nama"
    contoh = 'A102,Gedung FTK A,45,"Proyektor, AC",ya'

    def cari(self, row):
        return Ruangan.objects.filter(nama__iexact=wajib(row, "nama")).first()

    def isi(self, obj, row):
        obj = obj or Ruangan()
        obj.nama, obj.gedung = wajib(row, "nama"), wajib(row, "gedung")
        obj.kapasitas = angka(row, "kapasitas")
        if obj.kapasitas < 1:
            raise ValueError("Kapasitas minimal 1.")
        obj.fasilitas = (row.get("fasilitas") or "").strip()
        obj.aktif = ya_tidak(row.get("aktif"))
        return obj

    def ke_baris(self, o):
        return [o.nama, o.gedung, o.kapasitas, o.fasilitas, "ya" if o.aktif else "tidak"]

    def hapus(self, obj):
        if obj.booking.exists():
            obj.aktif = False
            obj.save(update_fields=["aktif"])
            return "dinonaktifkan"
        return super().hapus(obj)


class JamKuliahCsv(FormatCsv):
    nama_file, judul, model = "jam_kuliah.csv", "Jam Kuliah", JamKuliah
    kolom, kunci, contoh = ["kode", "jam_mulai", "jam_selesai"], "kode", "A,07:30,08:20"

    def cari(self, row):
        return JamKuliah.objects.filter(kode__iexact=wajib(row, "kode")).first()

    def isi(self, obj, row):
        obj = obj or JamKuliah()
        obj.kode = wajib(row, "kode").upper()
        try:
            obj.jam_mulai, obj.jam_selesai = waktu.parse_jam(wajib(row, "jam_mulai")), waktu.parse_jam(wajib(row, "jam_selesai"))
        except (ValueError, IndexError):
            raise ValueError("Format jam harus 07:30.")
        return obj

    def ke_baris(self, o):
        return [o.kode, f"{o.jam_mulai:%H:%M}", f"{o.jam_selesai:%H:%M}"]


class SemesterCsv(FormatCsv):
    nama_file, judul, model = "semester.csv", "Semester", Semester
    kolom, kunci = ["nama", "tanggal_mulai", "tanggal_selesai", "aktif"], "nama"
    contoh = "Genap 2026/2027,2027-02-15,,ya"
    catatan = "tanggal_selesai kosong = 16 minggu. Hanya satu semester yang boleh aktif."

    def cari(self, row):
        return Semester.objects.filter(nama__iexact=wajib(row, "nama")).first()

    def isi(self, obj, row):
        obj = obj or Semester()
        obj.nama = wajib(row, "nama")
        obj.tanggal_mulai = waktu.parse_tanggal(wajib(row, "tanggal_mulai"))
        selesai = (row.get("tanggal_selesai") or "").strip()
        obj.tanggal_selesai = (waktu.parse_tanggal(selesai) if selesai
                               else obj.tanggal_mulai + timedelta(weeks=16) - timedelta(days=1))
        obj.aktif = ya_tidak(row.get("aktif"), default=False)
        return obj

    def ke_baris(self, o):
        return [o.nama, o.tanggal_mulai.isoformat(), o.tanggal_selesai.isoformat(), "ya" if o.aktif else ""]


class TanggalLiburCsv(FormatCsv):
    nama_file, judul, model = "tanggal_libur.csv", "Tanggal Libur", TanggalLibur
    kolom, kunci, contoh = ["tanggal", "keterangan"], "tanggal", "2026-12-25,Hari Raya Natal"
    catatan = "Pertemuan jadwal tetap pada tanggal libur otomatis dibatalkan."

    def cari(self, row):
        return TanggalLibur.objects.filter(tanggal=waktu.parse_tanggal(wajib(row, "tanggal"))).first()

    def isi(self, obj, row):
        obj = obj or TanggalLibur()
        obj.tanggal = waktu.parse_tanggal(wajib(row, "tanggal"))
        obj.keterangan = wajib(row, "keterangan")
        return obj

    def ke_baris(self, o):
        return [o.tanggal.isoformat(), o.keterangan]


class UserCsv(FormatCsv):
    nama_file, judul, model = "users.csv", "Users", User
    kolom = ["username", "password", "nama", "nomor_induk", "role", "kelas", "email",
             "penanggung_jawab", "no_hp", "aktif"]
    kunci = "username"
    contoh = "26511101,,Kadek Ayu,26511101,KORTI,PTI-2026-A,,,,ya"
    contoh_lain = ["26511102,,Made Bagus,26511102,MAHASISWA,PTI-2026-A,,,,ya",
                   'ayu.anggreni,,"Ayu Anggreni, S.Kom., M.Kom.",197910202007032001,DOSEN,,,,,ya',
                   "hmj.ti,,HMJ Teknik Informatika,ORG-HMJTI,ORGANISASI,,,Ketua HMJ,081200000000,ya"]
    alias_kolom = ["nim", "nip"]
    catatan = ("role: ADMIN, DOSEN, KORTI, MAHASISWA, ORGANISASI. Password kosong = sama dengan nomor induk "
               "dan wajib diganti saat login pertama. Saat ekspor kolom password selalu kosong. "
               "Kelas boleh ditulis SI-2025-IKI, 3 SI - IKI, atau SI-IKI (angkatan dari 2 digit awal NIM). "
               "Kolom 'nim' juga diterima sebagai nama lain 'nomor_induk'.")

    def cari(self, row):
        username = (row.get("username") or row.get("nomor_induk") or row.get("nim") or row.get("nip") or "").strip()
        if not username:
            raise ValueError("Kolom 'username' atau 'nomor_induk' wajib diisi salah satu.")
        return User.objects.filter(username__iexact=username).first()

    def isi(self, obj, row):
        baru = obj is None
        obj = obj or User()
        # Data minimal: username ATAU nomor induk (yang kosong diisi dari yang lain), nama, dan
        # role (boleh kosong kalau kelas diisi: dianggap mahasiswa).
        nomor = (row.get("nomor_induk") or row.get("nim") or row.get("nip") or "").strip()
        obj.username = (row.get("username") or "").strip() or nomor
        obj.nomor_induk = nomor or obj.username
        if not obj.username:
            raise ValueError("Kolom 'username' atau 'nomor_induk' wajib diisi salah satu.")
        obj.nama = wajib(row, "nama")
        role = (row.get("role") or "").strip().upper()
        if not role:
            if not (row.get("kelas") or "").strip():
                raise ValueError("Kolom 'role' wajib diisi (kelas kosong, jadi role tidak bisa ditebak).")
            role = Role.MAHASISWA
        if role not in Role.values:
            raise ValueError(f"Role '{role}' tidak dikenal.")
        obj.role = role
        obj.email = (row.get("email") or "").strip()
        teks_kelas = (row.get("kelas") or "").strip()
        if role in (Role.MAHASISWA, Role.KORTI):
            obj.kelas = cari_kelas(teks_kelas, obj.nomor_induk)
            if not obj.kelas:
                raise ValueError(f"Kelas '{teks_kelas}' tidak ditemukan.")
        else:
            obj.kelas = None
        obj.penanggung_jawab = (row.get("penanggung_jawab") or "").strip()
        obj.no_hp = (row.get("no_hp") or "").strip()
        obj.is_active = ya_tidak(row.get("aktif"))
        password = (row.get("password") or "").strip()
        if baru or password:
            if self.dry_run:
                obj.set_unusable_password()  # hemat waktu saat pratinjau
            else:
                obj.set_password(password or obj.nomor_induk)
            obj.wajib_ganti_password = True
        return obj

    def snapshot(self, obj):
        data = super().snapshot(obj)
        if data:
            data.pop("password", None)
            data.pop("last_login", None)
        return data

    def ke_baris(self, o):
        return [o.username, "", o.nama, o.nomor_induk, o.role, o.kelas.kode if o.kelas_id else "", o.email,
                o.penanggung_jawab, o.no_hp, "ya" if o.is_active else "tidak"]

    def simpan(self, obj):
        obj.full_clean(exclude=["password"], validate_unique=True)
        obj.save()

    def hapus(self, obj):
        if self.user and obj.pk == self.user.pk:
            raise ValueError("Tidak bisa menghapus akunmu sendiri.")
        if obj.booking.exists() or obj.mengampu.exists() or obj.jadwal_tetap.exists():
            obj.is_active = False
            obj.save(update_fields=["is_active"])
            return "dinonaktifkan"
        return super().hapus(obj)


class PengampuCsv(FormatCsv):
    nama_file, judul, model = "pengampu.csv", "Pengampu", Pengampu
    kolom, kunci = ["username_dosen", "kode_mk", "kelas"], "username_dosen + kode_mk + kelas"
    contoh = "ayu.anggreni,PTI101,PTI-2026-A"
    catatan = "Satu MK di satu kelas boleh lebih dari satu dosen (tulis 2 baris). Hanya bisa tambah atau HAPUS."
    bisa_ubah = False

    def _bagian(self, row):
        uname, kode_mk, teks_kelas = wajib(row, "username_dosen"), wajib(row, "kode_mk"), wajib(row, "kelas")
        dosen = User.objects.filter(username__iexact=uname, role=Role.DOSEN).first()
        mk = MataKuliah.objects.filter(kode__iexact=kode_mk).first()
        kelas = cari_kelas(teks_kelas)
        if not dosen:
            raise ValueError(f"Dosen '{uname}' tidak ada.")
        if not mk:
            raise ValueError(f"Mata kuliah '{kode_mk}' tidak ada.")
        if not kelas:
            raise ValueError(f"Kelas '{teks_kelas}' tidak ada.")
        return dosen, mk, kelas

    def cari(self, row):
        dosen, mk, kelas = self._bagian(row)
        return Pengampu.objects.filter(dosen=dosen, mata_kuliah=mk, kelas=kelas).first()

    def isi(self, obj, row):
        if obj:
            return obj
        dosen, mk, kelas = self._bagian(row)
        return Pengampu(dosen=dosen, mata_kuliah=mk, kelas=kelas)

    def ke_baris(self, o):
        return [o.dosen.username, o.mata_kuliah.kode, o.kelas.kode]


class JadwalCsv(FormatCsv):
    """Jadwal kuliah tetap mingguan di semester aktif. Dibuat lewat BookingService supaya aturannya sama."""

    nama_file, judul, model = "jadwal.csv", "Jadwal Tetap", JadwalTetap
    kolom, kunci = ["kode_mk", "kelas", "hari", "sesi", "ruangan", "keterangan"], "ruangan + hari + jam (semester aktif)"
    contoh = "SIFS124307,SI-2025-IKI,Selasa,A-C,Lab Komputer SI,"
    catatan = ("Pertemuan dibuat tiap minggu dari hari ini sampai akhir semester aktif, tanggal libur dilewati. "
               "Sesi boleh kode (A-C) atau jam (07:30-10:20). Dosen diambil dari data pengampu. "
               "Hanya bisa tambah atau HAPUS (hapus = hapus permanen rangkaian).")
    bisa_ubah = False

    def _semester(self):
        s = Semester.aktif_sekarang()
        if not s:
            raise ValueError("Belum ada semester aktif.")
        return s

    def _bagian(self, row):
        hari = waktu.indeks_hari(wajib(row, "hari"))
        if hari is None:
            raise ValueError(f"Hari '{row.get('hari')}' tidak dikenal.")
        rentang = JamKuliah.rentang_sesi(wajib(row, "sesi"))
        if not rentang:
            raise ValueError(f"Sesi '{row.get('sesi')}' tidak dikenal.")
        nama_ruang = wajib(row, "ruangan")
        ruangan = Ruangan.objects.filter(nama__iexact=nama_ruang).first()
        if not ruangan:
            raise ValueError(f"Ruangan '{nama_ruang}' tidak ada.")
        return hari, rentang, ruangan

    def cari(self, row):
        hari, (mulai, selesai), ruangan = self._bagian(row)
        return JadwalTetap.objects.filter(
            semester=self._semester(), ruangan=ruangan, hari=hari, jam_mulai=mulai, jam_selesai=selesai,
            status__in=StatusBooking.menempati_slot()).first()

    def isi(self, obj, row):
        return obj or row  # dibuat di simpan()

    def simpan(self, row):
        from apps.booking.services import BookingError, BookingService, DetailBooking

        semester = self._semester()
        hari, (mulai, selesai), ruangan = self._bagian(row)
        kode_mk, teks_kelas = (row.get("kode_mk") or "").strip(), (row.get("kelas") or "").strip()
        mk = MataKuliah.objects.filter(kode__iexact=kode_mk).first() if kode_mk else None
        if kode_mk and not mk:
            raise ValueError(f"Mata kuliah '{kode_mk}' tidak ada.")
        kelas = cari_kelas(teks_kelas) if teks_kelas else None
        if teks_kelas and not kelas:
            raise ValueError(f"Kelas '{teks_kelas}' tidak ada.")
        keterangan = (row.get("keterangan") or "").strip()
        if not keterangan:
            if not mk:
                raise ValueError("Isi kode_mk atau keterangan.")
            keterangan = f"Kuliah {mk.nama}"
        mulai_dari = max(waktu.hari_ini(), semester.tanggal_mulai)
        while mulai_dari.weekday() != hari or waktu.sudah_lewat(mulai_dari, mulai):
            mulai_dari += timedelta(days=1)
        if mulai_dari > semester.tanggal_selesai:
            raise ValueError("Tidak ada pertemuan tersisa di semester aktif.")
        detail = DetailBooking(keperluan=keterangan, mata_kuliah=mk, kelas=kelas, sesi=row.get("sesi", "").strip(),
                               pemakai_tipe=PemakaiTipe.KELAS if kelas else PemakaiTipe.UMUM)
        try:
            jadwal, _ = BookingService().buat_jadwal_tetap(self.user, ruangan, mulai_dari, mulai, selesai, detail,
                                                           ikut_semester=True)
            return jadwal
        except BookingError as e:
            raise ValueError(e.pesan)

    def snapshot(self, obj):
        return None

    def queryset(self):
        s = Semester.aktif_sekarang()
        return JadwalTetap.objects.filter(semester=s, status__in=StatusBooking.menempati_slot()).select_related(
            "ruangan", "mata_kuliah", "kelas")

    def ke_baris(self, o):
        sesi = o.sesi or f"{o.jam_mulai:%H:%M}-{o.jam_selesai:%H:%M}"
        return [o.mata_kuliah.kode if o.mata_kuliah_id else "", o.kelas.kode if o.kelas_id else "",
                o.nama_hari, sesi, o.ruangan.nama, o.keperluan]

    def hapus(self, obj):
        from apps.booking.services import BookingService

        BookingService().hapus_jadwal_permanen(self.user, obj)
        return "dihapus"


# Urutan simpan penting: induk dulu, baru anak. Hapus dijalankan terbalik.
SEMUA_FORMAT = [FakultasCsv, JurusanCsv, ProdiCsv, KelasCsv, MataKuliahCsv, RuanganCsv, JamKuliahCsv,
                SemesterCsv, TanggalLiburCsv, UserCsv, PengampuCsv, JadwalCsv]
FORMAT_PER_FILE = {f.nama_file: f for f in SEMUA_FORMAT}


def pesan_error(e):
    if isinstance(e, ValidationError):
        if hasattr(e, "message_dict"):
            return "; ".join(f"{k}: {' '.join(v)}" if k != "__all__" else " ".join(v) for k, v in e.message_dict.items())
        return " ".join(e.messages)
    return str(e)


# Saran perbaikan untuk pesan error yang sering muncul. Dicocokkan dengan potongan teks pesan.
_SARAN = [
    ("Kelas '", "Buat kelasnya dulu di Data Master > Kelas, atau unggah kelas.csv bersamaan dengan file ini. "
                "Tulis kelas seperti SI-2025-IKI (prodi-angkatan-label)."),
    ("Prodi '", "Pastikan kode prodi sudah ada di Data Master > Prodi, atau unggah prodi.csv bersamaan."),
    ("Jurusan '", "Pastikan jurusan sudah ada, atau unggah jurusan.csv bersamaan."),
    ("Fakultas '", "Pastikan fakultas sudah ada, atau unggah fakultas.csv bersamaan."),
    ("Ruangan '", "Pastikan nama ruangan sama persis dengan Data Master > Ruangan, atau unggah ruangan.csv."),
    ("Mata kuliah '", "Pastikan kode mata kuliah sudah ada, atau unggah mata_kuliah.csv bersamaan."),
    ("Dosen '", "Pastikan username dosen sudah ada, atau unggah users.csv bersamaan."),
    ("Sesi '", "Isi sesi dengan kode jam kuliah, misalnya A-C (lihat Data Master > Jam Kuliah)."),
    ("wajib diisi", "Isi kolom tersebut. Unduh template di halaman ini untuk melihat contohnya."),
    ("harus angka", "Isi dengan angka saja, tanpa huruf atau spasi."),
    ("harus ya/tidak", "Isi dengan ya atau tidak (boleh juga dikosongkan = ya)."),
    ("Role '", "Pakai salah satu: ADMIN, DOSEN, KORTI, MAHASISWA, ORGANISASI."),
    ("sudah ada", "Data dengan isi yang sama sudah dipakai. Ganti nilainya, atau hapus baris ini kalau duplikat."),
    ("already exists", "Data dengan isi yang sama sudah dipakai. Ganti nilainya, atau hapus baris ini kalau duplikat."),
    ("tanggal", "Tulis tanggal dengan format TAHUN-BULAN-HARI, misalnya 2026-12-25."),
    ("Format jam", "Tulis jam seperti 07:30."),
    ("tidak ditemukan", "Periksa ejaannya, atau tambahkan datanya dulu di Data Master."),
    ("tidak ada", "Periksa ejaannya, atau tambahkan datanya dulu di Data Master."),
]


def saran_perbaikan(pesan):
    for potongan, saran in _SARAN:
        if potongan.lower() in pesan.lower():
            return saran
    return "Periksa isi baris ini dan bandingkan dengan template."
