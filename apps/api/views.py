"""
API REST versi 1. Dipakai kalau nanti ada aplikasi mobile native (Flutter / Android).
Semua aturan tetap lewat BookingService, sama persis dengan versi web.
Login: POST /api/v1/token/ {username, password} -> {token}. Kirim header
"Authorization: Token <token>" di setiap request berikutnya.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Min, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.akademik.models import MataKuliah
from apps.akun import push
from apps.akun.models import LogAktivitas, Perangkat
from apps.booking.models import Booking, JadwalTetap, Ruangan, SlotKonsultasi, StatusBooking
from apps.booking.services import BookingError, BookingService, DetailBooking
from apps.core import waktu

from .serializers import BookingSerializer, BuatBookingSerializer, RuanganSerializer, SlotSerializer


class PakaiPeran(permissions.BasePermission):
    """Ubah request.user menjadi class role-nya (Admin/Dosen/Korti/...) supaya method polymorphism berlaku.
    Ganti password awal boleh dilewati (sama seperti versi web); aplikasi menampilkan pengingat
    berdasarkan field wajib_ganti_password di /saya/."""

    def has_permission(self, request, view):
        u = request.user
        if u and u.is_authenticated:
            u.sebagai_peran()
            return True
        return False


IZIN = [permissions.IsAuthenticated, PakaiPeran]


def _error(e):
    return Response({"detail": e.pesan, "bisa_antre": e.bisa_antre}, status=status.HTTP_409_CONFLICT
                    if e.bisa_antre else status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@permission_classes(IZIN)
def saya(request):
    from apps.asisten.layanan import AsistenService

    u = request.user
    if u.role == "DOSEN":
        terkait = [{"mk_id": p.mata_kuliah_id, "mata_kuliah": p.mata_kuliah.nama, "kelas": p.kelas.kode,
                    "kelas_tampil": p.kelas.nama_tampil} for p in u.mengampu.select_related("mata_kuliah", "kelas__prodi")]
    elif u.kelas_id:
        terkait = [{"mk_id": p.mata_kuliah_id, "mata_kuliah": p.mata_kuliah.nama, "dosen": p.dosen.nama}
                   for p in u.kelas.pengampu.select_related("mata_kuliah", "dosen")]
    else:
        terkait = []
    return Response({
        "id": u.pk, "username": u.username, "nama": u.nama, "role": u.role, "nama_role": u.nama_role,
        "kelas": u.kelas.kode if u.kelas_id else None,
        "kelas_tampil": u.kelas.nama_tampil if u.kelas_id else None,
        "info": [{"label": a, "nilai": str(b)} for a, b in u.info_profil()],
        "menu": [m.item.kode for m in u.daftar_menu()],
        "adalah_admin": u.adalah_admin(),
        "boleh_booking_ruangan": u.boleh_booking_ruangan(),
        "boleh_buat_jadwal_tetap": u.boleh_buat_jadwal_tetap(),
        "butuh_persetujuan_jadwal_tetap": u.butuh_persetujuan_jadwal_tetap(),
        "boleh_booking_konsultasi": u.boleh_booking_konsultasi(),
        "wajib_ganti_password": u.wajib_ganti_password,
        "mode_ai": u.mode_ai,
        "sisa_kuota_ai": AsistenService.sisa_kuota(u),
        "notif_belum_dibaca": u.notifikasi.filter(dibaca=False).count(),
        "mata_kuliah_terkait": terkait,
    })


@api_view(["GET"])
@permission_classes(IZIN)
def ruangan(request):
    return Response(RuanganSerializer(Ruangan.objects.filter(aktif=True), many=True).data)


@api_view(["GET"])
@permission_classes(IZIN)
def jadwal_harian(request):
    try:
        tanggal = waktu.parse_tanggal(request.query_params.get("tanggal", "")) if request.query_params.get("tanggal") else waktu.hari_ini()
    except ValueError:
        return Response({"detail": "Format tanggal YYYY-MM-DD."}, status=400)
    rs = Ruangan.objects.filter(aktif=True)
    if request.query_params.get("gedung"):
        rs = rs.filter(gedung=request.query_params["gedung"])
    data = BookingService.booking_harian(tanggal, list(rs.values_list("pk", flat=True)))
    return Response({"tanggal": tanggal, "hari": waktu.hari_dari(tanggal),
                     "ruangan": RuanganSerializer(rs, many=True).data,
                     "booking": BookingSerializer(data, many=True).data})


@api_view(["GET"])
@permission_classes(IZIN)
def ruang_kosong(request):
    p = request.query_params
    try:
        tanggal = waktu.parse_tanggal(p.get("tanggal", ""))
        mulai, selesai = waktu.parse_jam(p.get("mulai", "")), waktu.parse_jam(p.get("selesai", ""))
    except (ValueError, IndexError):
        return Response({"detail": "Parameter: tanggal=YYYY-MM-DD&mulai=HH:MM&selesai=HH:MM"}, status=400)
    qs = BookingService().ruang_kosong(tanggal, mulai, selesai, int(p.get("kapasitas") or 0), p.get("gedung", ""))
    return Response(RuanganSerializer(qs, many=True).data)


@api_view(["GET"])
@permission_classes(IZIN)
def waktu_kosong(request):
    """Cari Ruang (v1.2): ?dari=YYYY-MM-DD&sampai=..&durasi=100&jam_mulai=HH:MM(opsional)
    &gedung=..&ruangan=<id>&kapasitas=..&urut=awal|lama|ruang. Jam mulai kosong = semua waktu kosong."""

    p = request.query_params
    try:
        dari = waktu.parse_tanggal(p["dari"]) if p.get("dari") else waktu.hari_ini()
        sampai = waktu.parse_tanggal(p["sampai"]) if p.get("sampai") else dari
        durasi = int(p.get("durasi") or 60)
        jam_mulai = waktu.parse_jam(p["jam_mulai"]) if p.get("jam_mulai") else None
        kapasitas = int(p.get("kapasitas") or 0)
    except (ValueError, IndexError):
        return Response({"detail": "Format tanggal YYYY-MM-DD, jam HH:MM, durasi dalam menit."}, status=400)
    if sampai < dari:
        return Response({"detail": "Tanggal akhir harus setelah tanggal awal."}, status=400)
    sampai = min(sampai, dari + timedelta(days=30))
    rs = Ruangan.objects.filter(aktif=True, kapasitas__gte=kapasitas)
    if p.get("ruangan"):
        rs = rs.filter(pk=p["ruangan"])
    elif p.get("gedung"):
        rs = rs.filter(gedung=p["gedung"])
    celah = BookingService().waktu_kosong_ruangan(rs, dari, sampai, max(durasi, 10), urut=p.get("urut") or "awal",
                                                  jam_mulai=jam_mulai)
    return Response([{"ruangan": RuanganSerializer(c["ruangan"]).data, "tanggal": c["tanggal"],
                      "hari": waktu.hari_dari(c["tanggal"]), "mulai": c["mulai"].strftime("%H:%M"),
                      "selesai": c["selesai"].strftime("%H:%M"), "menit": c["menit"], "durasi": c["durasi"],
                      "usul_mulai": c["usul_mulai"].strftime("%H:%M"), "usul_selesai": c["usul_selesai"].strftime("%H:%M")}
                     for c in celah])


@api_view(["GET"])
@permission_classes(IZIN)
def jadwal_ruangan(request, pk):
    """Semua pemakaian satu ruangan di rentang tanggal (untuk kalender ruangan). ?dari=&sampai= (maks 62 hari)."""
    r = get_object_or_404(Ruangan, pk=pk)
    try:
        dari = _tanggal(request.query_params.get("dari"), waktu.hari_ini())
        sampai = _tanggal(request.query_params.get("sampai"), dari + timedelta(days=30))
    except ValueError as e:
        return Response({"detail": str(e)}, status=400)
    if (sampai - dari).days > 62 or sampai < dari:
        return Response({"detail": "Rentang maksimal 62 hari."}, status=400)
    qs = (Booking.objects.filter(resource_id=r.pk, tanggal__range=(dari, sampai),
                                 status__in=StatusBooking.menempati_slot() + [StatusBooking.ANTRE])
          .select_related("resource", "user", "mata_kuliah").order_by("tanggal", "jam_mulai"))
    return Response({"ruangan": RuanganSerializer(r).data, "jadwal": BookingSerializer(qs, many=True).data})


@api_view(["GET", "POST"])
@permission_classes(IZIN)
def booking(request):
    if request.method == "GET":
        qs = Booking.objects.filter(user=request.user, tanggal__gte=waktu.hari_ini()).select_related(
            "resource", "mata_kuliah").order_by("tanggal", "jam_mulai")
        return Response(BookingSerializer(qs[:200], many=True).data)
    s = BuatBookingSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    mk = MataKuliah.objects.filter(pk=d.get("mata_kuliah") or 0).first()
    detail = DetailBooking(keperluan=d["keperluan"], mata_kuliah=mk, pemakai_tipe=d.get("pemakai_tipe", ""),
                           pemakai=d.get("pemakai", ""), antre_jika_penuh=d.get("antre", False),
                           kelas_tambahan=_kelas_tambahan(d.get("kelas_tambahan"), d.get("pemakai")))
    try:
        b = BookingService().buat_booking(request.user, d["ruangan"], d["tanggal"], d["jam_mulai"], d["jam_selesai"], detail)
    except BookingError as e:
        return _error(e)
    return Response(BookingSerializer(b).data, status=201)


def _kelas_tambahan(kode_list, kecuali=""):
    """Kode kelas gabungan dari aplikasi -> objek Kelas (kode yang tidak dikenal diabaikan)."""
    from apps.akademik.models import Kelas

    kode = [k for k in (kode_list or []) if k and k != kecuali]
    return tuple(Kelas.objects.filter(kode__in=kode)) if kode else ()


@api_view(["GET"])
@permission_classes(IZIN)
def daftar_kelas(request):
    """Semua kelas, untuk pilihan "Kelas lain..." dan "Kelas gabungan" di form booking."""
    from apps.akademik.models import Kelas

    return Response([{"kode": k.kode, "nama": k.nama_tampil} for k in Kelas.objects.select_related("prodi")])


@api_view(["POST"])
@permission_classes(IZIN)
def batal(request, pk):
    b = get_object_or_404(Booking, pk=pk)
    try:
        BookingService().batalkan(request.user, b, request.data.get("alasan", ""))
    except BookingError as e:
        return _error(e)
    b.refresh_from_db()
    return Response(BookingSerializer(b).data)


@api_view(["GET"])
@permission_classes(IZIN)
def konsultasi(request):
    qs = (SlotKonsultasi.objects.filter(tanggal__gte=waktu.hari_ini()).select_related("dosen", "mata_kuliah")
          .annotate(terisi=Count("booking", filter=Q(booking__status__in=StatusBooking.menempati_slot())))
          .order_by("tanggal", "jam_mulai"))
    return Response(SlotSerializer(qs[:200], many=True).data)


@api_view(["GET", "POST"])
@permission_classes(IZIN)
def konsultasi_saya(request):
    """Dosen: GET slot miliknya yang akan datang, POST buka slot baru
    {tanggal, jam_mulai, jam_selesai, kuota, lokasi, mata_kuliah?, kode_akses?}."""
    from apps.booking.forms import SlotKonsultasiForm

    u = request.user
    if u.role != "DOSEN":
        return Response({"detail": "Khusus dosen."}, status=403)
    if request.method == "POST":
        data = {k: ("" if v is None else str(v)) for k, v in request.data.items()}
        form = SlotKonsultasiForm(data, dosen=u)
        if not form.is_valid():
            pesan = " ".join(m for v in form.errors.values() for m in v)
            return Response({"detail": pesan or "Periksa lagi isian."}, status=400)
        slot = form.save(commit=False)
        slot.dosen, slot.nama = u, f"Konsultasi {u.nama}"
        slot.save()
        return Response({"id": slot.pk, "pesan": "Slot konsultasi dibuka."}, status=201)
    qs = (SlotKonsultasi.objects.filter(dosen=u, tanggal__gte=waktu.hari_ini()).select_related("dosen", "mata_kuliah")
          .annotate(terisi=Count("booking", filter=Q(booking__status__in=StatusBooking.menempati_slot())))
          .order_by("tanggal", "jam_mulai"))
    return Response(SlotSerializer(qs[:200], many=True).data)


@api_view(["GET", "DELETE"])
@permission_classes(IZIN)
def konsultasi_detail(request, pk):
    """Dosen: GET peserta slot miliknya, DELETE hapus slot."""
    slot = get_object_or_404(SlotKonsultasi, pk=pk, dosen=request.user)
    if request.method == "DELETE":
        slot.delete()
        return Response({"pesan": "Slot konsultasi dihapus."})
    peserta = Booking.objects.filter(resource=slot).select_related("user__kelas__prodi").order_by("dibuat_pada", "id")
    return Response([{"nama": b.user.nama, "nomor_induk": b.user.nomor_induk,
                      "kelas": b.user.kelas.nama_tampil if b.user.kelas_id else "",
                      "status": b.status, "status_tampil": b.status_tampil, "keperluan": b.keperluan}
                     for b in peserta])


@api_view(["POST"])
@permission_classes(IZIN)
def ambil_konsultasi(request, pk):
    slot = get_object_or_404(SlotKonsultasi, pk=pk)
    try:
        b = BookingService().ambil_konsultasi(request.user, slot, request.data.get("kode_akses", ""),
                                              antre=bool(request.data.get("antre")))
    except BookingError as e:
        return _error(e)
    return Response(BookingSerializer(b).data, status=201)


# ----------------------------------------------------------------------
# Asisten AI dan notifikasi (dipakai aplikasi Flutter)
# ----------------------------------------------------------------------
def _rencana_json(r):
    return {"id": str(r.pk), "judul": r.judul, "rincian": r.baris_rincian, "peringatan": r.peringatan,
            "status": r.status, "status_tampil": r.get_status_display(), "hasil": r.hasil,
            "tautan": r.data.get("_tautan", "")}


def _pesan_json(p):
    return {"id": p.pk, "peran": p.peran, "isi": p.isi, "lampiran": p.lampiran, "waktu": p.dibuat_pada,
            "status": p.status, "galat": p.galat, "rencana": [_rencana_json(r) for r in p.rencana.all()]}


@api_view(["GET", "POST"])
@permission_classes(IZIN)
def asisten(request):
    """GET: riwayat chat. POST: {pesan} (+ file 'berkas' multipart) -> balasan AI + rencana."""
    from apps.asisten import berkas, llm
    from apps.asisten.layanan import AsistenService
    from apps.asisten.models import PesanAI

    if request.method == "POST":
        try:
            isi_file, nama_file = berkas.ekstrak_banyak(request.FILES.getlist("berkas"),
                                                        boleh_ai=request.user.adalah_admin())
            p = AsistenService().kirim(request.user, request.data.get("pesan", ""), isi_file, nama_file)
        except (ValueError, llm.AIError) as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"balasan": _pesan_json(p), "sisa_kuota": AsistenService.sisa_kuota(request.user)})
    riwayat = list(PesanAI.objects.filter(user=request.user).prefetch_related("rencana")
                   .order_by("-dibuat_pada", "-id")[:40])[::-1]
    from apps.asisten.views import contoh_pertanyaan

    return Response({"aktif": llm.ai_aktif(), "mode": request.user.mode_ai,
                     "contoh": contoh_pertanyaan(request.user),
                     "sisa_kuota": AsistenService.sisa_kuota(request.user),
                     "pesan": [_pesan_json(p) for p in riwayat]})


@api_view(["POST"])
@permission_classes(IZIN)
def rencana(request, pk, aksi):
    """aksi = setujui / batal"""
    from apps.asisten.layanan import AsistenService
    from apps.asisten.models import RencanaAI

    if aksi not in ("setujui", "batal"):
        return Response({"detail": "Aksi harus setujui atau batal."}, status=404)
    r = get_object_or_404(RencanaAI, pk=pk, user=request.user)
    try:
        r = AsistenService.jalankan_rencana(request.user, r) if aksi == "setujui" else \
            AsistenService.batalkan_rencana(request.user, r)
    except BookingError as e:
        return _error(e)
    return Response(_rencana_json(r))


@api_view(["GET", "POST"])
@permission_classes(IZIN)
def notifikasi(request):
    """GET: daftar notifikasi. POST: tandai semua sudah dibaca."""
    qs = request.user.notifikasi.all()
    if request.method == "POST":
        qs.filter(dibaca=False).update(dibaca=True)
        return Response({"ok": True})
    return Response({"belum_dibaca": qs.filter(dibaca=False).count(), "notifikasi": [
        {"id": n.pk, "judul": n.judul, "isi": n.isi, "tautan": n.tautan, "dibaca": n.dibaca, "waktu": n.dibuat_pada}
        for n in qs[:50]]})


# ======================================================================
# Tambahan untuk aplikasi mobile Flutter (v3.2)
# ======================================================================
def _tanggal(teks, default):
    try:
        return waktu.parse_tanggal(teks) if teks else default
    except ValueError:
        raise ValueError("Format tanggal YYYY-MM-DD.")


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def versi(request):
    """Dipakai aplikasi untuk cek update. Tidak perlu login."""
    from apps.core.rilis import info_apk

    apk = info_apk()
    return Response({"server": settings.APP_VERSION, "apk_versi": apk["versi"], "apk_url": apk["url"],
                     "push": push.aktif()})


@api_view(["POST"])
@permission_classes(IZIN)
def keluar(request):
    """Logout dari HP: hapus token API dan token push perangkat ini."""
    if request.data.get("token_perangkat"):
        Perangkat.objects.filter(user=request.user, token=request.data["token_perangkat"]).delete()
    Token.objects.filter(user=request.user).delete()
    return Response({"ok": True})


@api_view(["POST"])
@permission_classes(IZIN)
def ganti_password(request):
    """{lama, baru}. Aturan sama dengan versi web (validator Django, minimal 6 karakter)."""
    u = request.user
    lama, baru = request.data.get("lama", ""), request.data.get("baru", "")
    if not u.check_password(lama):
        return Response({"detail": "Password lama salah."}, status=400)
    try:
        validate_password(baru, u)
    except DjangoValidationError as e:
        return Response({"detail": " ".join(e.messages)}, status=400)
    u.set_password(baru)
    u.wajib_ganti_password = False
    u.save(update_fields=["password", "wajib_ganti_password"])
    LogAktivitas.catat(u, "ganti_password")
    return Response({"ok": True})


@api_view(["POST", "DELETE"])
@permission_classes(IZIN)
def perangkat(request):
    """POST {token, platform}: daftarkan HP untuk push notification. DELETE {token}: hapus."""
    token = (request.data.get("token") or "").strip()
    if not token or len(token) > 300:
        return Response({"detail": "Token perangkat tidak valid."}, status=400)
    if request.method == "DELETE":
        Perangkat.objects.filter(user=request.user, token=token).delete()
        return Response({"ok": True})
    Perangkat.objects.update_or_create(token=token, defaults={
        "user": request.user, "platform": (request.data.get("platform") or "android")[:20]})
    return Response({"ok": True, "push_aktif": push.aktif()})


@api_view(["GET"])
@permission_classes(IZIN)
def jadwal(request):
    """Jadwal milik user (kuliah, booking, konsultasi) di rentang tanggal. Default: minggu ini."""
    try:
        dari = _tanggal(request.query_params.get("dari"), waktu.senin_dari(waktu.hari_ini()))
        sampai = _tanggal(request.query_params.get("sampai"), dari + timedelta(days=6))
    except ValueError as e:
        return Response({"detail": str(e)}, status=400)
    if (sampai - dari).days > 62 or sampai < dari:
        return Response({"detail": "Rentang maksimal 62 hari."}, status=400)
    qs = BookingService.jadwal_rentang(request.user, dari, sampai)
    return Response({"dari": dari, "sampai": sampai, "jadwal": BookingSerializer(qs, many=True).data})


@api_view(["GET"])
@permission_classes(IZIN)
def riwayat(request):
    """Semua booking yang pernah dibuat user (terbaru dulu), 30 per halaman: ?halaman=1"""
    halaman = max(1, int(request.query_params.get("halaman") or 1))
    qs = Booking.objects.filter(user=request.user).select_related("resource", "mata_kuliah").order_by(
        "-tanggal", "-jam_mulai")
    awal = (halaman - 1) * 30
    data = list(qs[awal:awal + 31])
    return Response({"halaman": halaman, "ada_lagi": len(data) > 30,
                     "booking": BookingSerializer(data[:30], many=True).data})


@api_view(["POST"])
@permission_classes(IZIN)
def jadwal_tetap(request):
    """Ajukan jadwal tetap mingguan. {ruangan, tanggal_mulai, jam_mulai, jam_selesai, keperluan,
    jumlah_minggu? (kosong = sampai akhir semester), mata_kuliah?, kelas? (kode)}"""
    from apps.akademik.models import Kelas

    d = request.data
    try:
        r = get_object_or_404(Ruangan, pk=int(d.get("ruangan") or 0), aktif=True)
        mulai_tgl = waktu.parse_tanggal(d.get("tanggal_mulai", ""))
        mulai, selesai = waktu.parse_jam(d.get("jam_mulai", "")), waktu.parse_jam(d.get("jam_selesai", ""))
        minggu = int(d["jumlah_minggu"]) if d.get("jumlah_minggu") else None
    except (ValueError, IndexError, TypeError):
        return Response({"detail": "Periksa lagi tanggal, jam, dan ruangan."}, status=400)
    u = request.user
    kelas = Kelas.objects.filter(kode=d.get("kelas")).first() if d.get("kelas") else None
    if u.role == "KORTI":
        kelas = u.kelas   # korti hanya untuk kelasnya sendiri
    tambahan = d.getlist("kelas_tambahan") if hasattr(d, "getlist") else d.get("kelas_tambahan")
    detail = DetailBooking(keperluan=d.get("keperluan", ""), kelas=kelas,
                           mata_kuliah=MataKuliah.objects.filter(pk=d.get("mata_kuliah") or 0).first(),
                           kelas_tambahan=_kelas_tambahan(tambahan, kelas.kode if kelas else ""))
    try:
        j, jumlah = BookingService().buat_jadwal_tetap(u, r, mulai_tgl, mulai, selesai, detail,
                                                        jumlah_minggu=minggu, ikut_semester=minggu is None)
    except BookingError as e:
        return _error(e)
    return Response({"id": str(j.pk), "jumlah_pertemuan": jumlah, "status": j.status,
                     "pesan": f"{jumlah} pertemuan " + ("diajukan, menunggu persetujuan admin."
                                                       if j.status == StatusBooking.MENUNGGU else "tersimpan.")},
                    status=201)


# ---------------- Asisten AI: mode latar (aplikasi tidak perlu menunggu) ----------------
def _kuota_json(user):
    from apps.asisten.layanan import AsistenService

    total = settings.AI_KUOTA_HARIAN
    terpakai = AsistenService.terpakai_hari_ini(user)
    return {"terpakai": terpakai, "total": total, "sisa": max(0, total - terpakai),
            "token_hari_ini": AsistenService.token_hari_ini(user), "model": settings.AI_MODEL}


@api_view(["POST"])
@permission_classes(IZIN)
def asisten_kirim(request):
    """Kirim pesan, AI bekerja di latar. Balasan: {pesan_id}. Pantau lewat /asisten/status/."""
    from apps.asisten import berkas, llm
    from apps.asisten.layanan import AsistenService

    try:
        isi_file, nama_file = berkas.ekstrak_banyak(request.FILES.getlist("berkas"),
                                                    boleh_ai=request.user.adalah_admin())
        p = AsistenService().kirim_latar(request.user, request.data.get("pesan", ""), isi_file, nama_file)
    except (ValueError, llm.AIError) as e:
        return Response({"detail": str(e)}, status=400)
    return Response({"pesan_id": p.pk, "mulai": p.dibuat_pada}, status=202)


@api_view(["GET"])
@permission_classes(IZIN)
def asisten_status(request):
    from apps.asisten.layanan import AsistenService
    from apps.asisten.models import PesanAI

    p = AsistenService.sedang_proses(request.user)
    gagal = (PesanAI.objects.filter(user=request.user, peran=PesanAI.Peran.USER).order_by("-dibuat_pada", "-id")
             .values("status", "galat").first())
    return Response({"proses": bool(p), "mulai": p.dibuat_pada if p else None,
                     "galat_terakhir": gagal["galat"] if gagal and gagal["status"] == "GAGAL" else "",
                     "kuota": _kuota_json(request.user)})


@api_view(["POST"])
@permission_classes(IZIN)
def asisten_mode(request):
    from apps.akun.models import ModeAI

    mode = request.data.get("mode")
    if mode not in ModeAI.values:
        return Response({"detail": f"Mode harus salah satu dari {list(ModeAI.values)}."}, status=400)
    request.user.mode_ai = mode
    request.user.save(update_fields=["mode_ai"])
    return Response({"mode": mode})


@api_view(["POST"])
@permission_classes(IZIN)
def asisten_hapus(request):
    from apps.asisten.models import PesanAI

    PesanAI.objects.filter(user=request.user).exclude(status=PesanAI.Status.PROSES).delete()
    return Response({"ok": True})


# ---------------- Admin: ringkasan dan persetujuan dari HP ----------------
class KhususAdmin(permissions.BasePermission):
    message = "Khusus admin."

    def has_permission(self, request, view):
        return request.user.adalah_admin()


def _pengajuan_json(j):
    return {"id": str(j.pk), "keperluan": j.keperluan, "pemohon": j.pemohon.nama, "pemohon_role": j.pemohon.nama_role,
            "ruangan": j.ruangan.nama, "hari": j.nama_hari, "jam_mulai": f"{j.jam_mulai:%H:%M}",
            "jam_selesai": f"{j.jam_selesai:%H:%M}", "kelas": j.kelas.nama_tampil if j.kelas_id else j.pemakai,
            "jumlah_pertemuan": j.jumlah, "mulai": j.mulai, "diajukan": j.dibuat_pada}


@api_view(["GET"])
@permission_classes(IZIN + [KhususAdmin])
def admin_ringkasan(request):
    from apps.akun.models import PermintaanReset, User

    hari = waktu.hari_ini()
    hari_ini = Booking.objects.filter(tanggal=hari, status__in=StatusBooking.menempati_slot())
    return Response({
        "tanggal": hari,
        "pengajuan_menunggu": JadwalTetap.objects.filter(status=StatusBooking.MENUNGGU).count(),
        "permintaan_reset": PermintaanReset.objects.filter(status=PermintaanReset.Status.BARU).count(),
        "booking_hari_ini": hari_ini.count(),
        "ruangan_terpakai_hari_ini": hari_ini.values("resource").distinct().count(),
        "ruangan_aktif": Ruangan.objects.filter(aktif=True).count(),
        "antrean_hari_ini": Booking.objects.filter(tanggal__gte=hari, status=StatusBooking.ANTRE).count(),
        "pengguna": User.objects.filter(is_active=True).count(),
        "booking_7_hari": [
            {"tanggal": hari + timedelta(days=i),
             "jumlah": Booking.objects.filter(tanggal=hari + timedelta(days=i),
                                              status__in=StatusBooking.menempati_slot()).count()}
            for i in range(7)],
    })


@api_view(["GET"])
@permission_classes(IZIN)
def jam_kuliah(request):
    """Daftar sesi kuliah (A, B, ...) untuk pilihan sesi opsional di Cari Ruang HP."""
    from apps.akademik.models import JamKuliah

    return Response([{"kode": j.kode, "jam_mulai": f"{j.jam_mulai:%H:%M}", "jam_selesai": f"{j.jam_selesai:%H:%M}"}
                     for j in JamKuliah.objects.all()])


@api_view(["GET"])
@permission_classes(IZIN + [KhususAdmin])
def admin_ringkasan_detail(request, jenis):
    """Isi kartu ringkasan admin di HP (v1.2.4). Bentuknya umum supaya satu layar Flutter cukup:
    {"judul", "item": [{"judul", "sub", "ket"}]}. jenis: booking (?tanggal=), ruangan, antrean, reset, pengguna."""
    from apps.akun.models import PermintaanReset, Role, User

    hari = waktu.hari_ini()
    try:
        tgl = waktu.parse_tanggal(request.query_params["tanggal"]) if request.query_params.get("tanggal") else hari
    except (ValueError, IndexError):
        return Response({"detail": "Format tanggal YYYY-MM-DD."}, status=400)
    item = []
    if jenis == "booking":
        judul = f"Booking {waktu.tanggal_panjang(tgl)}"
        for b in (Booking.objects.filter(tanggal=tgl, status__in=StatusBooking.menempati_slot())
                  .select_related("resource", "user", "mata_kuliah").order_by("jam_mulai", "resource__nama")):
            item.append({"judul": b.mata_kuliah.nama if b.mata_kuliah_id else b.keperluan,
                         "sub": f"{b.jam_mulai:%H.%M}-{b.jam_selesai:%H.%M} · {b.resource.nama} · {b.pemakai_tampil or b.user.nama}",
                         "ket": b.get_jenis_display()})
    elif jenis == "ruangan":
        judul = "Ruang terpakai hari ini"
        per_ruang = {}
        for b in (Booking.objects.filter(tanggal=hari, status__in=StatusBooking.menempati_slot())
                  .select_related("resource", "mata_kuliah").order_by("resource__nama", "jam_mulai")):
            per_ruang.setdefault(b.resource.nama, []).append(
                f"{b.jam_mulai:%H.%M}-{b.jam_selesai:%H.%M} {b.mata_kuliah.nama if b.mata_kuliah_id else b.keperluan}")
        item = [{"judul": nama, "sub": "\n".join(isi), "ket": f"{len(isi)}x"} for nama, isi in per_ruang.items()]
    elif jenis == "antrean":
        judul = "Antrean booking"
        for b in (Booking.objects.filter(tanggal__gte=hari, status=StatusBooking.ANTRE)
                  .select_related("resource", "user").order_by("tanggal", "jam_mulai", "dibuat_pada")):
            item.append({"judul": b.keperluan,
                         "sub": f"{waktu.tanggal_panjang(b.tanggal)} {b.jam_mulai:%H.%M}-{b.jam_selesai:%H.%M} · "
                                f"{b.resource.nama} · {b.user.nama}", "ket": "Antre"})
    elif jenis == "reset":
        judul = "Permintaan reset password"
        for r in PermintaanReset.objects.filter(status=PermintaanReset.Status.BARU):
            item.append({"judul": f"{r.nama} ({r.username})",
                         "sub": f"Kontak: {r.kontak}" + (f"\n{r.pesan}" if r.pesan else ""),
                         "ket": waktu.tanggal_panjang(timezone.localtime(r.dibuat_pada).date())})
    elif jenis == "pengguna":
        judul = "Pengguna aktif"
        jumlah = dict(User.objects.filter(is_active=True).values_list("role").annotate(n=Count("id")))
        item = [{"judul": label, "sub": "", "ket": str(jumlah.get(kode, 0))} for kode, label in Role.choices]
    else:
        return Response({"detail": "Jenis tidak dikenal."}, status=404)
    return Response({"judul": judul, "item": item})


@api_view(["GET"])
@permission_classes(IZIN + [KhususAdmin])
def admin_pengajuan(request):
    qs = (JadwalTetap.objects.filter(status=StatusBooking.MENUNGGU).select_related("pemohon", "ruangan", "kelas__prodi")
          .annotate(jumlah=Count("pertemuan"), mulai=Min("pertemuan__tanggal")).order_by("mulai"))
    return Response([_pengajuan_json(j) for j in qs])


@api_view(["POST"])
@permission_classes(IZIN + [KhususAdmin])
def admin_proses(request, pk, aksi):
    """aksi = setujui / tolak (tolak wajib {alasan})."""
    j = get_object_or_404(JadwalTetap, pk=pk)
    try:
        if aksi == "setujui":
            BookingService().setujui(request.user, j)
        elif aksi == "tolak":
            BookingService().tolak(request.user, j, request.data.get("alasan", ""))
        else:
            return Response({"detail": "Aksi harus setujui atau tolak."}, status=404)
    except BookingError as e:
        return _error(e)
    j.refresh_from_db()
    return Response({"id": str(j.pk), "status": j.status})
