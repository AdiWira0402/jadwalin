"""Daftar menu aplikasi. Setiap role memilih menu miliknya sendiri lewat User.daftar_menu()."""
from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class ItemMenu:
    kode: str
    label: str
    url_name: str
    ikon: str  # nama ikon di static/img/ikon.svg


class Menu(Enum):
    DASHBOARD = ItemMenu("dashboard", "Dashboard", "core:beranda", "grid")
    ASISTEN = ItemMenu("asisten", "Asisten AI", "asisten:chat", "ai")
    CARI = ItemMenu("cari", "Cari Ruang", "booking:cari", "search")
    BOOKING = ItemMenu("booking", "Booking", "booking:baru", "plus")
    JADWAL_SAYA = ItemMenu("jadwal_saya", "Jadwal Saya", "akun:jadwal_saya", "calendar")
    KONSULTASI = ItemMenu("konsultasi", "Konsultasi", "booking:konsultasi", "chat")
    KELOLA_SLOT = ItemMenu("kelola_slot", "Slot Konsultasi", "booking:slot_saya", "chat")
    JADWAL_TETAP = ItemMenu("jadwal_tetap", "Jadwal Tetap", "booking:jadwal_tetap", "repeat")
    MASTER = ItemMenu("master", "Data Master", "master:index", "database")
    RIWAYAT = ItemMenu("riwayat", "Riwayat", "booking:riwayat", "clock")
    PROFIL = ItemMenu("profil", "Profil", "akun:profil", "user")

    @property
    def item(self):
        return self.value
