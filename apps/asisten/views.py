"""Halaman chat asisten AI (web). Versi API untuk aplikasi Flutter ada di apps/api/views.py."""
from django.contrib import messages
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.akun.models import ModeAI
from apps.booking.services import BookingError

from . import berkas, llm
from .layanan import AsistenService
from .models import PesanAI, RencanaAI


@login_required
def chat(request):
    if request.method == "POST":
        teks = request.POST.get("pesan", "")
        isi_file = nama_file = ""
        try:
            isi_file, nama_file = berkas.ekstrak_banyak(request.FILES.getlist("berkas"),
                                                        boleh_ai=request.user.adalah_admin())
            # Langsung kembali; AI bekerja di latar. Halaman akan menampilkan "sedang berpikir" + timer.
            AsistenService().kirim_latar(request.user, teks, isi_file, nama_file)
        except (ValueError, llm.AIError) as e:
            messages.error(request, str(e))
        return redirect("asisten:chat")
    proses = AsistenService.sedang_proses(request.user)
    riwayat = list(PesanAI.objects.filter(user=request.user).prefetch_related("rencana")
                   .order_by("-dibuat_pada", "-id")[:40])[::-1]
    terpakai = AsistenService.terpakai_hari_ini(request.user)
    total = settings.AI_KUOTA_HARIAN
    return render(request, "asisten/chat.html", {
        "riwayat": riwayat, "ai_aktif": llm.ai_aktif(), "proses": proses,
        "contoh": contoh_pertanyaan(request.user), "mode_langsung": request.user.mode_ai == ModeAI.LANGSUNG,
        "kuota": {"terpakai": terpakai, "total": total, "sisa": max(0, total - terpakai),
                  "persen": min(100, round(terpakai * 100 / total)) if total else 100,
                  "model": settings.AI_MODEL, "token": AsistenService.token_hari_ini(request.user)},
    })


@login_required
def status(request):
    """Dipanggil JavaScript tiap 2 detik selama AI bekerja."""
    proses = AsistenService.sedang_proses(request.user)
    return JsonResponse({"proses": bool(proses)})


def contoh_pertanyaan(user):
    contoh = ["Jadwalku hari ini apa saja?", "Kapan saja libur bulan ini?"]
    if user.role == "DOSEN":
        contoh += ["Kuliahku Senin depan tidak bisa, carikan pengganti minggu itu, jangan lewat jam 6 sore",
                   "Buat konsultasi 15 menit per mahasiswa minggu depan, maksimal 2 jam per hari, jangan Jumat, di ruang dosen"]
    elif user.adalah_admin():
        contoh += ["Rapikan data ini jadi users.csv lalu siapkan impornya (lampirkan file Excel)",
                   "Ruang apa yang kosong besok jam 10-12 untuk 40 orang?"]
    elif user.boleh_booking_ruangan():
        contoh += ["Carikan ruang untuk kelasku Kamis depan sore, 2 jam"]
    if user.boleh_booking_konsultasi():
        contoh += ["Ada slot konsultasi apa minggu ini?"]
    return contoh


@login_required
@require_POST
def setujui(request, pk):
    rencana = get_object_or_404(RencanaAI, pk=pk, user=request.user)
    try:
        r = AsistenService.jalankan_rencana(request.user, rencana)
        (messages.success if r.status == RencanaAI.Status.DIJALANKAN else messages.error)(request, r.hasil)
    except BookingError as e:
        messages.error(request, e.pesan)
    return redirect("asisten:chat")


@login_required
@require_POST
def batal(request, pk):
    rencana = get_object_or_404(RencanaAI, pk=pk, user=request.user)
    try:
        AsistenService.batalkan_rencana(request.user, rencana)
        messages.info(request, "Rencana dibatalkan.")
    except BookingError as e:
        messages.error(request, e.pesan)
    return redirect("asisten:chat")


@login_required
@require_POST
def ganti_mode(request):
    u = request.user
    u.mode_ai = ModeAI.TANYA if u.mode_ai == ModeAI.LANGSUNG else ModeAI.LANGSUNG
    u.save(update_fields=["mode_ai"])
    messages.success(request, f"Izin asisten: {u.get_mode_ai_display()}.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else "asisten:chat")


@login_required
@require_POST
def hapus_riwayat(request):
    PesanAI.objects.filter(user=request.user).delete()
    RencanaAI.objects.filter(user=request.user, status=RencanaAI.Status.MENUNGGU).update(
        status=RencanaAI.Status.DIBATALKAN)
    messages.info(request, "Riwayat chat dihapus.")
    return redirect("asisten:chat")
