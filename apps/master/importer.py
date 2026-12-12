"""
Mesin impor/ekspor CSV.

- Semua file diproses dalam SATU transaksi dan selalu dalam urutan yang aman
  (fakultas -> prodi -> kelas -> users -> mata kuliah -> jadwal), apa pun urutan unggahnya.
- Jenis file ditebak dari NAMA file atau dari JUDUL KOLOM-nya, jadi nama file bebas.
- Mode pratinjau (dry_run) menjalankan semuanya lalu membatalkan transaksi.
- Mode biasa: kalau ada satu baris saja yang salah, tidak ada yang disimpan.
  Mode sebagian (sebagian=True): baris yang valid tetap disimpan, baris yang salah dilaporkan
  lengkap dengan saran perbaikan dan bisa diunduh sebagai baris_gagal.csv.
- Setiap impor yang tersimpan dicatat di RiwayatImpor sehingga bisa dibatalkan.
"""
import csv
import io
import zipfile
from dataclasses import dataclass, field

from django.apps import apps as django_apps
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.akun.models import LogAktivitas

from .csv_formats import FORMAT_PER_FILE, SEMUA_FORMAT, pesan_error, saran_perbaikan

BAHAYA_EXCEL = ("=", "+", "-", "@", "\t", "\r")


@dataclass
class HasilFile:
    nama_file: str
    judul: str
    ditambah: int = 0
    diubah: int = 0
    dihapus: int = 0
    dinonaktifkan: int = 0
    dilewati: int = 0


@dataclass
class BarisGagal:
    nama_file: str
    baris: int
    data: dict
    pesan: str
    saran: str


@dataclass
class HasilImpor:
    file: list = field(default_factory=list)
    error: list = field(default_factory=list)      # teks error siap tampil (sudah termasuk saran)
    gagal: list = field(default_factory=list)      # BarisGagal, untuk baris_gagal.csv
    catatan: list = field(default_factory=list)    # info, misalnya "data.csv dikenali sebagai users.csv"
    disimpan: bool = False
    riwayat_id: int = None

    @property
    def jumlah_valid(self):
        return sum(f.ditambah + f.diubah + f.dihapus + f.dinonaktifkan for f in self.file)

    @property
    def total_perubahan(self):
        return sum(f.ditambah + f.diubah + f.dihapus + f.dinonaktifkan for f in self.file)


class _Batal(Exception):
    """Dipakai untuk membatalkan transaksi (pratinjau atau ada error)."""


def baca_teks(data: bytes):
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("File tidak bisa dibaca sebagai teks.")


def bersihkan_sel(nilai):
    nilai = (nilai or "").strip()
    if len(nilai) > 1 and nilai[0] == "'" and nilai[1] in BAHAYA_EXCEL:
        return nilai[1:]
    return nilai


def baca_csv(teks):
    """Pemisah boleh koma atau titik koma (Excel versi Indonesia memakai titik koma)."""
    baris_pertama = teks.splitlines()[0] if teks else ""
    pemisah = ";" if baris_pertama.count(";") > baris_pertama.count(",") else ","
    reader = csv.DictReader(io.StringIO(teks), delimiter=pemisah)
    if not reader.fieldnames:
        return []
    reader.fieldnames = [(h or "").strip().lower().replace(" ", "_") for h in reader.fieldnames]
    return [{k: bersihkan_sel(v) for k, v in row.items() if k} for row in reader]


def file_dari_zip(data: bytes):
    hasil = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            nama = info.filename.rsplit("/", 1)[-1].lower()
            if nama.endswith((".csv", ".txt")) and info.file_size < 5 * 1024 * 1024 and not nama.startswith("."):
                hasil[nama] = baca_teks(z.read(info))
    return hasil


