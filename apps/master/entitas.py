"""
Pengaturan tiap tab Kelola Data Master.

Konsep OOP:
- Abstract class + Template Method: Entitas menyediakan alur daftar, cari, filter,
  form, hapus, dan aksi massal. Turunan hanya mengisi model, kolom, filter, dan
  aturan khususnya (misalnya user dengan riwayat dinonaktifkan, bukan dihapus).
- Polymorphism: view generik memanggil entitas.hapus(obj) / entitas.aksi_massal()
  tanpa tahu apakah itu Ruangan atau User.
"""
from abc import ABC
from dataclasses import dataclass
from typing import Callable

from django import forms
from django.db.models import Count, ProtectedError, Q

from apps.akademik.models import (Fakultas, JamKuliah, Jurusan, Kelas, MataKuliah, Pengampu, Prodi, Semester,
                                  TanggalLibur)
from apps.akun.models import Role, User
from apps.booking.forms import JamInput, TanggalInput
from apps.booking.models import Ruangan
from apps.core import waktu

from . import csv_formats as cf


@dataclass
class Filter:
    param: str
    label: str
    pilihan: Callable  # () -> list[(nilai, label)]
    lookup: str


@dataclass
class Kolom:
    label: str
    ambil: Callable
    kecil: bool = False  # disembunyikan di layar HP


def _pilihan(qs, label=str):
    return lambda: [(o.pk, label(o)) for o in qs()]


def _distinct(model, field_name):
    return lambda: [(v, v) for v in model.objects.values_list(field_name, flat=True).distinct().order_by(field_name) if v]


def _angkatan():
    return [(a, a) for a in Kelas.objects.values_list("angkatan", flat=True).distinct().order_by("-angkatan")]


class Entitas(ABC):
    slug = ""
    judul = ""
    model = None
    fields = []
    kolom = []
    cari = []
    filter = []
    widgets = {}
    format_csv = None
    urut = None
    keterangan = ""
    # Pilihan urutan di daftar: (kunci, label, [field order_by]). Kosong = memakai urutan bawaan saja.
    pilihan_urut = []

    # --- form ---------------------------------------------------------------
    def form_class(self, obj=None):
        return forms.modelform_factory(self.model, fields=self.fields, widgets=self.widgets)

    # --- daftar -------------------------------------------------------------
    def queryset(self):
        qs = self.model.objects.all()
        return qs.order_by(*self.urut) if self.urut else qs

    def saring(self, qs, params):
        q = (params.get("q") or "").strip()
        if q and self.cari:
            cond = Q()
            for f in self.cari:
                cond |= Q(**{f"{f}__icontains": q})
            qs = qs.filter(cond)
        for f in self.filter:
            nilai = params.get(f.param)
            if nilai not in (None, ""):
                qs = qs.filter(**{f.lookup: nilai})
        return qs

    def urutkan(self, qs, kunci):
        for k, _, fields in self.pilihan_urut:
            if k == kunci:
                return qs.order_by(*fields)
        return qs

    def filter_aktif(self, params):
        return [{"param": f.param, "label": f.label, "pilihan": f.pilihan(), "nilai": params.get(f.param, "")}
                for f in self.filter]

    # --- hapus & aksi massal ------------------------------------------------
    def hapus(self, obj):
        """Kembalikan teks hasil. Data yang masih dipakai tidak dihapus."""
        try:
            obj.delete()
            return "dihapus"
        except ProtectedError:
            raise ValueError(f"'{obj}' masih dipakai data lain, tidak bisa dihapus.")

    def aksi_massal(self):
        return [("hapus", "Hapus terpilih")]

    def jalankan_aksi(self, aksi, qs, data):
        if aksi != "hapus":
            raise ValueError("Aksi tidak dikenal.")
        hasil, gagal = {}, []
        for obj in qs:
            try:
                status = self.hapus(obj)
                hasil[status] = hasil.get(status, 0) + 1
            except ValueError as e:
                gagal.append(str(e))
        teks = ", ".join(f"{v} {k}" for k, v in hasil.items()) or "Tidak ada yang berubah"
        return teks, gagal


