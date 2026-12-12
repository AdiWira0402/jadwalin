"""
"Alat" yang boleh dipakai AI. AI tidak pernah menyentuh database langsung:
ia hanya bisa memanggil alat di file ini, dan setiap alat memanggil kode yang
sama dengan tombol di aplikasi (BookingService, MesinPenjadwal, Importer).

Konsep OOP:
- Abstract class : Alat menentukan bentuk semua alat (nama, deskripsi, parameter).
- Inheritance    : AlatBaca (hanya membaca) dan AlatUbah (mengubah data) turunan Alat.
- Polymorphism   : setiap alat meng-override boleh(), jalankan() / siapkan() / eksekusi().
                   AsistenService cukup memanggil alat.jalankan(...) tanpa tahu jenisnya.
- Hak akses      : boleh(user) memakai method role yang sudah ada (boleh_booking_ruangan,
                   adalah_admin, ...), jadi AI tidak bisa melebihi hak user-nya.
"""
import re
from abc import ABC, abstractmethod
from datetime import timedelta

from django.db.models import Count, Q
from django.urls import reverse

from apps.akademik.models import Kelas, MataKuliah, Semester, TanggalLibur
from apps.akun.models import PemakaiTipe, Role, User
from apps.booking.models import Booking, JadwalTetap, Ruangan, SlotKonsultasi, StatusBooking
from apps.booking.penjadwal import Batasan, MesinPenjadwal
from apps.booking.services import BookingError, BookingService, DetailBooking
from apps.core import waktu
from apps.master.csv_formats import FORMAT_PER_FILE, SEMUA_FORMAT
from apps.master.importer import Importer

layanan = BookingService()


# ----------------------------------------------------------------------
# Fungsi bantu membaca argumen dari AI (semua dicek ulang, AI bisa salah)
# ----------------------------------------------------------------------
def _tgl(arg, kunci, default=None):
    nilai = arg.get(kunci)
    if not nilai:
        if default is None:
            raise ValueError(f"Parameter '{kunci}' wajib diisi (format YYYY-MM-DD).")
        return default
    return waktu.parse_tanggal(str(nilai))


def _jam(arg, kunci, default=None):
    nilai = arg.get(kunci)
    if not nilai:
        if default is None:
            raise ValueError(f"Parameter '{kunci}' wajib diisi (format HH:MM).")
        return default
    return waktu.parse_jam(str(nilai))


def _ruangan(arg, kunci="ruangan"):
    nilai = str(arg.get(kunci) or arg.get("ruangan_id") or "").strip()
    r = Ruangan.objects.filter(pk=int(nilai)).first() if nilai.isdigit() else None
    r = r or Ruangan.objects.filter(nama__iexact=nilai).first()
    if r is None:
        raise ValueError(f"Ruangan '{nilai}' tidak ditemukan. Pakai alat daftar_ruangan.")
    return r


def _kelas_list(daftar):
    hasil = []
    for teks in daftar or []:
        teks = str(teks).strip()
        k = Kelas.objects.filter(kode__iexact=teks).first()
        if k is None:
            k = next((x for x in Kelas.objects.select_related("prodi") if x.nama_tampil.lower() == teks.lower()), None)
        if k is None:
            raise ValueError(f"Kelas '{teks}' tidak ditemukan. Pakai alat daftar_kelas.")
        hasil.append(k)
    return hasil


def _mk(arg):
    teks = str(arg.get("kode_mk") or "").strip()
    if not teks:
        return None
    mk = MataKuliah.objects.filter(Q(kode__iexact=teks) | Q(nama__iexact=teks)).first()
    if mk is None:
        raise ValueError(f"Mata kuliah '{teks}' tidak ditemukan.")
    return mk


def _hari(daftar):
    hasil = set()
    for h in daftar or []:
        i = waktu.indeks_hari(str(h))
        if i is None:
            raise ValueError(f"Nama hari '{h}' tidak dikenal.")
        hasil.add(i)
    return hasil


def _pertemuan(ids):
    hasil = list(Booking.objects.filter(pk__in=[int(i) for i in ids or []])
                 .select_related("resource", "mata_kuliah", "jadwal_tetap__kelas"))
    if len(hasil) != len(set(ids or [])):
        raise ValueError("Ada id pertemuan yang tidak ditemukan. Ambil id dari alat jadwal_saya.")
    return hasil


def _ringkas_booking(b, user=None):
    data = {
        "id": b.pk, "tanggal": b.tanggal.isoformat(), "hari": b.hari,
        "jam": f"{b.jam_mulai:%H:%M}-{b.jam_selesai:%H:%M}", "ruangan": b.resource.nama,
        "keperluan": b.keperluan, "mata_kuliah": b.mata_kuliah.nama if b.mata_kuliah_id else None,
        "dipakai_oleh": b.pemakai_tampil, "jenis": b.get_jenis_display(), "status": b.status_tampil,
        "jadwal_tetap_id": str(b.jadwal_tetap_id) if b.jadwal_tetap_id else None,
    }
    if user is not None:
        data["bisa_dipindah_atau_dibatalkan"] = b.bisa_dibatalkan and (
            layanan.boleh_pindahkan(user, b) or user.boleh_membatalkan(b))
    return data


def _peserta(user, kelas, mk, pertemuan=()):
    """Tentukan dosen dan kelas yang jadwalnya harus kosong."""
    kelas = list(kelas)
    for b in pertemuan:
        kelas += [k for k in layanan.kelas_booking(b) if k not in kelas]
        mk = mk or b.mata_kuliah
    if not kelas and user.kelas_id and user.role == Role.KORTI:
        kelas = [user.kelas]
    dosen = [user] if user.role == Role.DOSEN else []
    if mk and kelas:
        dosen += [d for d in User.objects.filter(mengampu__mata_kuliah=mk, mengampu__kelas__in=kelas).distinct()
                  if d not in dosen]
    return dosen, kelas, mk


def _rentang(arg, default_hari=6, maks_hari=31):
    dari = _tgl(arg, "tanggal_dari", waktu.hari_ini())
    sampai = _tgl(arg, "tanggal_sampai", dari + timedelta(days=default_hari))
    if sampai < dari:
        raise ValueError("tanggal_sampai tidak boleh sebelum tanggal_dari.")
    return dari, min(sampai, dari + timedelta(days=maks_hari))


def _dosen_booking(b):
    """Nama dosen pengampu sebuah pertemuan kuliah (MK + kelas), untuk menjawab "siapa yang mengajar"."""
    if not b.mata_kuliah_id:
        return []
    kelas = layanan.kelas_booking(b)
    if not kelas:
        return []
    return list(User.objects.filter(mengampu__mata_kuliah_id=b.mata_kuliah_id, mengampu__kelas__in=kelas)
                .distinct().values_list("nama", flat=True))


def _ringkas_publik(b):
    """Jadwal yang boleh dilihat semua user: kapan, di mana, apa, kelas, dosen, dan siapa yang memesan."""
    data = _ringkas_booking(b)
    data.pop("jadwal_tetap_id", None)
    data["dosen"] = _dosen_booking(b)
    data["dipesan_oleh"] = b.user.nama if b.user_id else None
    return data


