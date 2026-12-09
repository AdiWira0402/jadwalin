"""Fungsi bantu tanggal dan jam dalam Bahasa Indonesia."""
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.utils import timezone

NAMA_HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
NAMA_BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
              "Agustus", "September", "Oktober", "November", "Desember"]


def hari_dari(tanggal):
    return NAMA_HARI[tanggal.weekday()]


def indeks_hari(nama):
    """'Jum'at' / 'jumat' / 'JUMAT' -> 4. Mengembalikan None kalau tidak dikenal."""
    bersih = (nama or "").strip().lower().replace("'", "")
    for i, h in enumerate(NAMA_HARI):
        if h.lower() == bersih:
            return i
    return None


def tanggal_panjang(tanggal):
    return f"{hari_dari(tanggal)}, {tanggal.day} {NAMA_BULAN[tanggal.month]} {tanggal.year}"


def parse_jam(teks):
    """'07:30' atau '07.30' -> time(7, 30)."""
    teks = (teks or "").strip().replace(".", ":")
    jam, menit = teks.split(":")[:2]
    return time(int(jam), int(menit))


def parse_tanggal(teks):
    """'2027-02-15' atau '15/02/2027' atau '15-02-2027' -> date."""
    teks = (teks or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(teks, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Format tanggal tidak dikenal: {teks!r}")


def sekarang():
    return timezone.localtime()


def hari_ini():
    return timezone.localdate()


def jam_buka():
    return parse_jam(settings.JAM_BUKA)


def jam_tutup():
    return parse_jam(settings.JAM_TUTUP)


def menit(t):
    return t.hour * 60 + t.minute


def durasi_jam(mulai, selesai):
    return (menit(selesai) - menit(mulai)) / 60


def senin_dari(tanggal):
    return tanggal - timedelta(days=tanggal.weekday())


def sudah_lewat(tanggal, jam):
    """True kalau tanggal+jam sudah lewat dibanding waktu sekarang (zona waktu lokal)."""
    now = sekarang()
    if tanggal != now.date():
        return tanggal < now.date()
    return jam <= now.time()


def awal_minggu_ini():
    return senin_dari(hari_ini())


def iso(d: date):
    return d.isoformat()