def file_dari_excel(data: bytes, nama="data"):
    """Setiap sheet Excel diperlakukan sebagai satu file CSV (jenisnya ditebak dari judul kolom)."""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    hasil = {}
    for ws in wb.worksheets:
        buf = io.StringIO()
        w = csv.writer(buf)
        for row in ws.iter_rows(values_only=True):
            if any(v not in (None, "") for v in row):
                w.writerow(["" if v is None else str(v) for v in row])
        if buf.getvalue().strip():
            hasil[f"{nama} - {ws.title}.csv"] = buf.getvalue()
    return hasil


# Nama lain yang sering dipakai orang untuk file tertentu.
_SINONIM = {"users.csv": ("user", "pengguna", "akun", "mahasiswa", "dosen"),
            "mata_kuliah.csv": ("matkul", "mata kuliah", "mk"),
            "jadwal.csv": ("jadwal",), "ruangan.csv": ("ruang",), "pengampu.csv": ("pengampu",),
            "jam_kuliah.csv": ("jam",), "tanggal_libur.csv": ("libur",)}


def kenali_format(nama, teks):
    """Tebak jenis data. Urutan: nama persis -> judul kolom -> potongan nama file."""
    nama = (nama or "").lower().rsplit("/", 1)[-1]
    if nama in FORMAT_PER_FILE:
        return FORMAT_PER_FILE[nama]
    baris = teks.splitlines()[0] if teks else ""
    pemisah = ";" if baris.count(";") > baris.count(",") else ","
    judul = {h.strip().lower().replace(" ", "_") for h in next(csv.reader([baris], delimiter=pemisah), [])}
    terbaik, skor_terbaik = None, 0
    for f in SEMUA_FORMAT:
        dikenal = set(f.kolom) | set(f.alias_kolom)
        cocok = len(judul & dikenal)
        # cocok banyak = bagus; kolom yang tidak dikenal = minus kecil; format pendek menang kalau seri
        skor = cocok * 10 - len(judul - dikenal - {"aksi"}) - len(f.kolom) * 0.1
        if cocok >= 2 and skor > skor_terbaik:
            terbaik, skor_terbaik = f, skor
    if terbaik:
        return terbaik
    dasar = nama.rsplit(".", 1)[0]
    for f in SEMUA_FORMAT:
        kata = (f.nama_file[:-4].replace("_", " "),) + _SINONIM.get(f.nama_file, ())
        if any(k in dasar.replace("_", " ") for k in kata):
            return f
    return None


def susun_file(file_teks: dict):
    """{nama bebas: isi} -> ({format: [isi, ...]}, catatan, error)."""
    per_format, catatan, error = {}, [], []
    for nama, teks in file_teks.items():
        f = kenali_format(nama, teks)
        if f is None:
            error.append(f"{nama}: jenis data tidak dikenali. Saran: samakan judul kolom (baris pertama) dengan "
                         f"template, misalnya users.csv berjudul username,nama,nomor_induk,role,kelas.")
            continue
        if nama.lower() != f.nama_file:
            catatan.append(f"{nama} dibaca sebagai {f.judul} ({f.nama_file}).")
        per_format.setdefault(f, []).append(teks)
    return per_format, catatan, error


def _simpan_nilai(obj):
    """Nilai kolom sebuah objek (untuk dikembalikan saat impor dibatalkan)."""
    data = {}
    for f in obj._meta.concrete_fields:
        if not f.primary_key:
            data[f.attname] = f.value_from_object(obj)
    import json
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


