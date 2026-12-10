from django.shortcuts import redirect
from django.urls import reverse


class PeranMiddleware:
    """Mengubah request.user menjadi class sesuai role-nya (Admin, Dosen, Korti, ...).

    Setelah ini, kode lain cukup memanggil request.user.boleh_buat_jadwal_tetap()
    dan Python otomatis menjalankan versi milik role tersebut (polymorphism).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            user.sebagai_peran()
        return self.get_response(request)


class WajibGantiPasswordMiddleware:
    """User dengan password awal (sama dengan NIM/NIP) wajib menggantinya dulu."""

    BEBAS = ("akun:ganti_password_awal", "akun:logout")
    KUNCI_LEWATI = "lewati_ganti_password"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if (user.is_authenticated and user.wajib_ganti_password
                and not request.session.get(self.KUNCI_LEWATI)
                and not request.path.startswith(("/static/", "/api/", "/django-admin/", "/manifest", "/sw.js"))
                and request.path not in [reverse(n) for n in self.BEBAS]):
            return redirect("akun:ganti_password_awal")
        return self.get_response(request)
