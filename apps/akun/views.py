from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.shortcuts import redirect, render

from apps.booking.services import BookingService
from apps.core import waktu
from apps.core.akses import perlu
from apps.core.kalender import GridMingguan

from .models import LogAktivitas


class FormLogin(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Username / NIM / NIP"
        self.fields["username"].widget.attrs.update(autocomplete="username", autocapitalize="none")
        self.fields["password"].widget.attrs.update(autocomplete="current-password")

    error_messages = {
        "invalid_login": "Username atau password salah.",
        "inactive": "Akun ini nonaktif. Hubungi admin prodi.",
    }


class LoginView(auth_views.LoginView):
    template_name = "akun/login.html"
    authentication_form = FormLogin
    redirect_authenticated_user = True

    def form_valid(self, form):
        resp = super().form_valid(form)
        LogAktivitas.catat(form.get_user(), "login")
        return resp


def _mata_kuliah_terkait(user):
    if user.role == "DOSEN":
        return [(p.mata_kuliah, p.kelas) for p in user.mengampu.select_related("mata_kuliah", "kelas__prodi")]
    if user.kelas_id:
        hasil = {}
        for p in user.kelas.pengampu.select_related("mata_kuliah", "dosen"):
            hasil.setdefault(p.mata_kuliah, []).append(p.dosen.nama)
        return [(mk, ", ".join(d)) for mk, d in hasil.items()]
    return []


@login_required
def profil(request):
    user = request.user
    form = PasswordChangeForm(user, request.POST or None)
    buka_password = False
    if request.method == "POST":
        buka_password = True
        if form.is_valid():
            form.save()
            update_session_auth_hash(request, form.user)
            LogAktivitas.catat(user, "ganti_password")
            messages.success(request, "Password berhasil diganti.")
            return redirect("akun:profil")
    return render(request, "akun/profil.html", {
        "form": form, "buka_password": buka_password, "mk_terkait": _mata_kuliah_terkait(user),
        "info": user.info_profil(),
    })


@login_required
def ganti_password_awal(request):
    user = request.user
    form = PasswordChangeForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        u = form.save()
        u.wajib_ganti_password = False
        u.save(update_fields=["wajib_ganti_password"])
        update_session_auth_hash(request, u)
        LogAktivitas.catat(u, "ganti_password_awal")
        messages.success(request, "Password baru tersimpan. Selamat datang!")
        return redirect("core:beranda")
    return render(request, "akun/ganti_password_awal.html", {"form": form})


@perlu(lambda u: not u.adalah_admin())
def jadwal_saya(request):
    user = request.user
    try:
        acuan = waktu.parse_tanggal(request.GET["minggu"]) if request.GET.get("minggu") else waktu.hari_ini()
    except ValueError:
        acuan = waktu.hari_ini()
    senin = waktu.senin_dari(acuan)
    booking = list(BookingService.jadwal_mingguan(user, senin))
    grid = GridMingguan(senin, booking, user)
    minggu = senin + timedelta(days=6)
    return render(request, "akun/jadwal_saya.html", {
        "senin": senin, "minggu": minggu,
        "judul_minggu": f"{senin.day} {waktu.NAMA_BULAN[senin.month][:3]} - {minggu.day} {waktu.NAMA_BULAN[minggu.month][:3]} {minggu.year}",
        "minggu_lalu": senin - timedelta(days=7), "minggu_depan": senin + timedelta(days=7),
        "ini_minggu_ini": senin == waktu.senin_dari(waktu.hari_ini()),
        **grid.konteks(),
    })