class Importer:
    def __init__(self, user, dry_run=True, sebagian=False):
        self.user = user
        self.dry_run = dry_run
        self.sebagian = sebagian
        self._perubahan = []

    def jalankan(self, file_teks: dict):
        """file_teks = {'nama file (bebas)': '...isi CSV...', ...}"""
        hasil = HasilImpor()
        per_format, hasil.catatan, hasil.error = susun_file(file_teks)
        if not per_format:
            if not hasil.error:
                hasil.error.append("Tidak ada file yang dikenali.")
            return hasil
        try:
            with transaction.atomic():
                antrean_hapus = []
                for kelas_format in [f for f in SEMUA_FORMAT if f in per_format]:   # urutan aman
                    fmt = kelas_format(dry_run=self.dry_run, user=self.user)
                    hf = HasilFile(fmt.nama_file, fmt.judul)
                    hasil.file.append(hf)
                    for teks in per_format[kelas_format]:
                        for no, row in enumerate(baca_csv(teks), start=2):
                            if not any(row.values()):
                                continue
                            self._proses_baris(fmt, hf, no, row, antrean_hapus, hasil)
                for fmt, hf, no, obj, row in reversed(antrean_hapus):
                    try:
                        sebelum = _simpan_nilai(obj)
                        pk = obj.pk     # Django mengosongkan obj.pk setelah delete(), jadi simpan dulu
                        with transaction.atomic():
                            status = fmt.hapus(obj)
                        setattr(hf, status, getattr(hf, status) + 1)
                        obj.pk = pk
                        self._catat(obj, "ubah" if status == "dinonaktifkan" else "hapus", sebelum)
                    except (ProtectedError, IntegrityError):
                        self._gagal(hasil, fmt, no, row, "Data masih dipakai data lain, tidak bisa dihapus.")
                    except Exception as e:  # noqa: BLE001 - semua error dilaporkan per baris
                        self._gagal(hasil, fmt, no, row, pesan_error(e))
                if self.dry_run or (hasil.error and not self.sebagian) or hasil.jumlah_valid == 0:
                    raise _Batal()
                hasil.disimpan = True
                ringkas = ", ".join(f"{f.nama_file}+{f.ditambah}~{f.diubah}-{f.dihapus}" for f in hasil.file)
                from .models import RiwayatImpor
                hasil.riwayat_id = RiwayatImpor.objects.create(
                    user=self.user, ringkasan=ringkas[:300], perubahan=self._perubahan).pk
        except _Batal:
            pass
        if hasil.disimpan:
            LogAktivitas.catat(self.user, "impor_csv", ringkas)
        return hasil

    def _catat(self, obj, aksi, sebelum=None):
        if not self.dry_run and hasattr(obj, "_meta"):
            self._perubahan.append({"m": obj._meta.label, "pk": obj.pk if isinstance(obj.pk, int) else str(obj.pk),
                                    "a": aksi, "sebelum": sebelum})

    def _gagal(self, hasil, fmt, no, row, pesan):
        saran = saran_perbaikan(pesan)
        hasil.gagal.append(BarisGagal(fmt.nama_file, no, row, pesan, saran))
        hasil.error.append(f"{fmt.nama_file} baris {no}: {pesan} Saran: {saran}")

    def _proses_baris(self, fmt, hf, no, row, antrean_hapus, hasil):
        aksi = (row.get("aksi") or "").strip().upper()
        try:
            obj = fmt.cari(row)
            if aksi == "HAPUS":
                if obj is None:
                    raise ValueError("Data yang mau dihapus tidak ditemukan.")
                antrean_hapus.append((fmt, hf, no, obj, row))
                return
            if aksi and aksi not in ("TAMBAH", "UBAH", "SIMPAN"):
                raise ValueError(f"Aksi '{aksi}' tidak dikenal. Kosongkan atau isi HAPUS.")
            if obj is not None and not fmt.bisa_ubah:
                hf.dilewati += 1
                return
            sebelum = fmt.snapshot(obj)
            nilai_lama = _simpan_nilai(obj) if obj is not None else None
            baru = fmt.isi(obj, row)
            if obj is not None and fmt.snapshot(baru) == sebelum:
                hf.dilewati += 1
                return
            with transaction.atomic():
                tersimpan = fmt.simpan(baru)
            if tersimpan is not None:      # format jadwal membuat objeknya sendiri di simpan()
                baru = tersimpan
            if obj is None:
                hf.ditambah += 1
                self._catat(baru, "tambah")
            else:
                hf.diubah += 1
                self._catat(baru, "ubah", nilai_lama)
        except Exception as e:  # noqa: BLE001
            self._gagal(hasil, fmt, no, row, pesan_error(e))