def _orang(teks, role=None):
    """Cari satu user dari username / nomor induk / potongan nama. Error kalau tidak ada atau ambigu."""
    teks = str(teks or "").strip()
    if not teks:
        raise ValueError("Sebutkan nama orangnya.")
    qs = User.objects.filter(is_active=True)
    if role:
        qs = qs.filter(role=role)
    pas = qs.filter(Q(username__iexact=teks) | Q(nomor_induk__iexact=teks)).first()
    if pas:
        return pas
    calon = qs
    for kata in teks.split():
        calon = calon.filter(nama__icontains=kata)
    calon = list(calon[:6])
    if not calon:   # nama panggilan yang menyambung dua kata, mis. "Trian" = "Tri Anindia"
        rapat = re.sub(r"[^a-z]", "", teks.lower())
        calon = [u for u in qs.only("nama", "username") if rapat and rapat in re.sub(r"[^a-z]", "", u.nama.lower())][:6]
    if len(calon) == 1:
        return calon[0]
    if not calon:
        raise ValueError(f"Tidak ada {'dosen' if role == Role.DOSEN else 'user'} bernama '{teks}'. Pakai alat cari_orang.")
    raise ValueError("Ada beberapa yang cocok, tanyakan ke user yang mana: " + "; ".join(u.nama for u in calon))


def _akhir_semester(dari):
    s = Semester.aktif_sekarang()
    return s.tanggal_selesai if s and s.tanggal_selesai >= dari else dari + timedelta(weeks=15)


# ----------------------------------------------------------------------
# Kelas dasar
# ----------------------------------------------------------------------
class Alat(ABC):
    nama = ""
    deskripsi = ""
    parameter = {"type": "object", "properties": {}}
    mengubah_data = False

    def boleh(self, user):
        return True

    def skema(self):
        return {"type": "function", "function": {
            "name": self.nama, "description": self.deskripsi, "parameters": self.parameter}}


class AlatBaca(Alat):
    @abstractmethod
    def jalankan(self, user, arg):
        """Kembalikan data (dict/list) untuk dibaca AI."""


class AlatUbah(Alat):
    """Alat yang mengubah data. Tidak langsung jalan: siapkan() membuat rencana,
    eksekusi() baru dipanggil setelah user menekan Setujui (atau mode Langsung)."""

    mengubah_data = True

    @abstractmethod
    def siapkan(self, user, arg):
        """Cek argumen, kembalikan dict: judul, rincian (list baris), data (JSON), peringatan."""

    @abstractmethod
    def eksekusi(self, user, data):
        """Jalankan rencana. Kembalikan (pesan hasil, tautan atau "")."""


# ----------------------------------------------------------------------
# Alat baca (semua role)
# ----------------------------------------------------------------------
class JadwalSaya(AlatBaca):
    nama = "jadwal_saya"
    deskripsi = ("Jadwal milik user (kuliah, booking, konsultasi) di rentang tanggal. "
                 "Untuk dosen termasuk kuliah yang ia ampu, untuk mahasiswa termasuk jadwal kelasnya.")
    parameter = {"type": "object", "properties": {
        "tanggal_dari": {"type": "string", "description": "YYYY-MM-DD, default hari ini"},
        "tanggal_sampai": {"type": "string", "description": "YYYY-MM-DD, maksimal 31 hari dari tanggal_dari"},
    }}

    def jalankan(self, user, arg):
        dari = _tgl(arg, "tanggal_dari", waktu.hari_ini())
        sampai = min(_tgl(arg, "tanggal_sampai", dari + timedelta(days=6)), dari + timedelta(days=31))
        qs = layanan.jadwal_rentang(user, dari, sampai)[:80]
        return {"dari": dari.isoformat(), "sampai": sampai.isoformat(),
                "jadwal": [_ringkas_booking(b, user) for b in qs]}


class HariLibur(AlatBaca):
    nama = "hari_libur"
    deskripsi = "Daftar tanggal libur di kalender kampus pada rentang tanggal."
    parameter = {"type": "object", "properties": {
        "tanggal_dari": {"type": "string"}, "tanggal_sampai": {"type": "string"}}}

    def jalankan(self, user, arg):
        dari = _tgl(arg, "tanggal_dari", waktu.hari_ini())
        sampai = _tgl(arg, "tanggal_sampai", dari + timedelta(days=90))
        return [{"tanggal": t.tanggal.isoformat(), "hari": waktu.hari_dari(t.tanggal), "keterangan": t.keterangan}
                for t in TanggalLibur.objects.filter(tanggal__range=(dari, sampai))]


class DaftarRuangan(AlatBaca):
    nama = "daftar_ruangan"
    deskripsi = "Daftar ruangan aktif beserta gedung, kapasitas, dan fasilitas."
    parameter = {"type": "object", "properties": {"gedung": {"type": "string"}}}

    def jalankan(self, user, arg):
        qs = Ruangan.objects.filter(aktif=True)
        if arg.get("gedung"):
            qs = qs.filter(gedung__iexact=arg["gedung"])
        return [{"id": r.pk, "nama": r.nama, "gedung": r.gedung, "kapasitas": r.kapasitas,
                 "fasilitas": r.fasilitas} for r in qs]


class JadwalRuangan(AlatBaca):
    nama = "jadwal_ruangan"
    deskripsi = ("Semua pemakaian satu ruangan (kuliah, booking, acara) beserta kelas, dosen, dan pemesannya, "
                 "untuk satu tanggal atau rentang sampai 14 hari. Data publik, boleh untuk semua user.")
    parameter = {"type": "object", "properties": {
        "ruangan": {"type": "string", "description": "nama ruangan"},
        "tanggal_dari": {"type": "string", "description": "YYYY-MM-DD, default hari ini"},
        "tanggal_sampai": {"type": "string", "description": "YYYY-MM-DD, default sama dengan tanggal_dari"}},
        "required": ["ruangan"]}

    def jalankan(self, user, arg):
        r = _ruangan(arg)
        if arg.get("tanggal") and not arg.get("tanggal_dari"):
            arg = {**arg, "tanggal_dari": arg["tanggal"]}
        dari, sampai = _rentang(arg, default_hari=0, maks_hari=14)
        qs = (Booking.objects.filter(resource=r, tanggal__range=(dari, sampai),
                                     status__in=StatusBooking.menempati_slot() + [StatusBooking.ANTRE])
              .select_related("resource", "user", "mata_kuliah", "jadwal_tetap__kelas")
              .order_by("tanggal", "jam_mulai"))[:80]
        return {"ruangan": r.nama, "gedung": r.gedung, "kapasitas": r.kapasitas,
                "dari": dari.isoformat(), "sampai": sampai.isoformat(),
                "terisi": [_ringkas_publik(b) for b in qs] or "kosong sepanjang rentang ini"}


class WaktuKosongRuangan(AlatBaca):
    nama = "waktu_kosong_ruangan"
    deskripsi = ("Kapan sebuah ruangan kosong: daftar celah waktu kosong (jam operasional, libur dilewati) "
                 "di rentang tanggal, minimal durasi_menit. Pakai untuk 'Lab X kosong kapan saja minggu ini?'.")
    parameter = {"type": "object", "properties": {
        "ruangan": {"type": "string"}, "tanggal_dari": {"type": "string"}, "tanggal_sampai": {"type": "string"},
        "durasi_menit": {"type": "integer", "description": "default 50 (1 sesi)"}},
        "required": ["ruangan"]}

    def jalankan(self, user, arg):
        r = _ruangan(arg)
        dari, sampai = _rentang(arg, default_hari=6, maks_hari=14)
        hasil = layanan.waktu_kosong_ruangan(Ruangan.objects.filter(pk=r.pk), dari, sampai,
                                             int(arg.get("durasi_menit") or 50), batas=60)
        return {"ruangan": r.nama, "kosong": [
            {"tanggal": h["tanggal"].isoformat(), "hari": waktu.hari_dari(h["tanggal"]),
             "jam": f"{h['mulai']:%H:%M}-{h['selesai']:%H:%M}", "lama": h["durasi"]} for h in hasil]
            or "tidak ada waktu kosong"}


