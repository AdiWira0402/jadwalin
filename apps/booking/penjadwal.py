"""
Mesin penjadwal: mencari waktu + ruangan yang benar-benar kosong untuk SEMUA pihak.

Yang dicek untuk setiap calon waktu:
- dosen   : booking miliknya, slot konsultasinya, dan jadwal kuliah yang ia ampu
- kelas   : jadwal tetap kelas, booking atas nama kelas, kuliah gabungan,
            dan booking pribadi mahasiswa di kelas itu (misalnya konsultasi)
- ruangan : kosong di jam itu (memakai BookingService.ruang_kosong)
- kalender: tanggal libur, hari/tanggal yang dilarang, jam paling awal/akhir

Bagian ini SENGAJA ditulis sebagai kode biasa, bukan diserahkan ke AI:
hasilnya pasti benar, bisa dites otomatis, dan bisa dijelaskan baris per baris.
AI hanya menerjemahkan kalimat user menjadi objek Batasan, lalu menjelaskan hasilnya.
"""
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from django.db.models import Q

from apps.akademik.models import JamKuliah, TanggalLibur
from apps.akun.models import PemakaiTipe, User
from apps.core import waktu

from .models import Booking, StatusBooking
from .services import BookingService


@dataclass
class Batasan:
    """Semua syarat pencarian. Diisi dari hasil terjemahan AI atau dari form."""

    tanggal_dari: object
    tanggal_sampai: object
    durasi_menit: int = 100
    jam_paling_awal: time = None
    jam_paling_akhir: time = None
    hari_dilarang: set = field(default_factory=set)       # 0 = Senin ... 6 = Minggu
    tanggal_dilarang: set = field(default_factory=set)
    gedung: str = ""
    kapasitas_min: int = 0
    mingguan: bool = False          # True = harus kosong setiap minggu sampai tanggal_akhir_mingguan
    tanggal_akhir_mingguan: object = None
    abaikan_booking: set = field(default_factory=set)     # pertemuan yang sedang dipindah
    hindari: list = field(default_factory=list)           # [(tanggal, mulai, selesai)] misalnya waktu lama
    jumlah_pilihan: int = 5

    def __post_init__(self):
        self.jam_paling_awal = self.jam_paling_awal or waktu.jam_buka()
        self.jam_paling_akhir = self.jam_paling_akhir or waktu.jam_tutup()


@dataclass
class Kandidat:
    tanggal: object
    mulai: time
    selesai: time
    ruangan: object
    kapasitas_cukup: bool
    jumlah_peserta: int
    jumlah_minggu: int = 1

    def ke_dict(self):
        return {
            "tanggal": self.tanggal.isoformat(), "hari": waktu.hari_dari(self.tanggal),
            "jam_mulai": f"{self.mulai:%H:%M}", "jam_selesai": f"{self.selesai:%H:%M}",
            "ruangan": self.ruangan.nama, "ruangan_id": self.ruangan.pk, "gedung": self.ruangan.gedung,
            "kapasitas_ruangan": self.ruangan.kapasitas, "jumlah_peserta": self.jumlah_peserta,
            "peringatan": None if self.kapasitas_cukup else
            f"Kapasitas {self.ruangan.nama} ({self.ruangan.kapasitas}) kurang dari peserta ({self.jumlah_peserta}).",
            "jumlah_minggu": self.jumlah_minggu,
        }


def _tambah_menit(t, menit):
    return (datetime.combine(datetime.today(), t) + timedelta(minutes=menit)).time()