class FakultasEntitas(Entitas):
    slug, judul, model = "fakultas", "Fakultas", Fakultas
    fields = ["kode", "nama"]
    kolom = [Kolom("Kode", lambda o: o.kode), Kolom("Nama", lambda o: o.nama)]
    cari = ["kode", "nama"]
    format_csv = cf.FakultasCsv


class JurusanEntitas(Entitas):
    slug, judul, model = "jurusan", "Jurusan", Jurusan
    fields = ["nama", "fakultas"]
    kolom = [Kolom("Nama", lambda o: o.nama), Kolom("Fakultas", lambda o: o.fakultas.kode)]
    cari = ["nama"]
    filter = [Filter("fakultas", "Fakultas", _pilihan(lambda: Fakultas.objects.all(), lambda o: o.kode), "fakultas_id")]
    format_csv = cf.JurusanCsv

    def queryset(self):
        return super().queryset().select_related("fakultas")


class ProdiEntitas(Entitas):
    slug, judul, model = "prodi", "Prodi", Prodi
    pilihan_urut = [("kode", "Kode", ["kode"]), ("nama", "Nama", ["nama"]), ("jurusan", "Jurusan", ["jurusan__nama", "kode"])]
    fields = ["kode", "nama", "jurusan"]
    kolom = [Kolom("Kode", lambda o: o.kode), Kolom("Nama", lambda o: o.nama), Kolom("Jurusan", lambda o: o.jurusan.nama, True)]
    cari = ["kode", "nama"]
    filter = [Filter("jurusan", "Jurusan", _pilihan(lambda: Jurusan.objects.all()), "jurusan_id")]
    format_csv = cf.ProdiCsv

    def queryset(self):
        return super().queryset().select_related("jurusan")


class KelasEntitas(Entitas):
    slug, judul, model = "kelas", "Kelas", Kelas
    pilihan_urut = [("prodi", "Prodi", ["prodi__kode", "-angkatan", "label"]),
                    ("angkatan", "Angkatan terbaru", ["-angkatan", "prodi__kode", "label"]),
                    ("angkatan_lama", "Angkatan terlama", ["angkatan", "prodi__kode", "label"]),
                    ("anggota", "Anggota terbanyak", ["-jml_anggota", "kode"])]
    fields = ["prodi", "angkatan", "label"]
    kolom = [Kolom("Kelas", lambda o: o.nama_tampil), Kolom("Kode", lambda o: o.kode, True),
             Kolom("Angkatan", lambda o: o.angkatan), Kolom("Anggota", lambda o: o.jml_anggota)]
    cari = ["kode", "label", "prodi__nama"]
    filter = [
        Filter("jurusan", "Jurusan", _pilihan(lambda: Jurusan.objects.all()), "prodi__jurusan_id"),
        Filter("prodi", "Prodi", _pilihan(lambda: Prodi.objects.all(), lambda o: o.kode), "prodi_id"),
        Filter("angkatan", "Angkatan", _angkatan, "angkatan"),
    ]
    format_csv = cf.KelasCsv
    keterangan = "Nama tampil (misal 3 SI - IKI) dihitung otomatis: Agustus-Desember ganjil, Januari-Juli genap."

    def queryset(self):
        return super().queryset().select_related("prodi").annotate(jml_anggota=Count("anggota"))