class RuangKosong(AlatBaca):
    nama = "ruang_kosong"
    deskripsi = "Ruangan yang kosong pada tanggal dan jam tertentu (tanpa mengecek jadwal dosen/kelas)."
    parameter = {"type": "object", "properties": {
        "tanggal": {"type": "string"}, "jam_mulai": {"type": "string"}, "jam_selesai": {"type": "string"},
        "kapasitas_min": {"type": "integer"}, "gedung": {"type": "string"}},
        "required": ["tanggal", "jam_mulai", "jam_selesai"]}

    def jalankan(self, user, arg):
        qs = layanan.ruang_kosong(_tgl(arg, "tanggal"), _jam(arg, "jam_mulai"), _jam(arg, "jam_selesai"),
                                  int(arg.get("kapasitas_min") or 0), arg.get("gedung") or "")
        return [{"id": r.pk, "nama": r.nama, "gedung": r.gedung, "kapasitas": r.kapasitas} for r in qs[:30]]


class DaftarKelas(AlatBaca):
    nama = "daftar_kelas"
    deskripsi = ("Kelas yang relevan untuk user. Dosen: kelas + mata kuliah yang diampu. "
                 "Mahasiswa/korti: kelasnya sendiri. Isi kata_kunci (mis. 'SI', 'IKI', '2025') untuk mencari kelas mana pun.")
    parameter = {"type": "object", "properties": {"kata_kunci": {"type": "string"}}}

    def jalankan(self, user, arg):
        if user.role == Role.DOSEN and not arg.get("kata_kunci"):
            return [{"kode_mk": p.mata_kuliah.kode, "mata_kuliah": p.mata_kuliah.nama, "sks": p.mata_kuliah.sks,
                     "kelas": p.kelas.kode, "nama_kelas": p.kelas.nama_tampil,
                     "jumlah_mahasiswa": p.kelas.anggota.count()}
                    for p in user.mengampu.select_related("mata_kuliah", "kelas__prodi")]
        if user.kelas_id and not arg.get("kata_kunci"):
            k = user.kelas
            return [{"kelas": k.kode, "nama_kelas": k.nama_tampil, "jumlah_mahasiswa": k.anggota.count()}]
        if user.adalah_admin() or arg.get("kata_kunci"):   # daftar kelas itu data publik
            kunci = (arg.get("kata_kunci") or "").lower()
            qs = Kelas.objects.select_related("prodi").annotate(jml=Count("anggota"))
            return [{"kelas": k.kode, "nama_kelas": k.nama_tampil, "jumlah_mahasiswa": k.jml}
                    for k in qs if kunci in k.kode.lower() or kunci in k.nama_tampil.lower()][:40]
        return []


class CariOrang(AlatBaca):
    nama = "cari_orang"
    deskripsi = ("Cari dosen, mahasiswa, atau organisasi berdasarkan nama/username. Semua user mendapat nama, role, "
                 "kelas, dan mata kuliah yang diampu dosen. Data pribadi (NIM/NIP, email, no HP, status akun) "
                 "hanya muncul untuk admin.")
    parameter = {"type": "object", "properties": {
        "kata_kunci": {"type": "string", "description": "potongan nama, username, atau nomor induk"},
        "role": {"type": "string", "description": "opsional: DOSEN, MAHASISWA, KORTI, ORGANISASI, ADMIN"},
        "kelas": {"type": "string", "description": "opsional: kode kelas, untuk daftar anggota kelas"}}}

    def jalankan(self, user, arg):
        qs = User.objects.filter(is_active=True).select_related("kelas__prodi").order_by("nama")
        kunci = str(arg.get("kata_kunci") or "").strip()
        for kata in kunci.split():
            qs = qs.filter(Q(nama__icontains=kata) | Q(username__iexact=kata) | Q(nomor_induk__iexact=kata))
        if arg.get("role"):
            qs = qs.filter(role=str(arg["role"]).upper())
        if arg.get("kelas"):
            qs = qs.filter(kelas__in=_kelas_list([arg["kelas"]]))
        if not (kunci or arg.get("role") or arg.get("kelas")):
            raise ValueError("Isi kata_kunci, role, atau kelas.")
        daftar = list(qs[:30])
        if not daftar and kunci:   # nama panggilan, mis. "Trian" = "Tri Anindia"
            rapat = re.sub(r"[^a-z]", "", kunci.lower())
            daftar = [u for u in User.objects.filter(is_active=True).select_related("kelas__prodi")
                      if rapat in re.sub(r"[^a-z]", "", u.nama.lower())][:30]
        admin = user.adalah_admin()
        hasil = []
        for u in daftar:
            d = {"nama": u.nama, "role": u.nama_role, "kelas": u.kelas.nama_tampil if u.kelas_id else None}
            if u.role == Role.DOSEN:
                d["username"] = u.username
                d["mengampu"] = [f"{p.mata_kuliah.nama} - {p.kelas.nama_tampil}"
                                 for p in u.mengampu.select_related("mata_kuliah", "kelas__prodi")]
            if admin:
                d.update(username=u.username, nomor_induk=u.nomor_induk, email=u.email, no_hp=u.no_hp,
                         penanggung_jawab=u.penanggung_jawab)
            hasil.append(d)
        return hasil or "tidak ada yang cocok"


class JadwalDosen(AlatBaca):
    nama = "jadwal_dosen"
    deskripsi = ("Jadwal dosen MANA PUN (kuliah yang diampu, booking, konsultasi) di rentang tanggal, lengkap "
                 "dengan ruangan dan kelas. Data publik. Pakai untuk 'Pak X ngajar di mana hari ini?', "
                 "'kapan Bu Y kosong?'. Untuk jadwal user sendiri pakai jadwal_saya.")
    parameter = {"type": "object", "properties": {
        "dosen": {"type": "string", "description": "nama atau username dosen"},
        "tanggal_dari": {"type": "string"}, "tanggal_sampai": {"type": "string", "description": "maks 31 hari"}},
        "required": ["dosen"]}

    def jalankan(self, user, arg):
        d = _orang(arg.get("dosen"), Role.DOSEN)
        dari, sampai = _rentang(arg)
        qs = (layanan.jadwal_rentang(d, dari, sampai)
              .select_related("resource", "user", "mata_kuliah", "jadwal_tetap__kelas"))[:80]
        return {"dosen": d.nama, "dari": dari.isoformat(), "sampai": sampai.isoformat(),
                "jadwal": [_ringkas_publik(b) for b in qs] or "tidak ada jadwal (kosong)"}