class MesinPenjadwal:
    def __init__(self, dosen=(), kelas=(), mata_kuliah=None):
        self.dosen = list(dosen)
        self.kelas = list(kelas)
        self.mata_kuliah = mata_kuliah
        self.layanan = BookingService()
        self.jumlah_peserta = User.objects.filter(kelas__in=self.kelas).count() if self.kelas else 0

    # ------------------------------------------------------------------
    # Siapa sibuk kapan
    # ------------------------------------------------------------------
    def _filter_sibuk(self):
        q = Q(pk__in=[])
        if self.dosen:
            q |= Q(user__in=self.dosen) | Q(resource__slotkonsultasi__dosen__in=self.dosen)
            for mk_id, kode in User.objects.filter(pk__in=[d.pk for d in self.dosen]).values_list(
                    "mengampu__mata_kuliah_id", "mengampu__kelas__kode"):
                if mk_id:
                    q |= Q(mata_kuliah_id=mk_id, pemakai=kode)
        if self.kelas:
            kode = [k.kode for k in self.kelas]
            q |= (Q(pemakai_tipe=PemakaiTipe.KELAS, pemakai__in=kode) | Q(kelas_tambahan__in=self.kelas)
                  | Q(jadwal_tetap__kelas__in=self.kelas) | Q(user__kelas__in=self.kelas))
        return q

    def sibuk(self, tanggal_dari, tanggal_sampai, abaikan=()):
        """{tanggal: [(mulai, selesai, keterangan), ...]} untuk semua peserta."""
        qs = (Booking.objects.filter(tanggal__range=(tanggal_dari, tanggal_sampai),
                                     status__in=StatusBooking.menempati_slot())
              .filter(self._filter_sibuk()).exclude(pk__in=list(abaikan)).distinct()
              .select_related("resource"))
        hasil = {}
        for b in qs:
            hasil.setdefault(b.tanggal, []).append((b.jam_mulai, b.jam_selesai, f"{b.keperluan} ({b.resource.nama})"))
        return hasil

    def bentrok_peserta(self, tanggal, mulai, selesai, abaikan=()):
        """Daftar keterangan jadwal peserta yang bertabrakan (kosong = aman)."""
        return [ket for m, s, ket in self.sibuk(tanggal, tanggal, abaikan).get(tanggal, [])
                if m < selesai and s > mulai]

    # ------------------------------------------------------------------
    # Calon jam dan tanggal
    # ------------------------------------------------------------------
    @staticmethod
    def jam_calon(batasan):
        """Jam mulai sesuai awal sesi kuliah (A, B, C, ...). Kalau belum ada data sesi, tiap 30 menit."""
        awal = sorted(set(JamKuliah.objects.values_list("jam_mulai", flat=True)))
        if not awal:
            t, awal = batasan.jam_paling_awal, []
            while t < batasan.jam_paling_akhir:
                awal.append(t)
                t = _tambah_menit(t, 30)
        hasil = []
        for m in awal:
            s = _tambah_menit(m, batasan.durasi_menit)
            if m >= batasan.jam_paling_awal and s <= batasan.jam_paling_akhir and s > m:
                hasil.append((m, s))
        return hasil

    @staticmethod
    def tanggal_calon(batasan):
        libur = set(TanggalLibur.objects.filter(tanggal__range=(batasan.tanggal_dari, batasan.tanggal_sampai))
                    .values_list("tanggal", flat=True))
        t = max(batasan.tanggal_dari, waktu.hari_ini())
        while t <= batasan.tanggal_sampai:
            if t not in libur and t.weekday() not in batasan.hari_dilarang and t not in batasan.tanggal_dilarang:
                yield t
            t += timedelta(days=1)

    def _minggu_berikutnya(self, tanggal, batasan):
        """Tanggal pada hari yang sama tiap minggu sampai akhir (libur dilewati)."""
        akhir = batasan.tanggal_akhir_mingguan or tanggal
        return BookingService.tanggal_berulang(tanggal, sampai=akhir)

    # ------------------------------------------------------------------
    # Pencarian utama
    # ------------------------------------------------------------------
    def cari(self, batasan):
        akhir = batasan.tanggal_sampai
        if batasan.mingguan and batasan.tanggal_akhir_mingguan:
            akhir = max(akhir, batasan.tanggal_akhir_mingguan)
        sibuk = self.sibuk(batasan.tanggal_dari, akhir, batasan.abaikan_booking)
        for t, m, s in batasan.hindari:
            sibuk.setdefault(t, []).append((m, s, "waktu lama"))
        kapasitas_perlu = max(batasan.kapasitas_min or 0, self.jumlah_peserta)
        hasil, per_hari = [], {}
        for tgl in self.tanggal_calon(batasan):
            for mulai, selesai in self.jam_calon(batasan):
                if waktu.sudah_lewat(tgl, mulai) or per_hari.get(tgl, 0) >= 2:
                    continue
                daftar_tgl = self._minggu_berikutnya(tgl, batasan) if batasan.mingguan else [tgl]
                if not daftar_tgl or any(self._tabrakan(sibuk.get(t, []), mulai, selesai) for t in daftar_tgl):
                    continue
                ruang = self._pilih_ruangan(daftar_tgl, mulai, selesai, kapasitas_perlu, batasan)
                if ruang is None:
                    continue
                hasil.append(Kandidat(tgl, mulai, selesai, ruang, ruang.kapasitas >= kapasitas_perlu,
                                      kapasitas_perlu, len(daftar_tgl)))
                per_hari[tgl] = per_hari.get(tgl, 0) + 1   # maksimal 2 pilihan per hari supaya bervariasi
                if len(hasil) >= batasan.jumlah_pilihan:
                    return hasil
        return hasil

    @staticmethod
    def _tabrakan(daftar, mulai, selesai):
        return any(m < selesai and s > mulai for m, s, _ in daftar)

    def _pilih_ruangan(self, daftar_tgl, mulai, selesai, kapasitas_perlu, batasan):
        """Ruangan terkecil yang muat. Kalau tidak ada yang muat, yang terbesar (dengan peringatan)."""
        kosong = None
        for t in daftar_tgl:
            ids = set(self.layanan.ruang_kosong(t, mulai, selesai, 0, batasan.gedung).values_list("pk", flat=True))
            kosong = ids if kosong is None else kosong & ids
            if not kosong:
                return None
        from .models import Ruangan

        ruang = list(Ruangan.objects.filter(pk__in=kosong).order_by("kapasitas", "gedung", "nama"))
        muat = [r for r in ruang if r.kapasitas >= kapasitas_perlu]
        return muat[0] if muat else (ruang[-1] if ruang else None)

    # ------------------------------------------------------------------
    # Penyusun slot konsultasi
    # ------------------------------------------------------------------
    def susun_slot(self, batasan, durasi_slot, maks_menit_per_hari=120, jumlah_maks=20):
        """Potong waktu kosong dosen (dan kelas, kalau MK diisi) menjadi slot berurutan."""
        sibuk = self.sibuk(batasan.tanggal_dari, batasan.tanggal_sampai)
        hasil = []
        for tgl in self.tanggal_calon(batasan):
            dipakai, t = 0, batasan.jam_paling_awal
            while dipakai + durasi_slot <= maks_menit_per_hari and len(hasil) < jumlah_maks:
                s = _tambah_menit(t, durasi_slot)
                if s <= t or s > batasan.jam_paling_akhir:
                    break
                if not waktu.sudah_lewat(tgl, t) and not self._tabrakan(sibuk.get(tgl, []), t, s):
                    hasil.append((tgl, t, s))   # slot kosong: ambil, lanjut tepat setelahnya
                    dipakai += durasi_slot
                    t = s
                else:
                    t = _tambah_menit(t, 10)    # bentrok: geser 10 menit lalu coba lagi
            if len(hasil) >= jumlah_maks:
                break
        return hasil