class MataKuliahEntitas(Entitas):
    slug, judul, model = "mata-kuliah", "Mata Kuliah", MataKuliah
    pilihan_urut = [("kode", "Kode", ["kode"]), ("nama", "Nama", ["nama"]), ("sks", "SKS terbanyak", ["-sks", "kode"]),
                    ("prodi", "Prodi", ["prodi__kode", "kode"])]
    fields = ["kode", "nama", "sks", "prodi"]
    kolom = [Kolom("Kode", lambda o: o.kode), Kolom("Nama", lambda o: o.nama), Kolom("SKS", lambda o: o.sks, True),
             Kolom("Prodi", lambda o: o.prodi.kode if o.prodi_id else "-", True)]
    cari = ["kode", "nama"]
    filter = [
        Filter("jurusan", "Jurusan", _pilihan(lambda: Jurusan.objects.all()), "prodi__jurusan_id"),
        Filter("prodi", "Prodi", _pilihan(lambda: Prodi.objects.all(), lambda o: o.kode), "prodi_id"),
        Filter("sks", "SKS", lambda: [(i, i) for i in range(1, 7)], "sks"),
    ]
    format_csv = cf.MataKuliahCsv

    def queryset(self):
        return super().queryset().select_related("prodi")


class RuanganEntitas(Entitas):
    slug, judul, model = "ruangan", "Ruangan", Ruangan
    pilihan_urut = [("gedung", "Gedung", ["gedung", "nama"]), ("nama", "Nama", ["nama"]),
                    ("kapasitas", "Kapasitas terbesar", ["-kapasitas", "nama"]),
                    ("kapasitas_kecil", "Kapasitas terkecil", ["kapasitas", "nama"])]
    fields = ["nama", "gedung", "kapasitas", "fasilitas", "aktif"]
    kolom = [Kolom("Nama", lambda o: o.nama), Kolom("Gedung", lambda o: o.gedung),
             Kolom("Kapasitas", lambda o: o.kapasitas), Kolom("Fasilitas", lambda o: o.fasilitas or "-", True),
             Kolom("Status", lambda o: "Aktif" if o.aktif else "Nonaktif")]
    cari = ["nama", "gedung", "fasilitas"]
    filter = [
        Filter("gedung", "Gedung", _distinct(Ruangan, "gedung"), "gedung"),
        Filter("aktif", "Status", lambda: [("1", "Aktif"), ("0", "Nonaktif")], "aktif"),
    ]
    format_csv = cf.RuanganCsv
    urut = ["gedung", "nama"]

    def hapus(self, obj):
        return cf.RuanganCsv().hapus(obj)

    def aksi_massal(self):
        return super().aksi_massal() + [("aktifkan", "Aktifkan"), ("nonaktifkan", "Nonaktifkan")]

    def jalankan_aksi(self, aksi, qs, data):
        if aksi in ("aktifkan", "nonaktifkan"):
            n = qs.update(aktif=aksi == "aktifkan")
            return f"{n} ruangan di{aksi}", []
        return super().jalankan_aksi(aksi, qs, data)