class JadwalKelas(AlatBaca):
    nama = "jadwal_kelas"
    deskripsi = ("Jadwal kelas MANA PUN (kuliah tetap, kuliah pengganti, kuliah gabungan) di rentang tanggal, "
                 "lengkap dengan dosen dan ruangan. Data publik.")
    parameter = {"type": "object", "properties": {
        "kelas": {"type": "string", "description": "kode kelas, mis. SI-2025-IKI, atau nama seperti '3 SI - IKI'"},
        "tanggal_dari": {"type": "string"}, "tanggal_sampai": {"type": "string", "description": "maks 31 hari"}},
        "required": ["kelas"]}

    def jalankan(self, user, arg):
        k = _kelas_list([arg.get("kelas")])[0]
        dari, sampai = _rentang(arg)
        qs = (Booking.objects.filter(tanggal__range=(dari, sampai))
              .filter(Q(pemakai_tipe=PemakaiTipe.KELAS, pemakai=k.kode) | Q(kelas_tambahan=k))
              .exclude(status__in=[StatusBooking.DIBATALKAN, StatusBooking.DITOLAK]).distinct()
              .select_related("resource", "user", "mata_kuliah", "jadwal_tetap__kelas")
              .order_by("tanggal", "jam_mulai"))[:80]
        return {"kelas": k.nama_tampil, "kode": k.kode, "dari": dari.isoformat(), "sampai": sampai.isoformat(),
                "jadwal": [_ringkas_publik(b) for b in qs] or "tidak ada jadwal (kosong)"}


class InfoMataKuliah(AlatBaca):
    nama = "info_mata_kuliah"
    deskripsi = ("Cari mata kuliah (kode atau potongan nama): SKS, kelas yang mengambil, dosen pengampu per kelas, "
                 "dan jadwal mingguannya di semester aktif. Pakai untuk 'siapa dosen PBO?', 'PBO kelas B hari apa?'.")
    parameter = {"type": "object", "properties": {"kata_kunci": {"type": "string"}}, "required": ["kata_kunci"]}

    def jalankan(self, user, arg):
        kunci = str(arg.get("kata_kunci") or "").strip()
        if not kunci:
            raise ValueError("Isi kata_kunci.")
        qs = MataKuliah.objects.filter(Q(kode__iexact=kunci) | Q(nama__icontains=kunci))
        if not qs.exists():
            qs = MataKuliah.objects.all()
            for kata in kunci.split():
                qs = qs.filter(nama__icontains=kata)
        if not qs.exists():   # singkatan, mis. "PBO" -> Pemrograman Berorientasi Objek
            singkat = kunci.replace(".", "").upper()
            qs = MataKuliah.objects.filter(pk__in=[m.pk for m in MataKuliah.objects.only("nama")
                                                   if "".join(w[0] for w in m.nama.split()).upper() == singkat])
        semester = Semester.aktif_sekarang()
        hasil = []
        for mk in qs[:8]:
            per_kelas = {}
            for p in mk.pengampu.select_related("dosen", "kelas__prodi").order_by("kelas__kode"):
                per_kelas.setdefault(p.kelas.kode, {"kelas": p.kelas.nama_tampil, "dosen": [], "jadwal": []})
                per_kelas[p.kelas.kode]["dosen"].append(p.dosen.nama)
            for j in JadwalTetap.objects.filter(mata_kuliah=mk, semester=semester,
                                                status__in=StatusBooking.menempati_slot()).select_related(
                    "ruangan", "kelas__prodi"):
                kode = j.kelas.kode if j.kelas_id else "-"
                per_kelas.setdefault(kode, {"kelas": j.kelas.nama_tampil if j.kelas_id else "-", "dosen": [],
                                            "jadwal": []})
                per_kelas[kode]["jadwal"].append(
                    f"{j.nama_hari} {j.jam_mulai:%H:%M}-{j.jam_selesai:%H:%M} di {j.ruangan.nama}")
            hasil.append({"kode": mk.kode, "nama": mk.nama, "sks": mk.sks, "kelas": list(per_kelas.values())})
        return hasil or "mata kuliah tidak ditemukan"


class CariWaktu(AlatBaca):
    nama = "cari_waktu_kosong"
    deskripsi = (
        "MESIN PENJADWAL. Cari tanggal+jam+ruangan yang kosong untuk dosen DAN semua mahasiswa kelas terkait "
        "sekaligus. Wajib dipakai sebelum mengajukan booking/pindah kuliah. Untuk memindah pertemuan, isi "
        "pertemuan_ids (kelas, mata kuliah, dan durasi diambil otomatis). Untuk kuliah gabungan isi beberapa "
        "kelas. mingguan=true untuk jadwal permanen tiap minggu sampai akhir semester.")
    parameter = {"type": "object", "properties": {
        "pertemuan_ids": {"type": "array", "items": {"type": "integer"}},
        "kelas": {"type": "array", "items": {"type": "string"}, "description": "kode kelas"},
        "kode_mk": {"type": "string"},
        "durasi_menit": {"type": "integer"},
        "tanggal_dari": {"type": "string"}, "tanggal_sampai": {"type": "string"},
        "jam_paling_awal": {"type": "string"}, "jam_paling_akhir": {"type": "string"},
        "hari_dilarang": {"type": "array", "items": {"type": "string"}, "description": "contoh: [\"Jumat\"]"},
        "tanggal_dilarang": {"type": "array", "items": {"type": "string"}},
        "gedung": {"type": "string"}, "kapasitas_min": {"type": "integer"},
        "mingguan": {"type": "boolean"}, "jumlah_pilihan": {"type": "integer"},
    }}

    def boleh(self, user):
        return user.boleh_booking_ruangan()

    def jalankan(self, user, arg):
        pertemuan = _pertemuan(arg.get("pertemuan_ids"))
        dosen, kelas, mk = _peserta(user, _kelas_list(arg.get("kelas")), _mk(arg), pertemuan)
        durasi = int(arg.get("durasi_menit") or 0)
        if not durasi and pertemuan:
            durasi = int(waktu.durasi_jam(pertemuan[0].jam_mulai, pertemuan[0].jam_selesai) * 60)
        if not durasi and mk:
            durasi = mk.sks * 60 - 10   # 3 SKS = 3 sesi = 170 menit (07.30-10.20, termasuk jeda)
        dari = _tgl(arg, "tanggal_dari", waktu.hari_ini())
        sampai = _tgl(arg, "tanggal_sampai", dari + timedelta(days=13))
        mingguan = bool(arg.get("mingguan"))
        batasan = Batasan(
            tanggal_dari=dari, tanggal_sampai=min(sampai, dari + timedelta(days=60)), durasi_menit=durasi or 100,
            jam_paling_awal=_jam(arg, "jam_paling_awal", waktu.jam_buka()),
            jam_paling_akhir=_jam(arg, "jam_paling_akhir", waktu.jam_tutup()),
            hari_dilarang=_hari(arg.get("hari_dilarang")),
            tanggal_dilarang={waktu.parse_tanggal(str(t)) for t in arg.get("tanggal_dilarang") or []},
            gedung=arg.get("gedung") or "", kapasitas_min=int(arg.get("kapasitas_min") or 0),
            mingguan=mingguan, tanggal_akhir_mingguan=_akhir_semester(dari) if mingguan else None,
            abaikan_booking={b.pk for b in pertemuan}, hindari=[(b.tanggal, b.jam_mulai, b.jam_selesai) for b in pertemuan],
            jumlah_pilihan=min(int(arg.get("jumlah_pilihan") or 5), 10))
        mesin = MesinPenjadwal(dosen, kelas, mk)
        if mingguan and pertemuan and pertemuan[0].jadwal_tetap_id:
            batasan.abaikan_booking |= set(pertemuan[0].jadwal_tetap.pertemuan.values_list("pk", flat=True))
        pilihan = [k.ke_dict() for k in mesin.cari(batasan)]
        return {
            "dicek_untuk": {"dosen": [d.nama for d in dosen], "kelas": [k.nama_tampil for k in kelas],
                            "jumlah_mahasiswa": mesin.jumlah_peserta, "durasi_menit": batasan.durasi_menit},
            "pilihan": pilihan,
            "catatan": "Tidak ada waktu yang cocok, longgarkan batasan." if not pilihan else
            "Semua pilihan sudah dicek: dosen, mahasiswa, ruangan, dan hari libur.",
        }


