"""
API REST versi 1. Dipakai kalau nanti ada aplikasi mobile native (Flutter / Android).
Semua aturan tetap lewat BookingService, sama persis dengan versi web.
Login: POST /api/v1/token/ {username, password} -> {token}. Kirim header
"Authorization: Token <token>" di setiap request berikutnya.
"""
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.akademik.models import MataKuliah
from apps.booking.models import Booking, Ruangan, SlotKonsultasi, StatusBooking
from apps.booking.services import BookingError, BookingService, DetailBooking
from apps.core import waktu

from .serializers import BookingSerializer, BuatBookingSerializer, RuanganSerializer, SlotSerializer


class SudahGantiPassword(permissions.BasePermission):
    message = "Ganti password awal dulu lewat aplikasi web."

    def has_permission(self, request, view):
        u = request.user
        if u and u.is_authenticated:
            u.sebagai_peran()
            return not u.wajib_ganti_password
        return False


IZIN = [permissions.IsAuthenticated, SudahGantiPassword]


def _error(e):
    return Response({"detail": e.pesan, "bisa_antre": e.bisa_antre}, status=status.HTTP_409_CONFLICT
                    if e.bisa_antre else status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@permission_classes(IZIN)
def saya(request):
    u = request.user
    return Response({
        "id": u.pk, "username": u.username, "nama": u.nama, "role": u.role,
        "kelas": u.kelas.kode if u.kelas_id else None,
        "menu": [m.item.kode for m in u.daftar_menu()],
        "boleh_booking_ruangan": u.boleh_booking_ruangan(),
        "boleh_buat_jadwal_tetap": u.boleh_buat_jadwal_tetap(),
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
                           pemakai=d.get("pemakai", ""), antre_jika_penuh=d.get("antre", False))
    try:
        b = BookingService().buat_booking(request.user, d["ruangan"], d["tanggal"], d["jam_mulai"], d["jam_selesai"], detail)
    except BookingError as e:
        return _error(e)
    return Response(BookingSerializer(b).data, status=201)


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
            "rencana": [_rencana_json(r) for r in p.rencana.all()]}


@api_view(["GET", "POST"])
@permission_classes(IZIN)
def asisten(request):
    """GET: riwayat chat. POST: {pesan} (+ file 'berkas' multipart) -> balasan AI + rencana."""
    from apps.asisten import berkas, llm
    from apps.asisten.layanan import AsistenService
    from apps.asisten.models import PesanAI

    if request.method == "POST":
        try:
            f = request.FILES.get("berkas")
            isi_file = berkas.ekstrak(f) if f else ""
            p = AsistenService().kirim(request.user, request.data.get("pesan", ""), isi_file, f.name if f else "")
        except (ValueError, llm.AIError) as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"balasan": _pesan_json(p), "sisa_kuota": AsistenService.sisa_kuota(request.user)})
    riwayat = list(PesanAI.objects.filter(user=request.user).prefetch_related("rencana")
                   .order_by("-dibuat_pada", "-id")[:40])[::-1]
    return Response({"aktif": llm.ai_aktif(), "mode": request.user.mode_ai,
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
