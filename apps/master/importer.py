"""
Mesin impor/ekspor CSV. Semua file diproses dalam SATU transaksi:
kalau ada satu baris saja yang salah, tidak ada yang disimpan.
Mode pratinjau (dry_run) menjalankan semuanya lalu membatalkan transaksi,
sehingga admin bisa melihat hasilnya dulu sebelum benar-benar menyimpan.
"""
import csv
import io
import zipfile
from dataclasses import dataclass, field

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.akun.models import LogAktivitas

from .csv_formats import FORMAT_PER_FILE, SEMUA_FORMAT, pesan_error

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
class HasilImpor:
    file: list = field(default_factory=list)
    error: list = field(default_factory=list)
    disimpan: bool = False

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
            if nama in FORMAT_PER_FILE and info.file_size < 5 * 1024 * 1024:
                hasil[nama] = baca_teks(z.read(info))
    return hasil


class Importer:
    def __init__(self, user, dry_run=True):
        self.user = user
        self.dry_run = dry_run

    def jalankan(self, file_teks: dict):
        """file_teks = {'users.csv': '...isi...', ...}"""
        hasil = HasilImpor()
        dikenal = [f for f in SEMUA_FORMAT if f.nama_file in file_teks]
        if not dikenal:
            hasil.error.append("Tidak ada file yang dikenali. Nama file harus seperti users.csv, ruangan.csv, dst.")
            return hasil
        try:
            with transaction.atomic():
                antrean_hapus = []
                for kelas_format in dikenal:
                    fmt = kelas_format(dry_run=self.dry_run, user=self.user)
                    hf = HasilFile(fmt.nama_file, fmt.judul)
                    hasil.file.append(hf)
                    for no, row in enumerate(baca_csv(file_teks[fmt.nama_file]), start=2):
                        if not any(row.values()):
                            continue
                        self._proses_baris(fmt, hf, no, row, antrean_hapus, hasil)
                for fmt, hf, no, obj in reversed(antrean_hapus):
                    try:
                        with transaction.atomic():
                            status = fmt.hapus(obj)
                        setattr(hf, status, getattr(hf, status) + 1)
                    except (ProtectedError, IntegrityError):
                        hasil.error.append(f"{fmt.nama_file} baris {no}: data masih dipakai data lain, tidak bisa dihapus.")
                    except Exception as e:  # noqa: BLE001 - semua error dilaporkan per baris
                        hasil.error.append(f"{fmt.nama_file} baris {no}: {pesan_error(e)}")
                if hasil.error or self.dry_run:
                    raise _Batal()
                hasil.disimpan = True
        except _Batal:
            pass
        if hasil.disimpan:
            ringkas = ", ".join(f"{f.nama_file}+{f.ditambah}~{f.diubah}-{f.dihapus}" for f in hasil.file)
            LogAktivitas.catat(self.user, "impor_csv", ringkas)
        return hasil

    def _proses_baris(self, fmt, hf, no, row, antrean_hapus, hasil):
        aksi = (row.get("aksi") or "").strip().upper()
        try:
            obj = fmt.cari(row)
            if aksi == "HAPUS":
                if obj is None:
                    raise ValueError("Data yang mau dihapus tidak ditemukan.")
                antrean_hapus.append((fmt, hf, no, obj))
                return
            if aksi and aksi not in ("TAMBAH", "UBAH", "SIMPAN"):
                raise ValueError(f"Aksi '{aksi}' tidak dikenal. Kosongkan atau isi HAPUS.")
            if obj is not None and not fmt.bisa_ubah:
                hf.dilewati += 1
                return
            sebelum = fmt.snapshot(obj)
            baru = fmt.isi(obj, row)
            if obj is not None and fmt.snapshot(baru) == sebelum:
                hf.dilewati += 1
                return
            with transaction.atomic():
                fmt.simpan(baru)
            if obj is None:
                hf.ditambah += 1
            else:
                hf.diubah += 1
        except Exception as e:  # noqa: BLE001
            hasil.error.append(f"{fmt.nama_file} baris {no}: {pesan_error(e)}")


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
