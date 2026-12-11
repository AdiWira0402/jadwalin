"""Login boleh pakai username ATAU nomor induk (NIM/NIP).

Username tetap unik dan ditentukan admin (mahasiswa = NIM, dosen = alias pendek).
Nomor induk hanya dipakai kalau tepat SATU akun yang memilikinya, supaya tidak salah orang.
"""
from django.contrib.auth.backends import ModelBackend

from .models import User


class UsernameAtauNomorInduk(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        username = (username or kwargs.get(User.USERNAME_FIELD) or "").strip()
        if not username or password is None:
            return None
        user = User.objects.filter(username=username).first()
        if user is None:
            sama = list(User.objects.filter(username__iexact=username)[:2])   # huruf besar/kecil bebas
            user = sama[0] if len(sama) == 1 else None
        if user is None:
            cocok = list(User.objects.filter(nomor_induk__iexact=username)[:2])
            user = cocok[0] if len(cocok) == 1 else None
        if user is None:
            User().set_password(password)   # samakan waktu proses supaya tidak bisa menebak akun dari kecepatan
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
