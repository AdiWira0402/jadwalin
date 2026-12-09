from django.shortcuts import render


def error_403(request, exception=None):
    return render(request, "core/error.html", {"kode": 403, "pesan": str(exception) or "Akses ditolak."}, status=403)


def error_404(request, exception=None):
    return render(request, "core/error.html", {"kode": 404, "pesan": "Halaman tidak ditemukan."}, status=404)


def error_500(request):
    return render(request, "core/error.html", {"kode": 500, "pesan": "Terjadi kesalahan di server."}, status=500)