class DaftarSlotKonsultasi(AlatBaca):
    nama = "daftar_slot_konsultasi"
    deskripsi = "Slot konsultasi dosen yang tersedia untuk kelas mahasiswa ini."
    parameter = {"type": "object", "properties": {
        "tanggal_dari": {"type": "string"}, "tanggal_sampai": {"type": "string"}}}

    def boleh(self, user):
        return user.boleh_booking_konsultasi()

    def jalankan(self, user, arg):
        dari = _tgl(arg, "tanggal_dari", waktu.hari_ini())
        sampai = _tgl(arg, "tanggal_sampai", dari + timedelta(days=14))
        qs = (SlotKonsultasi.objects.filter(tanggal__range=(dari, sampai), dosen__mengampu__kelas=user.kelas)
              .select_related("dosen", "mata_kuliah").distinct()
              .annotate(terisi=Count("booking", filter=Q(booking__status__in=StatusBooking.menempati_slot()))))
        return [{"slot_id": s.pk, "dosen": s.dosen.nama, "mata_kuliah": s.mata_kuliah.nama if s.mata_kuliah else "Semua",
                 "tanggal": s.tanggal.isoformat(), "hari": waktu.hari_dari(s.tanggal),
                 "jam": f"{s.jam_mulai:%H:%M}-{s.jam_selesai:%H:%M}", "lokasi": s.lokasi,
                 "sisa_kuota": max(0, s.kuota - s.terisi)} for s in qs if s.diampu_untuk(user.kelas)]


class FormatCsvAlat(AlatBaca):
    nama = "format_csv"
    deskripsi = "Format file CSV yang bisa diimpor (nama file, kolom, contoh). Pakai sebelum ajukan_impor."
    parameter = {"type": "object", "properties": {}}

    def boleh(self, user):
        return user.adalah_admin()

    def jalankan(self, user, arg):
        return [{"nama_file": f.nama_file, "judul": f.judul, "kolom": f.kolom, "kunci": f.kunci,
                 "contoh": f.contoh, "catatan": f.catatan} for f in SEMUA_FORMAT]


# ----------------------------------------------------------------------
# Alat ubah (membuat rencana)
# ----------------------------------------------------------------------
class AjukanBooking(AlatUbah):
    nama = "ajukan_booking"
    deskripsi = ("Buat rencana booking ruangan sekali pakai (rapat, kuliah tambahan, kuliah gabungan, acara). "
                 "Isi kelas kalau untuk kelas tertentu; jadwal semua mahasiswanya ikut dicek.")
    parameter = {"type": "object", "properties": {
        "ruangan": {"type": "string"}, "tanggal": {"type": "string"},
        "jam_mulai": {"type": "string"}, "jam_selesai": {"type": "string"},
        "keperluan": {"type": "string"}, "kelas": {"type": "array", "items": {"type": "string"}},
        "kode_mk": {"type": "string"}},
        "required": ["ruangan", "tanggal", "jam_mulai", "jam_selesai", "keperluan"]}

    def boleh(self, user):
        return user.boleh_booking_ruangan()

    def siapkan(self, user, arg):
        r, t = _ruangan(arg), _tgl(arg, "tanggal")
        m, s = _jam(arg, "jam_mulai"), _jam(arg, "jam_selesai")
        dosen, kelas, mk = _peserta(user, _kelas_list(arg.get("kelas")), _mk(arg))
        mesin = MesinPenjadwal(dosen, kelas, mk)
        bentrok = mesin.bentrok_peserta(t, m, s)
        if bentrok:
            raise BookingError("Bentrok dengan jadwal peserta: " + "; ".join(bentrok[:3]))
        keperluan = (arg.get("keperluan") or "").strip()
        peringatan = "" if r.kapasitas >= mesin.jumlah_peserta else \
            f"Kapasitas {r.nama} ({r.kapasitas}) kurang dari {mesin.jumlah_peserta} mahasiswa."
        rincian = [f"Ruangan: {r.nama} ({r.gedung}, {r.kapasitas} kursi)",
                   f"Waktu: {waktu.tanggal_panjang(t)}, {m:%H.%M}-{s:%H.%M}", f"Keperluan: {keperluan}"]
        if kelas:
            rincian.append("Kelas: " + ", ".join(k.nama_tampil for k in kelas))
        return {"judul": f"Booking {r.nama}", "rincian": rincian, "peringatan": peringatan, "data": {
            "ruangan_id": r.pk, "tanggal": t.isoformat(), "mulai": f"{m:%H:%M}", "selesai": f"{s:%H:%M}",
            "keperluan": keperluan, "kelas_ids": [k.pk for k in kelas], "mk_id": mk.pk if mk else None}}

    def eksekusi(self, user, data):
        kelas = list(Kelas.objects.filter(pk__in=data["kelas_ids"]))
        tipe, pemakai = (PemakaiTipe.KELAS, kelas[0].kode) if kelas else ("", "")
        detail = DetailBooking(keperluan=data["keperluan"], mata_kuliah=MataKuliah.objects.filter(pk=data["mk_id"]).first(),
                               pemakai_tipe=tipe, pemakai=pemakai, kelas_tambahan=tuple(kelas[1:]))
        b = layanan.buat_booking(user, Ruangan.objects.get(pk=data["ruangan_id"]), waktu.parse_tanggal(data["tanggal"]),
                                 waktu.parse_jam(data["mulai"]), waktu.parse_jam(data["selesai"]), detail)
        return f"Booking {b} tersimpan.", reverse("booking:detail", args=[b.pk])


class AjukanBatal(AlatUbah):
    nama = "ajukan_batal_booking"
    deskripsi = "Buat rencana membatalkan satu booking milik user (id dari jadwal_saya)."
    parameter = {"type": "object", "properties": {
        "booking_id": {"type": "integer"}, "alasan": {"type": "string"}}, "required": ["booking_id"]}

    def siapkan(self, user, arg):
        b = Booking.objects.select_related("resource").filter(pk=int(arg["booking_id"])).first()
        if b is None or not user.boleh_membatalkan(b) or not b.bisa_dibatalkan:
            raise BookingError("Booking itu tidak bisa kamu batalkan.")
        return {"judul": f"Batalkan {b.keperluan}", "peringatan": "",
                "rincian": [f"{b.resource.nama}, {waktu.tanggal_panjang(b.tanggal)} {b.jam_mulai:%H.%M}-{b.jam_selesai:%H.%M}"],
                "data": {"booking_id": b.pk, "alasan": (arg.get("alasan") or "")[:200]}}

    def eksekusi(self, user, data):
        b = layanan.batalkan(user, Booking.objects.get(pk=data["booking_id"]), data["alasan"])
        return f"{b} dibatalkan.", reverse("booking:riwayat")


