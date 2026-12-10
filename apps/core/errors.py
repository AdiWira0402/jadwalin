from django.shortcuts import render


def error_403(request, exception=None):
    return render(request, "core/error.html", {"kode": 403, "pesan": str(exception) or "Akses ditolak."}, status=403)


def error_404(request, exception=None):
    return render(request, "core/error.html", {"kode": 404, "pesan": "Halaman tidak ditemukan."}, status=404)


def error_500(request):
    return render(request, "core/error.html", {"kode": 500, "pesan": "Terjadi kesalahan di server."}, status=500)


def csrf_gagal(request, reason=""):
    """Token formulir kedaluwarsa (misalnya halaman lama, atau login ulang di tab lain).
    Daripada halaman error teknis, kembalikan user ke halaman tadi dengan pesan yang jelas."""
    from django.contrib import messages
    from django.shortcuts import redirect
    from django.utils.http import url_has_allowed_host_and_scheme

    messages.warning(request, "Halaman sudah kedaluwarsa (misalnya karena login ulang). Silakan ulangi sekali lagi.")
    asal = request.META.get("HTTP_REFERER", "")
    if not url_has_allowed_host_and_scheme(asal, allowed_hosts={request.get_host()}):
        asal = "/"
    return redirect(asal)
