"""
Konteks ringkas per user, ditempel di instruksi sistem AI.

Tujuannya: AI langsung "tahu" data yang paling sering ditanyakan tanpa harus
memanggil alat dulu. Setiap panggilan alat = satu kali bolak-balik ke server AI
(lebih lambat, dan seluruh percakapan dikirim ulang = token lebih banyak).

Datanya diambil dengan query yang memakai index database (B-tree), jadi tidak
pernah membaca seluruh tabel. Formatnya satu baris per data, tanpa JSON,
supaya hemat token. Contoh baris jadwal:

    Sen 14/12 07:30-09:10 Algoritma | 1 PTI - A | Lab RPL | id=57 jt=e224…

id = id pertemuan (Booking), jt = id jadwal tetap (rangkaian mingguannya).
"""
from datetime import timedelta

from django.db.models import Count

from apps.akademik.models import Kelas, TanggalLibur
from apps.akun.models import Role
from apps.booking.models import Ruangan
from apps.booking.services import BookingService
from apps.core import waktu

HARI_LIBUR = 30       # libur 30 hari ke depan
MAKS_JADWAL = 40      # batas baris supaya instruksi tidak membengkak
MAKS_RUANGAN = 40

SINGKAT = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]


def _baris_jadwal(b):
    nama = b.mata_kuliah.nama if b.mata_kuliah_id else b.keperluan
    bagian = [f"{SINGKAT[b.tanggal.weekday()]} {b.tanggal:%d/%m} {b.jam_mulai:%H:%M}-{b.jam_selesai:%H:%M} {nama}",
              b.pemakai_tampil or "-", b.resource.nama, f"id={b.pk}"]
    if b.jadwal_tetap_id:
        bagian[-1] += f" jt={b.jadwal_tetap_id}"
    if b.status != "AKTIF":
        bagian.append(b.status_tampil)
    return " | ".join(bagian)


def _jadwal(user, hari):
    # Sampai hari Minggu pekan depan, supaya pertanyaan "minggu ini" dan "minggu depan" langsung terjawab.
    sampai = hari + timedelta(days=(6 - hari.weekday()) + 7)
    qs = BookingService.jadwal_rentang(user, hari, sampai)
    baris = [_baris_jadwal(b) for b in qs[:MAKS_JADWAL]]
    judul = f"Jadwal {user.nama} {hari:%d/%m}-{sampai:%d/%m}"
    return [f"{judul}:"] + (baris or ["(kosong)"])


def _mengampu(user):
    data = (user.mengampu.select_related("mata_kuliah", "kelas")
            .annotate(mhs=Count("kelas__anggota")).order_by("mata_kuliah__nama", "kelas__kode"))
    baris = [f"{p.mata_kuliah.nama} (mk={p.mata_kuliah_id}, {p.mata_kuliah.sks} sks) | {p.kelas.nama_tampil} "
             f"(kelas={p.kelas.kode}, {p.mhs} mhs)" for p in data]
    return ["Mata kuliah yang diampu:"] + (baris or ["(belum ada)"])


def _kelas_saya(user):
    k = Kelas.objects.annotate(mhs=Count("anggota")).get(pk=user.kelas_id)
    return [f"Kelas user: {k.nama_tampil} (kelas={k.kode}, {k.mhs} mhs)"]


def _libur(hari):
    qs = TanggalLibur.objects.filter(tanggal__range=(hari, hari + timedelta(days=HARI_LIBUR)))
    isi = "; ".join(f"{t.tanggal:%d/%m} {t.keterangan}" for t in qs) or "tidak ada"
    return [f"Libur {HARI_LIBUR} hari ke depan: {isi}"]


def _ruangan():
    qs = Ruangan.objects.filter(aktif=True).order_by("gedung", "nama")
    jumlah = qs.count()
    isi = ", ".join(f"{r.nama}[{r.pk}] {r.kapasitas}" for r in qs[:MAKS_RUANGAN])
    lebih = f" (+{jumlah - MAKS_RUANGAN} lagi, pakai daftar_ruangan)" if jumlah > MAKS_RUANGAN else ""
    return [f"Ruangan aktif (nama[id] kapasitas): {isi}{lebih}"]


def ringkas(user):
    """Teks konteks untuk user ini. Dibangun ulang setiap pesan, jadi selalu data terbaru."""
    hari = waktu.hari_ini()
    bagian = []
    if user.role == Role.DOSEN:
        bagian += _mengampu(user)
    if user.kelas_id:
        bagian += _kelas_saya(user)
    if user.role != Role.ADMIN:      # admin tidak punya jadwal pribadi; ia bertanya tentang orang/ruangan lain
        bagian += _jadwal(user, hari)
    bagian += _libur(hari)
    if user.boleh_booking_ruangan():   # hanya yang bisa memesan ruangan yang perlu daftar ruangan
        bagian += _ruangan()
    return "\n".join(bagian)