class AjukanPindahPertemuan(AlatUbah):
    nama = "ajukan_pindah_pertemuan"
    deskripsi = ("Rencana memindah SATU kali pertemuan kuliah ke waktu/ruang baru (kuliah pengganti). "
                 "Beberapa pertemuan_ids dari kelas berbeda = digabung jadi satu kuliah gabungan. "
                 "Mahasiswa dan dosen terkait otomatis diberi notifikasi.")
    parameter = {"type": "object", "properties": {
        "pertemuan_ids": {"type": "array", "items": {"type": "integer"}},
        "ruangan": {"type": "string"}, "tanggal": {"type": "string"},
        "jam_mulai": {"type": "string"}, "jam_selesai": {"type": "string"}, "alasan": {"type": "string"}},
        "required": ["pertemuan_ids", "ruangan", "tanggal", "jam_mulai", "jam_selesai"]}

    def boleh(self, user):
        return user.role == Role.DOSEN or user.adalah_admin()

    def siapkan(self, user, arg):
        pertemuan = _pertemuan(arg.get("pertemuan_ids"))
        if not pertemuan:
            raise ValueError("pertemuan_ids wajib diisi.")
        r, t = _ruangan(arg), _tgl(arg, "tanggal")
        m, s = _jam(arg, "jam_mulai"), _jam(arg, "jam_selesai")
        dosen, kelas, mk = _peserta(user, [], None, pertemuan)
        mesin = MesinPenjadwal(dosen, kelas, mk)
        bentrok = mesin.bentrok_peserta(t, m, s, abaikan={b.pk for b in pertemuan})
        if bentrok:
            raise BookingError("Bentrok dengan jadwal peserta: " + "; ".join(bentrok[:3]))
        rincian = [f"Batalkan: {b.keperluan}, {waktu.tanggal_panjang(b.tanggal)} {b.jam_mulai:%H.%M} ({b.resource.nama})"
                   for b in pertemuan]
        rincian += [f"Ganti ke: {waktu.tanggal_panjang(t)}, {m:%H.%M}-{s:%H.%M} di {r.nama}",
                    "Kelas: " + ", ".join(k.nama_tampil for k in kelas),
                    f"Notifikasi dikirim ke {mesin.jumlah_peserta} mahasiswa"]
        peringatan = "" if r.kapasitas >= mesin.jumlah_peserta else \
            f"Kapasitas {r.nama} ({r.kapasitas}) kurang dari {mesin.jumlah_peserta} mahasiswa."
        return {"judul": f"Pindah pertemuan {mk.nama if mk else ''}".strip(), "rincian": rincian,
                "peringatan": peringatan, "data": {
                    "pertemuan_ids": [b.pk for b in pertemuan], "ruangan_id": r.pk, "tanggal": t.isoformat(),
                    "mulai": f"{m:%H:%M}", "selesai": f"{s:%H:%M}", "alasan": (arg.get("alasan") or "")[:200]}}

    def eksekusi(self, user, data):
        b = layanan.pindah_pertemuan(
            user, _pertemuan(data["pertemuan_ids"]), Ruangan.objects.get(pk=data["ruangan_id"]),
            waktu.parse_tanggal(data["tanggal"]), waktu.parse_jam(data["mulai"]), waktu.parse_jam(data["selesai"]),
            data.get("alasan", ""))
        return f"Pertemuan dipindah ke {b}.", reverse("booking:detail", args=[b.pk])


class AjukanPindahJadwalTetap(AlatUbah):
    nama = "ajukan_pindah_jadwal_tetap"
    deskripsi = ("Rencana memindah jadwal kuliah tetap SECARA PERMANEN (semua pertemuan sisa semester). "
                 "Cari dulu dengan cari_waktu_kosong mingguan=true. jadwal_tetap_id dari jadwal_saya.")
    parameter = {"type": "object", "properties": {
        "jadwal_tetap_id": {"type": "string"}, "mulai_tanggal": {"type": "string"},
        "jam_mulai": {"type": "string"}, "jam_selesai": {"type": "string"}, "ruangan": {"type": "string"}},
        "required": ["jadwal_tetap_id", "mulai_tanggal", "jam_mulai", "jam_selesai", "ruangan"]}

    def boleh(self, user):
        return user.role == Role.DOSEN or user.adalah_admin()

    def siapkan(self, user, arg):
        j = JadwalTetap.objects.select_related("kelas", "mata_kuliah", "ruangan").filter(
            pk=str(arg["jadwal_tetap_id"])).first()
        if j is None:
            raise ValueError("Jadwal tetap tidak ditemukan.")
        r, t = _ruangan(arg), _tgl(arg, "mulai_tanggal")
        m, s = _jam(arg, "jam_mulai"), _jam(arg, "jam_selesai")
        dosen, kelas, mk = _peserta(user, [j.kelas] if j.kelas_id else [], j.mata_kuliah)
        mesin = MesinPenjadwal(dosen, kelas, mk)
        abaikan = set(j.pertemuan.values_list("pk", flat=True))
        tanggal = BookingService.tanggal_berulang(t, sampai=_akhir_semester(t))
        for tgl in tanggal:
            bentrok = mesin.bentrok_peserta(tgl, m, s, abaikan)
            if bentrok:
                raise BookingError(f"{waktu.tanggal_panjang(tgl)} bentrok: " + "; ".join(bentrok[:2]))
        peringatan = "" if r.kapasitas >= mesin.jumlah_peserta else \
            f"Kapasitas {r.nama} ({r.kapasitas}) kurang dari {mesin.jumlah_peserta} mahasiswa."
        return {"judul": f"Pindah permanen {j.keperluan}", "peringatan": peringatan, "rincian": [
            f"Lama: setiap {j.nama_hari} {j.jam_mulai:%H.%M}-{j.jam_selesai:%H.%M} di {j.ruangan.nama}",
            f"Baru: setiap {waktu.hari_dari(t)} {m:%H.%M}-{s:%H.%M} di {r.nama}, mulai {waktu.tanggal_panjang(t)}",
            f"{len(tanggal)} pertemuan sampai akhir semester, notifikasi ke {mesin.jumlah_peserta} mahasiswa"],
            "data": {"jadwal_id": str(j.pk), "tanggal": t.isoformat(), "mulai": f"{m:%H:%M}",
                     "selesai": f"{s:%H:%M}", "ruangan_id": r.pk}}

    def eksekusi(self, user, data):
        baru, jumlah = layanan.pindah_jadwal_tetap(
            user, JadwalTetap.objects.get(pk=data["jadwal_id"]), waktu.parse_tanggal(data["tanggal"]),
            waktu.parse_jam(data["mulai"]), waktu.parse_jam(data["selesai"]), Ruangan.objects.get(pk=data["ruangan_id"]))
        return f"Jadwal dipindah: {baru} ({jumlah} pertemuan).", reverse("akun:jadwal_saya")