class FormUser(forms.ModelForm):
    password_baru = forms.CharField(required=False, label="Password baru (opsional)",
                                    widget=forms.PasswordInput(render_value=False),
                                    help_text="Kosongkan = tidak diubah. Untuk akun baru, kosong = sama dengan nomor induk.")

    class Meta:
        model = User
        fields = ["username", "nama", "nomor_induk", "role", "kelas", "email", "penanggung_jawab", "no_hp", "is_active"]
        labels = {"is_active": "Akun aktif"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kelas"].queryset = Kelas.objects.select_related("prodi")
        self.fields["kelas"].label_from_instance = lambda k: f"{k.nama_tampil} ({k.kode})"

    def save(self, commit=True):
        user = super().save(commit=False)
        pw = self.cleaned_data.get("password_baru")
        if pw or not user.pk:
            user.set_password(pw or user.nomor_induk)
            user.wajib_ganti_password = True
        if commit:
            user.save()
        return user


class UserEntitas(Entitas):
    slug, judul, model = "users", "Users", User
    pilihan_urut = [("nama", "Nama A-Z", ["nama"]), ("username", "Username", ["username"]),
                    ("role", "Role", ["role", "nama"]), ("kelas", "Kelas", ["kelas__kode", "nama"]),
                    ("angkatan", "Angkatan terbaru", ["-kelas__angkatan", "kelas__kode", "nama"]),
                    ("baru", "Terakhir ditambah", ["-date_joined"])]
    kolom = [Kolom("Nama", lambda o: o.nama), Kolom("Username", lambda o: o.username, True),
             Kolom("Nomor induk", lambda o: o.nomor_induk, True), Kolom("Role", lambda o: o.get_role_display()),
             Kolom("Kelas", lambda o: o.kelas.nama_tampil if o.kelas_id else "-"),
             Kolom("Status", lambda o: "Aktif" if o.is_active else "Nonaktif")]
    cari = ["nama", "username", "nomor_induk", "email"]
    filter = [
        Filter("role", "Role", lambda: Role.choices, "role"),
        Filter("jurusan", "Jurusan", _pilihan(lambda: Jurusan.objects.all()), "kelas__prodi__jurusan_id"),
        Filter("prodi", "Prodi", _pilihan(lambda: Prodi.objects.all(), lambda o: o.kode), "kelas__prodi_id"),
        Filter("angkatan", "Angkatan", _angkatan, "kelas__angkatan"),
        Filter("kelas", "Kelas", _pilihan(lambda: Kelas.objects.select_related("prodi"), lambda o: o.kode), "kelas_id"),
        Filter("aktif", "Status", lambda: [("1", "Aktif"), ("0", "Nonaktif")], "is_active"),
    ]
    format_csv = cf.UserCsv
    urut = ["role", "nama"]

    def form_class(self, obj=None):
        return FormUser

    def queryset(self):
        return super().queryset().select_related("kelas__prodi")

    def hapus(self, obj):
        return cf.UserCsv().hapus(obj)

    def aksi_massal(self):
        return super().aksi_massal() + [
            ("aktifkan", "Aktifkan"), ("nonaktifkan", "Nonaktifkan"),
            ("pindah_kelas", "Pindah ke kelas..."), ("reset_password", "Reset password ke nomor induk"),
        ]

    def jalankan_aksi(self, aksi, qs, data):
        if aksi in ("aktifkan", "nonaktifkan"):
            n = qs.exclude(pk=data.get("_user_id")).update(is_active=aksi == "aktifkan")
            return f"{n} akun di{aksi}", []
        if aksi == "pindah_kelas":
            kelas = Kelas.objects.filter(pk=data.get("kelas_tujuan") or 0).first()
            if not kelas:
                raise ValueError("Pilih kelas tujuan.")
            n = qs.filter(role__in=[Role.MAHASISWA, Role.KORTI]).update(kelas=kelas)
            return f"{n} mahasiswa dipindah ke {kelas.nama_tampil}", []
        if aksi == "reset_password":
            n = 0
            for u in qs:
                u.set_password(u.nomor_induk)
                u.wajib_ganti_password = True
                u.save(update_fields=["password", "wajib_ganti_password"])
                n += 1
            return f"Password {n} akun direset ke nomor induk (wajib diganti saat login)", []
        return super().jalankan_aksi(aksi, qs, data)


class PengampuEntitas(Entitas):
    slug, judul, model = "pengampu", "Pengampu", Pengampu
    pilihan_urut = [("dosen", "Dosen", ["dosen__nama", "mata_kuliah__kode"]),
                    ("mk", "Mata kuliah", ["mata_kuliah__kode", "kelas__kode"]),
                    ("kelas", "Kelas", ["kelas__kode", "mata_kuliah__kode"])]
    fields = ["dosen", "mata_kuliah", "kelas"]
    kolom = [Kolom("Dosen", lambda o: o.dosen.nama), Kolom("Mata kuliah", lambda o: f"{o.mata_kuliah.kode} {o.mata_kuliah.nama}"),
             Kolom("Kelas", lambda o: o.kelas.nama_tampil)]
    cari = ["dosen__nama", "mata_kuliah__nama", "mata_kuliah__kode", "kelas__kode"]
    filter = [
        Filter("dosen", "Dosen", _pilihan(lambda: User.objects.filter(role=Role.DOSEN)), "dosen_id"),
        Filter("prodi", "Prodi", _pilihan(lambda: Prodi.objects.all(), lambda o: o.kode), "kelas__prodi_id"),
        Filter("angkatan", "Angkatan", _angkatan, "kelas__angkatan"),
        Filter("kelas", "Kelas", _pilihan(lambda: Kelas.objects.select_related("prodi"), lambda o: o.kode), "kelas_id"),
    ]
    format_csv = cf.PengampuCsv

    def queryset(self):
        return super().queryset().select_related("dosen", "mata_kuliah", "kelas__prodi")


class JamKuliahEntitas(Entitas):
    slug, judul, model = "jam-kuliah", "Jam Kuliah", JamKuliah
    fields = ["kode", "jam_mulai", "jam_selesai"]
    widgets = {"jam_mulai": JamInput(), "jam_selesai": JamInput()}
    kolom = [Kolom("Sesi", lambda o: o.kode), Kolom("Mulai", lambda o: f"{o.jam_mulai:%H.%M}"),
             Kolom("Selesai", lambda o: f"{o.jam_selesai:%H.%M}")]
    format_csv = cf.JamKuliahCsv


class SemesterEntitas(Entitas):
    slug, judul, model = "semester", "Semester", Semester
    pilihan_urut = [("baru", "Terbaru", ["-tanggal_mulai"]), ("lama", "Terlama", ["tanggal_mulai"])]
    fields = ["nama", "tanggal_mulai", "tanggal_selesai", "aktif"]
    widgets = {"tanggal_mulai": TanggalInput(), "tanggal_selesai": TanggalInput()}
    kolom = [Kolom("Nama", lambda o: o.nama), Kolom("Mulai", lambda o: f"{o.tanggal_mulai:%d-%m-%Y}"),
             Kolom("Selesai", lambda o: f"{o.tanggal_selesai:%d-%m-%Y}"), Kolom("Aktif", lambda o: "Ya" if o.aktif else "")]
    cari = ["nama"]
    format_csv = cf.SemesterCsv
    keterangan = "Hanya satu semester yang aktif. Jadwal tetap 'ikuti semester' memakai semester aktif."


class TanggalLiburEntitas(Entitas):
    slug, judul, model = "tanggal-libur", "Tanggal Libur", TanggalLibur
    pilihan_urut = [("lama", "Tanggal terlama", ["tanggal"]), ("baru", "Tanggal terbaru", ["-tanggal"])]
    fields = ["tanggal", "keterangan"]
    widgets = {"tanggal": TanggalInput()}
    kolom = [Kolom("Tanggal", lambda o: waktu.tanggal_panjang(o.tanggal)), Kolom("Keterangan", lambda o: o.keterangan)]
    cari = ["keterangan"]
    filter = [
        Filter("tahun", "Tahun", lambda: [(d.year, d.year) for d in TanggalLibur.objects.dates("tanggal", "year")], "tanggal__year"),
        Filter("bulan", "Bulan", lambda: [(i, waktu.NAMA_BULAN[i]) for i in range(1, 13)], "tanggal__month"),
    ]
    format_csv = cf.TanggalLiburCsv
    keterangan = "Menambah tanggal libur otomatis membatalkan pertemuan jadwal tetap pada tanggal itu."

    def saring(self, qs, params):
        qs = super().saring(qs, params)
        try:
            if params.get("dari"):
                qs = qs.filter(tanggal__gte=waktu.parse_tanggal(params["dari"]))
            if params.get("sampai"):
                qs = qs.filter(tanggal__lte=waktu.parse_tanggal(params["sampai"]))
        except ValueError:
            pass
        return qs


SEMUA_ENTITAS = [UserEntitas(), RuanganEntitas(), KelasEntitas(), MataKuliahEntitas(), PengampuEntitas(),
                 ProdiEntitas(), JurusanEntitas(), FakultasEntitas(), JamKuliahEntitas(), SemesterEntitas(),
                 TanggalLiburEntitas()]
ENTITAS = {e.slug: e for e in SEMUA_ENTITAS}
