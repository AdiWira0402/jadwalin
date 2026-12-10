"""
Komponen kalender (grid jam) yang dipakai Dashboard dan Jadwal Saya.

Konsep OOP:
- Abstract class + Template Method: GridKalender menyiapkan jam, ukuran, dan
  garis "sekarang". Turunannya hanya mengisi daftar kolom (method kolom()).
- Komposisi: halaman Dashboard dan Jadwal Saya sama-sama "punya" GridKalender.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import urlencode

from django.urls import reverse

from apps.akun.models import PemakaiTipe

from . import waktu

PX_PER_MENIT = 1.0


@dataclass
class Blok:
    top: float
    tinggi: float
    jenis: str  # tetap | insidental | menunggu | konsultasi | antre | selesai
    judul: str
    baris: list
    url: str
    kiri: float = 0
    lebar: float = 100


@dataclass
class Kolom:
    judul: str
    sub: str = ""
    blok: list = field(default_factory=list)
    url_klik: str = ""
    tanda: bool = False  # misalnya kolom hari ini


def jenis_blok(b):
    if b.selesai:
        return "selesai"
    if b.status == "ANTRE":
        return "antre"
    if b.status == "MENUNGGU":
        return "menunggu"
    return {"TETAP": "tetap", "KONSULTASI": "konsultasi"}.get(b.jenis, "insidental")


class GridKalender(ABC):
    JENIS_LEGENDA = [
        ("tetap", "Kuliah tetap"), ("insidental", "Booking insidental"), ("menunggu", "Menunggu persetujuan"),
        ("konsultasi", "Konsultasi"), ("antre", "Antre"), ("selesai", "Selesai"),
    ]

    def __init__(self):
        self.buka = waktu.jam_buka()
        self.tutup = waktu.jam_tutup()

    @abstractmethod
    def kolom(self):
        """Turunan wajib mengisi daftar Kolom."""

    def y(self, jam):
        return round((waktu.menit(jam) - waktu.menit(self.buka)) * PX_PER_MENIT, 1)

    def buat_blok(self, b, baris):
        top = max(self.y(b.jam_mulai), 0)
        bawah = min(self.y(b.jam_selesai), self.tinggi)
        # Baris yang isinya sudah ada di judul (misal nama MK) tidak diulang.
        baris = [x for x in baris if x and x.lower() not in b.keperluan.lower()]
        return Blok(top=top, tinggi=max(bawah - top, 18), jenis=jenis_blok(b),
                    judul=b.keperluan, baris=baris,
                    url=reverse("booking:detail", args=[b.pk]))

    @staticmethod
    def susun_berdampingan(blok):
        """Blok yang jamnya tumpang tindih ditampilkan berdampingan, bukan menumpuk."""
        blok.sort(key=lambda x: (x.top, -x.tinggi))
        grup, akhir = [], -1
        for bk in blok:
            if grup and bk.top >= akhir:
                GridKalender._bagi(grup)
                grup = []
            grup.append(bk)
            akhir = max(akhir, bk.top + bk.tinggi)
        if grup:
            GridKalender._bagi(grup)
        return blok

    @staticmethod
    def _bagi(grup):
        lajur = []
        for bk in grup:
            for i, akhir in enumerate(lajur):
                if bk.top >= akhir:
                    lajur[i] = bk.top + bk.tinggi
                    bk.lajur = i
                    break
            else:
                bk.lajur = len(lajur)
                lajur.append(bk.top + bk.tinggi)
        n = len(lajur)
        for bk in grup:
            bk.lebar = 100 / n
            bk.kiri = bk.lajur * bk.lebar

    @property
    def tinggi(self):
        return round((waktu.menit(self.tutup) - waktu.menit(self.buka)) * PX_PER_MENIT)

    def jam_label(self):
        hasil = []
        jam = self.buka.hour + (1 if self.buka.minute else 0)
        while jam * 60 <= waktu.menit(self.tutup):
            hasil.append({"label": f"{jam:02d}.00", "top": round((jam * 60 - waktu.menit(self.buka)) * PX_PER_MENIT)})
            jam += 1
        return hasil

    def garis_sekarang(self, tampil):
        now = waktu.sekarang()
        if not tampil or not (self.buka <= now.time() <= self.tutup):
            return None
        return self.y(now.time())

    def konteks(self):
        kolom = self.kolom()
        return {
            "kolom": kolom, "jam": self.jam_label(), "tinggi": self.tinggi,
            "px_per_menit": PX_PER_MENIT, "jam_buka": self.buka.strftime("%H:%M"),
            "garis_now": self.garis_sekarang(any(k.tanda for k in kolom)),
            "legenda": self.JENIS_LEGENDA,
        }


class GridRuangan(GridKalender):
    """Dashboard: satu kolom per ruangan, untuk satu tanggal."""

    def __init__(self, tanggal, ruangan, booking, bisa_booking):
        super().__init__()
        self.tanggal, self.ruangan, self.booking, self.bisa_booking = tanggal, ruangan, booking, bisa_booking

    def kolom(self):
        per_ruang = {}
        for b in self.booking:
            per_ruang.setdefault(b.resource_id, []).append(b)
        hari_ini = self.tanggal == waktu.hari_ini()
        hasil = []
        for r in self.ruangan:
            blok = [self.buat_blok(b, [f"{b.jam_mulai:%H.%M}-{b.jam_selesai:%H.%M}",
                                       b.mata_kuliah.nama if b.mata_kuliah_id else "",
                                       b.pemakai_tampil if b.pemakai_tipe else b.user.nama])
                    for b in per_ruang.get(r.pk, [])]
            url = ""
            if self.bisa_booking and self.tanggal >= waktu.hari_ini():
                url = reverse("booking:baru") + "?" + urlencode({"ruangan": r.pk, "tanggal": self.tanggal.isoformat()})
            hasil.append(Kolom(judul=r.nama, sub=f"{r.gedung} · {r.kapasitas} org",
                               blok=self.susun_berdampingan(blok), url_klik=url, tanda=hari_ini))
        return hasil


class GridMingguan(GridKalender):
    """Jadwal Saya: satu kolom per hari (Senin-Minggu)."""

    def __init__(self, senin, booking, user):
        super().__init__()
        self.senin, self.booking, self.user = senin, booking, user

    def baris_blok(self, b):
        ruang = b.resource.nama
        mk = b.mata_kuliah.nama if b.mata_kuliah_id else ""
        jam = f"{b.jam_mulai:%H.%M}-{b.jam_selesai:%H.%M}"
        if self.user.role == "DOSEN" and b.pemakai_tipe == PemakaiTipe.KELAS:
            return [jam, mk, b.pemakai_tampil, ruang]
        return [jam, mk, ruang]

    def kolom(self):
        hasil = []
        for i in range(7):
            tgl = self.senin + timedelta(days=i)
            blok = [self.buat_blok(b, self.baris_blok(b)) for b in self.booking if b.tanggal == tgl]
            hasil.append(Kolom(judul=waktu.NAMA_HARI[i], sub=f"{tgl.day} {waktu.NAMA_BULAN[tgl.month][:3]}",
                               blok=self.susun_berdampingan(blok), tanda=tgl == waktu.hari_ini()))
        return hasil


PILIHAN_URUT = [("jam", "Jam"), ("ruangan", "Ruangan"), ("gedung", "Gedung"), ("jenis", "Jenis"),
                ("status", "Status"), ("pemakai", "Dipakai oleh")]


def urutkan_detail(booking, urut):
    """Urutkan daftar booking untuk tabel detail di bawah kalender."""
    for b in booking:
        b.jenis_blok = jenis_blok(b)
    kunci = {
        "jam": lambda b: (b.tanggal, b.jam_mulai, b.resource.nama),
        "ruangan": lambda b: (b.resource.nama, b.tanggal, b.jam_mulai),
        "gedung": lambda b: (getattr(getattr(b.resource, "ruangan", None), "gedung", ""), b.resource.nama, b.jam_mulai),
        "jenis": lambda b: (b.jenis, b.tanggal, b.jam_mulai),
        "status": lambda b: (b.status, b.tanggal, b.jam_mulai),
        "pemakai": lambda b: (b.pemakai_tampil, b.tanggal, b.jam_mulai),
    }.get(urut)
    if kunci is None:
        urut, kunci = "jam", lambda b: (b.tanggal, b.jam_mulai, b.resource.nama)
    return sorted(booking, key=kunci), urut