class AjukanJadwalTetap(AlatUbah):
    nama = "ajukan_jadwal_tetap"
    deskripsi = ("Rencana booking kelas TETAP/mingguan baru (berulang setiap minggu sampai akhir semester atau "
                 "sejumlah minggu). Korti: otomatis untuk kelasnya, lalu menunggu persetujuan admin. "
                 "Cari dulu dengan cari_waktu_kosong mingguan=true kalau waktunya belum pasti.")
    parameter = {"type": "object", "properties": {
        "ruangan": {"type": "string"}, "mulai_tanggal": {"type": "string", "description": "YYYY-MM-DD pertemuan pertama"},
        "jam_mulai": {"type": "string"}, "jam_selesai": {"type": "string"}, "keperluan": {"type": "string"},
        "kelas": {"type": "string", "description": "kode kelas; korti tidak perlu mengisi"},
        "kode_mk": {"type": "string"},
        "jumlah_minggu": {"type": "integer", "description": "1-24; kosongkan = sampai akhir semester"}},
        "required": ["ruangan", "mulai_tanggal", "jam_mulai", "jam_selesai", "keperluan"]}

    def boleh(self, user):
        return user.boleh_buat_jadwal_tetap()

    def siapkan(self, user, arg):
        r, t = _ruangan(arg), _tgl(arg, "mulai_tanggal")
        m, s = _jam(arg, "jam_mulai"), _jam(arg, "jam_selesai")
        kelas = _kelas_list([arg["kelas"]] if arg.get("kelas") else [])
        if user.role == Role.KORTI:          # korti hanya boleh untuk kelasnya sendiri
            if kelas and kelas[0].pk != user.kelas_id:
                raise BookingError("Korti hanya bisa mengajukan jadwal tetap untuk kelasnya sendiri.")
            kelas = [user.kelas]
        dosen, kelas, mk = _peserta(user, kelas, _mk(arg))
        minggu = arg.get("jumlah_minggu")
        tanggal = (BookingService.tanggal_berulang(t, jumlah_minggu=int(minggu)) if minggu
                   else BookingService.tanggal_berulang(t, sampai=_akhir_semester(t)))
        if not tanggal:
            raise BookingError("Semua tanggal jatuh pada hari libur.")
        mesin = MesinPenjadwal(dosen, kelas, mk)
        for tgl in tanggal:
            bentrok = mesin.bentrok_peserta(tgl, m, s)
            if bentrok:
                raise BookingError(f"{waktu.tanggal_panjang(tgl)} bentrok: " + "; ".join(bentrok[:2]))
        keperluan = (arg.get("keperluan") or "").strip()
        peringatan = "" if r.kapasitas >= mesin.jumlah_peserta else \
            f"Kapasitas {r.nama} ({r.kapasitas}) kurang dari {mesin.jumlah_peserta} mahasiswa."
        rincian = [f"Setiap {waktu.hari_dari(t)} {m:%H.%M}-{s:%H.%M} di {r.nama} ({r.kapasitas} kursi)",
                   f"Mulai {waktu.tanggal_panjang(t)}, {len(tanggal)} pertemuan", f"Keperluan: {keperluan}"]
        if kelas:
            rincian.append("Kelas: " + ", ".join(k.nama_tampil for k in kelas))
        if user.butuh_persetujuan_jadwal_tetap():
            rincian.append("Setelah disetujui di sini, pengajuan masih menunggu persetujuan admin.")
        return {"judul": f"Jadwal tetap {keperluan}"[:150], "rincian": rincian, "peringatan": peringatan, "data": {
            "ruangan_id": r.pk, "tanggal": t.isoformat(), "mulai": f"{m:%H:%M}", "selesai": f"{s:%H:%M}",
            "keperluan": keperluan, "kelas_id": kelas[0].pk if kelas else None, "mk_id": mk.pk if mk else None,
            "jumlah_minggu": int(minggu) if minggu else None}}

    def eksekusi(self, user, data):
        detail = DetailBooking(keperluan=data["keperluan"], mata_kuliah=MataKuliah.objects.filter(pk=data["mk_id"]).first(),
                               kelas=Kelas.objects.filter(pk=data["kelas_id"]).first())
        j, jumlah = layanan.buat_jadwal_tetap(
            user, Ruangan.objects.get(pk=data["ruangan_id"]), waktu.parse_tanggal(data["tanggal"]),
            waktu.parse_jam(data["mulai"]), waktu.parse_jam(data["selesai"]), detail,
            jumlah_minggu=data["jumlah_minggu"], ikut_semester=not data["jumlah_minggu"])
        status = "menunggu persetujuan admin" if j.status == StatusBooking.MENUNGGU else "aktif"
        return f"Jadwal tetap {j} dibuat ({jumlah} pertemuan, {status}).", reverse("akun:jadwal_saya")


class SusunSlotKonsultasi(AlatUbah):
    nama = "susun_slot_konsultasi"
    deskripsi = ("Untuk dosen: susun banyak slot konsultasi sekaligus dari jam kosong dosen "
                 "(dan jam kosong kelas yang diampu kalau kode_mk diisi), lalu buat rencananya.")
    parameter = {"type": "object", "properties": {
        "tanggal_dari": {"type": "string"}, "tanggal_sampai": {"type": "string"},
        "durasi_slot_menit": {"type": "integer"}, "kode_mk": {"type": "string"},
        "jam_paling_awal": {"type": "string"}, "jam_paling_akhir": {"type": "string"},
        "hari_dilarang": {"type": "array", "items": {"type": "string"}},
        "maks_menit_per_hari": {"type": "integer"}, "jumlah_slot_maks": {"type": "integer"},
        "kuota_per_slot": {"type": "integer"}, "lokasi": {"type": "string"}, "kode_akses": {"type": "string"}},
        "required": ["tanggal_dari", "tanggal_sampai", "durasi_slot_menit", "lokasi"]}

    def boleh(self, user):
        return user.role == Role.DOSEN

    def siapkan(self, user, arg):
        mk = _mk(arg)
        kelas = [p.kelas for p in user.mengampu.filter(mata_kuliah=mk).select_related("kelas")] if mk else []
        durasi = int(arg["durasi_slot_menit"])
        if not 5 <= durasi <= 240:
            raise ValueError("Durasi slot 5 sampai 240 menit.")
        dari = _tgl(arg, "tanggal_dari")
        batasan = Batasan(
            tanggal_dari=dari, tanggal_sampai=min(_tgl(arg, "tanggal_sampai"), dari + timedelta(days=31)),
            jam_paling_awal=_jam(arg, "jam_paling_awal", waktu.parse_jam("08:00")),
            jam_paling_akhir=_jam(arg, "jam_paling_akhir", waktu.parse_jam("16:00")),
            hari_dilarang=_hari(arg.get("hari_dilarang")) | {5, 6})
        slot = MesinPenjadwal([user], kelas, mk).susun_slot(
            batasan, durasi, int(arg.get("maks_menit_per_hari") or 120), min(int(arg.get("jumlah_slot_maks") or 20), 60))
        if not slot:
            raise BookingError("Tidak ada jam kosong yang cocok dengan batasan itu.")
        kuota = max(1, min(int(arg.get("kuota_per_slot") or 1), 50))
        lokasi = (arg.get("lokasi") or "").strip()[:100]
        per_hari = {}
        for t, m, s in slot:
            per_hari.setdefault(t, []).append(f"{m:%H.%M}")
        rincian = [f"{waktu.tanggal_panjang(t)}: {', '.join(j)}" for t, j in per_hari.items()]
        rincian.append(f"{len(slot)} slot x {durasi} menit, kuota {kuota}, lokasi {lokasi}"
                       + (f", mata kuliah {mk.nama}" if mk else ""))
        return {"judul": f"Buka {len(slot)} slot konsultasi", "rincian": rincian, "peringatan": "", "data": {
            "slot": [[t.isoformat(), f"{m:%H:%M}", f"{s:%H:%M}"] for t, m, s in slot], "kuota": kuota,
            "lokasi": lokasi, "mk_id": mk.pk if mk else None, "kode_akses": (arg.get("kode_akses") or "")[:20]}}

    def eksekusi(self, user, data):
        mk = MataKuliah.objects.filter(pk=data["mk_id"]).first()
        dibuat = []
        for t, m, s in data["slot"]:
            tgl, mulai = waktu.parse_tanggal(t), waktu.parse_jam(m)
            if waktu.sudah_lewat(tgl, mulai):
                raise BookingError(f"Slot {t} {m} sudah lewat.")
            dibuat.append(SlotKonsultasi(dosen=user, nama=f"Konsultasi {user.nama}", tanggal=tgl, jam_mulai=mulai,
                                         jam_selesai=waktu.parse_jam(s), kuota=data["kuota"], lokasi=data["lokasi"],
                                         mata_kuliah=mk, kode_akses=data["kode_akses"]))
        for slot in dibuat:   # multi-table inheritance tidak bisa bulk_create
            slot.save()
        return f"{len(dibuat)} slot konsultasi dibuka.", reverse("booking:slot_saya")


