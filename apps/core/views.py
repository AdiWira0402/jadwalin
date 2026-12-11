from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.cache import cache_control

from apps.booking.models import Ruangan
from apps.booking.services import BookingService

from . import waktu
from .kalender import PILIHAN_URUT, GridRuangan, urutkan_detail


@login_required
def beranda(request):
    """Dashboard: kalender ruangan per hari (seperti tampilan Google Calendar)."""
    try:
        tanggal = waktu.parse_tanggal(request.GET["tanggal"]) if request.GET.get("tanggal") else waktu.hari_ini()
    except ValueError:
        tanggal = waktu.hari_ini()
    gedung_semua = list(Ruangan.objects.filter(aktif=True).values_list("gedung", flat=True).distinct().order_by("gedung"))
    gedung = request.GET.get("gedung", "")
    ruangan = Ruangan.objects.filter(aktif=True).order_by("gedung", "nama")
    if gedung:
        ruangan = ruangan.filter(gedung=gedung)
    ruangan = list(ruangan)
    booking = list(BookingService.booking_harian(tanggal, [r.pk for r in ruangan]).select_related("resource__ruangan"))
    grid = GridRuangan(tanggal, ruangan, booking, request.user.boleh_booking_ruangan())
    detail, urut = urutkan_detail(booking, request.GET.get("urut"))
    pengingat = {}
    if request.user.adalah_admin():
        from apps.akun.models import PermintaanReset
        from apps.booking.models import JadwalTetap, StatusBooking

        pengingat = {"reset": PermintaanReset.objects.filter(status="BARU").count(),
                     "pengajuan": JadwalTetap.objects.filter(status=StatusBooking.MENUNGGU).count()}
    return render(request, "core/beranda.html", {
        "tanggal": tanggal, "hari": waktu.hari_dari(tanggal), "tanggal_panjang": waktu.tanggal_panjang(tanggal),
        "kemarin": tanggal - timedelta(days=1), "besok": tanggal + timedelta(days=1),
        "hari_ini": waktu.hari_ini(), "gedung": gedung, "gedung_semua": gedung_semua,
        "detail": detail, "urut": urut, "pilihan_urut": PILIHAN_URUT, "judul_detail": "Detail jadwal hari ini",
        "pengingat": pengingat,
        **grid.konteks(),
    })


@cache_control(max_age=3600)
def manifest(request):
    import json

    data = {
        "name": settings.APP_NAME, "short_name": settings.APP_NAME,
        "description": "Jadwal dan booking ruangan kampus",
        "start_url": "/", "scope": "/", "display": "standalone", "orientation": "any",
        "background_color": "#ffffff", "theme_color": "#1f6feb", "lang": "id",
        "icons": [
            {"src": static("img/ikon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("img/ikon-512.png"), "sizes": "512x512", "type": "image/png"},
            {"src": static("img/ikon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    return HttpResponse(json.dumps(data), content_type="application/manifest+json")


def service_worker(request):
    """Service worker harus dilayani dari root supaya scope-nya seluruh aplikasi."""
    path = settings.BASE_DIR / "static" / "js" / "sw.js"
    isi = path.read_text(encoding="utf-8").replace("__VERSI__", settings.APP_VERSION)
    isi = isi.replace("__OFFLINE__", "/offline/")
    resp = HttpResponse(isi, content_type="application/javascript")
    resp["Cache-Control"] = "no-cache"
    resp["Service-Worker-Allowed"] = "/"
    return resp


def offline(request):
    return render(request, "core/offline.html")


def sehat(request):
    """Cek server hidup (dipakai UptimeRobot setiap 10 menit supaya server gratis tidak tertidur).
    Sengaja tidak menyentuh database, supaya database Neon tetap boleh tidur dan kuotanya hemat."""
    return HttpResponse("ok", content_type="text/plain")


def unduh(request):
    """Halaman publik untuk mengunduh APK Android terbaru."""
    from .rilis import info_apk

    apk = info_apk()
    return render(request, "core/unduh.html", {"apk_url": apk["url"], "apk_versi": apk["versi"]})