def batalkan_impor(riwayat, user):
    """Kembalikan data seperti sebelum impor. Data baru dihapus (atau dinonaktifkan kalau sudah dipakai),
    data yang diubah dikembalikan ke nilai lama. Data yang dihapus oleh impor tidak bisa dikembalikan."""
    if riwayat.dibatalkan_pada:
        raise ValueError("Impor ini sudah pernah dibatalkan.")
    pesan = []
    with transaction.atomic():
        for p in reversed(riwayat.perubahan):
            if p["a"] == "hapus" or p.get("pk") in (None, "None"):
                continue    # data yang sudah dihapus tidak bisa dikembalikan (dilaporkan di bawah)
            model = django_apps.get_model(p["m"])
            obj = model.objects.filter(pk=p["pk"]).first()
            if obj is None:
                continue
            if p["a"] == "tambah":
                try:
                    with transaction.atomic():
                        obj.delete()
                except (ProtectedError, IntegrityError):
                    if hasattr(obj, "is_active"):
                        obj.is_active = False
                        obj.save(update_fields=["is_active"])
                        pesan.append(f"{obj} sudah dipakai, jadi dinonaktifkan.")
                    else:
                        pesan.append(f"{obj} sudah dipakai data lain, tidak bisa dihapus.")
            elif p["a"] == "ubah" and p.get("sebelum"):
                for f in model._meta.concrete_fields:
                    if f.attname in p["sebelum"] and not f.primary_key:
                        setattr(obj, f.attname, f.to_python(p["sebelum"][f.attname]))
                obj.save()
        riwayat.dibatalkan_pada = timezone.now()
        riwayat.save(update_fields=["dibatalkan_pada"])
    if any(p["a"] == "hapus" for p in riwayat.perubahan):
        pesan.append("Data yang dihapus oleh impor itu tidak bisa dikembalikan.")
    LogAktivitas.catat(user, "batal_impor", riwayat.ringkasan[:200])
    return pesan


def baris_gagal_csv(gagal):
    """Baris yang gagal + kolom alasan & saran, supaya bisa diperbaiki di Excel lalu diunggah lagi."""
    buf = io.StringIO()
    w = csv.writer(buf)
    kolom = []
    for g in gagal:
        for k in g["data"]:
            if k not in kolom:
                kolom.append(k)
    w.writerow(["file", "baris"] + kolom + ["alasan", "saran"])
    for g in gagal:
        w.writerow([g["nama_file"], g["baris"]] + [aman_excel(g["data"].get(k, "")) for k in kolom]
                   + [g["pesan"], g["saran"]])
    return "\ufeff" + buf.getvalue()


def template_csv(fmt):
    """File contoh: judul kolom + beberapa baris contoh."""
    baris = [",".join(fmt.kolom + ["aksi"])]
    for contoh in [fmt.contoh] + list(fmt.contoh_lain):
        if contoh:
            baris.append(contoh)
    return "\ufeff" + "\n".join(baris) + "\n"


def aman_excel(nilai):
    """Cegah CSV injection: sel yang diawali = + - @ diberi tanda kutip satu di depan."""
    teks = "" if nilai is None else str(nilai)
    if teks and teks[0] in BAHAYA_EXCEL and not teks.lstrip("-").replace(".", "").isdigit():
        return "'" + teks
    return teks


def ekspor_csv(kelas_format, user=None):
    fmt = kelas_format(user=user)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(fmt.kolom + ["aksi"])
    for obj in fmt.queryset().iterator():
        w.writerow([aman_excel(v) for v in fmt.ke_baris(obj)] + [""])
    return "﻿" + buf.getvalue()  # BOM supaya Excel membaca UTF-8


def ekspor_zip(user=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in SEMUA_FORMAT:
            z.writestr(f.nama_file, ekspor_csv(f, user))
    return buf.getvalue()