class AmbilKonsultasi(AlatUbah):
    nama = "ajukan_ambil_konsultasi"
    deskripsi = "Untuk mahasiswa: rencana mengambil slot konsultasi (slot_id dari daftar_slot_konsultasi)."
    parameter = {"type": "object", "properties": {
        "slot_id": {"type": "integer"}, "kode_akses": {"type": "string"}}, "required": ["slot_id"]}

    def boleh(self, user):
        return user.boleh_booking_konsultasi()

    def siapkan(self, user, arg):
        s = SlotKonsultasi.objects.select_related("dosen").filter(pk=int(arg["slot_id"])).first()
        if s is None:
            raise ValueError("Slot tidak ditemukan.")
        return {"judul": f"Ambil konsultasi {s.dosen.nama}", "peringatan": "", "rincian": [
            f"{waktu.tanggal_panjang(s.tanggal)} {s.jam_mulai:%H.%M}-{s.jam_selesai:%H.%M}, {s.lokasi}"],
            "data": {"slot_id": s.pk, "kode_akses": arg.get("kode_akses") or ""}}

    def eksekusi(self, user, data):
        b = layanan.ambil_konsultasi(user, SlotKonsultasi.objects.get(pk=data["slot_id"]), data["kode_akses"])
        return f"Konsultasi diambil: {b}.", reverse("booking:detail", args=[b.pk])


class AjukanImpor(AlatUbah):
    nama = "ajukan_impor"
    deskripsi = ("Untuk admin: ubah data mentah (dari chat, file, PDF, foto) menjadi CSV sesuai format_csv, lalu kirim "
                 "di sini. Boleh BEBERAPA file sekaligus (mis. kelas.csv + users.csv); sistem otomatis memproses "
                 "dengan urutan aman (kelas dulu baru users). Sistem menjalankan pratinjau. Kalau ada baris error, "
                 "perbaiki CSV-nya lalu coba lagi, atau tanyakan admin apakah baris yang valid saja disimpan "
                 "(simpan_yang_valid=true).")
    parameter = {"type": "object", "properties": {
        "file": {"type": "array", "description": "satu atau beberapa file", "items": {
            "type": "object", "properties": {
                "nama_file": {"type": "string", "description": "contoh: users.csv"},
                "isi_csv": {"type": "string", "description": "baris pertama = nama kolom"}},
            "required": ["nama_file", "isi_csv"]}},
        "simpan_yang_valid": {"type": "boolean",
                              "description": "true = baris error dilewati, baris valid tetap disimpan"}},
        "required": ["file"]}

    def boleh(self, user):
        return user.adalah_admin()

    def siapkan(self, user, arg):
        daftar = arg.get("file") or []
        if not daftar and arg.get("isi_csv"):          # bentuk lama: satu file
            daftar = [{"nama_file": arg.get("nama_file"), "isi_csv": arg.get("isi_csv")}]
        file_teks = {}
        for f in daftar if isinstance(daftar, list) else []:
            nama = str(f.get("nama_file") or "data.csv").strip().lower()
            if not nama.endswith(".csv"):
                nama += ".csv"
            file_teks[nama] = str(f.get("isi_csv") or "")
        if not file_teks:
            raise ValueError("Isi minimal satu file CSV.")
        sebagian = bool(arg.get("simpan_yang_valid"))
        hasil = Importer(user, dry_run=True, sebagian=True).jalankan(file_teks)
        if hasil.error and (not sebagian or not hasil.jumlah_valid):
            raise ValueError(
                f"Pratinjau: {hasil.jumlah_valid} perubahan valid, {len(hasil.error)} baris error. "
                + " | ".join(hasil.error[:10])
                + (" | Perbaiki CSV lalu kirim lagi, atau tanyakan admin apakah baris valid saja yang disimpan."
                   if hasil.jumlah_valid else ""))
        if not hasil.jumlah_valid:
            raise ValueError("Tidak ada perubahan: semua data sudah sama dengan yang ada di sistem.")
        rincian = [f"{f.judul}: tambah {f.ditambah}, ubah {f.diubah}, hapus {f.dihapus}, sama {f.dilewati}"
                   for f in hasil.file] + hasil.catatan
        peringatan = ""
        if hasil.error:
            peringatan = (f"{len(hasil.error)} baris error akan DILEWATI: " + " | ".join(hasil.error[:5]))
            rincian += hasil.error[:10]
        return {"judul": f"Impor {', '.join(f.judul for f in hasil.file)}", "peringatan": peringatan,
                "rincian": rincian, "data": {"file": file_teks, "sebagian": sebagian}}

    def eksekusi(self, user, data):
        hasil = Importer(user, dry_run=False, sebagian=data.get("sebagian", False)).jalankan(data["file"])
        if not hasil.disimpan:
            raise BookingError("Impor gagal: " + " | ".join(hasil.error[:5]))
        lewat = f" {len(hasil.error)} baris error dilewati." if hasil.error else ""
        return (f"Impor selesai: {hasil.total_perubahan} perubahan.{lewat} Bisa dibatalkan di Riwayat impor.",
                reverse("master:riwayat_impor"))


SEMUA_ALAT = [JadwalSaya(), HariLibur(), DaftarRuangan(), JadwalRuangan(), WaktuKosongRuangan(), RuangKosong(),
              DaftarKelas(), CariOrang(), JadwalDosen(), JadwalKelas(), InfoMataKuliah(),
              CariWaktu(), DaftarSlotKonsultasi(), FormatCsvAlat(), AjukanBooking(), AjukanBatal(),
              AjukanPindahPertemuan(), AjukanJadwalTetap(), AjukanPindahJadwalTetap(), SusunSlotKonsultasi(), AmbilKonsultasi(),
              AjukanImpor()]


def alat_untuk(user):
    """Hanya alat yang sesuai hak akses role user."""
    return {a.nama: a for a in SEMUA_ALAT if a.boleh(user)}
