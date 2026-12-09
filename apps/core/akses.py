"""Pengecekan hak akses di sisi server. Menu yang disembunyikan saja tidak cukup aman."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def perlu(cek, pesan="Halaman ini tidak tersedia untuk akunmu."):
    """Dekorator view: @perlu(lambda u: u.boleh_booking_ruangan())."""

    def dekor(view):
        @login_required
        @wraps(view)
        def bungkus(request, *args, **kwargs):
            if not cek(request.user):
                raise PermissionDenied(pesan)
            return view(request, *args, **kwargs)

        return bungkus

    return dekor


hanya_admin = perlu(lambda u: u.adalah_admin())
