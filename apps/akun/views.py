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
from apps.core.kalender import PILIHAN_URUT, GridMingguan, urutkan_detail

from datetime import timedelta as _td

from django import forms
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.akses import hanya_admin

from .models import LogAktivitas, PermintaanReset, User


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
        "form": form, "buka_password": buka_password, "mk_terkait": _kelompokkan_mk(_mata_kuliah_terkait(user), user),
        "info": user.info_profil(),
    })


def _kelompokkan_mk(daftar, user):
    """[(mk, kelas/dosen), ...] -> [(mk, [teks, ...]), ...]: satu baris per mata kuliah."""
    hasil = {}
    for mk, ket in daftar:
        teks = ket.nama_tampil if user.role == "DOSEN" else str(ket)
        isi = hasil.setdefault(mk.pk, (mk, []))[1]
        if teks not in isi:
            isi.append(teks)
    return list(hasil.values())


@login_required
def ganti_password_awal(request):
    user = request.user
    form = PasswordChangeForm(user, request.POST or None)
    if request.method == "POST" and request.POST.get("lewati"):
        # Boleh dilewati untuk sesi ini. Pengingat tetap muncul di Profil dan saat login berikutnya.
        request.session["lewati_ganti_password"] = True
        messages.warning(request, "Ganti password dilewati. Segera ganti di menu Profil supaya akunmu aman.")
        return redirect("core:beranda")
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
    detail, urut = urutkan_detail(booking, request.GET.get("urut"))
    minggu = senin + timedelta(days=6)
    return render(request, "akun/jadwal_saya.html", {
        "senin": senin, "minggu": minggu,
        "judul_minggu": f"{senin.day} {waktu.NAMA_BULAN[senin.month][:3]} - {minggu.day} {waktu.NAMA_BULAN[minggu.month][:3]} {minggu.year}",
        "minggu_lalu": senin - timedelta(days=7), "minggu_depan": senin + timedelta(days=7),
        "ini_minggu_ini": senin == waktu.senin_dari(waktu.hari_ini()),
        "detail": detail, "urut": urut, "pilihan_urut": PILIHAN_URUT, "judul_detail": "Detail jadwal minggu ini",
        "tampil_tanggal": True,
        **grid.konteks(),
    })


class FormLupaPassword(forms.ModelForm):
    class Meta:
        model = PermintaanReset
        fields = ["username", "nama", "kontak", "pesan"]
        labels = {"pesan": "Pesan untuk admin (opsional)"}
        widgets = {"pesan": forms.Textarea(attrs={"rows": 3})}


def _ip(request):
    return request.META.get("REMOTE_ADDR")


def lupa_password(request):
    """Form menghubungi admin. Tidak mengubah apa pun secara otomatis.

    Pesan balasan selalu sama, ada atau tidak ada akunnya, supaya orang lain tidak bisa
    menebak username yang terdaftar. Dibatasi 3 permintaan per jam per alamat IP.
    """
    form = FormLupaPassword(request.POST or None)
    terkirim = False
    if request.method == "POST" and form.is_valid():
        batas = timezone.now() - _td(hours=1)
        if PermintaanReset.objects.filter(ip=_ip(request), dibuat_pada__gte=batas).count() >= 3:
            form.add_error(None, "Terlalu banyak permintaan. Coba lagi 1 jam lagi atau hubungi admin prodi langsung.")
        else:
            p = form.save(commit=False)
            p.ip = _ip(request)
            p.user = User.objects.filter(username__iexact=p.username.strip()).first()
            p.save()
            LogAktivitas.catat(None, "minta_reset", p.username)
            terkirim = True
    return render(request, "akun/lupa_password.html", {"form": form, "terkirim": terkirim})


@hanya_admin
def permintaan_reset(request):
    tampil = request.GET.get("status", PermintaanReset.Status.BARU)
    qs = PermintaanReset.objects.select_related("user__kelas__prodi", "diproses_oleh")
    if tampil:
        qs = qs.filter(status=tampil)
    return render(request, "akun/permintaan_reset.html", {
        "daftar": qs[:200], "tampil": tampil, "status_pilihan": PermintaanReset.Status.choices})


@hanya_admin
@require_POST
def proses_reset(request, pk):
    p = PermintaanReset.objects.select_related("user").get(pk=pk)
    aksi = request.POST.get("aksi")
    if p.status != PermintaanReset.Status.BARU:
        messages.error(request, "Permintaan ini sudah diproses.")
        return redirect("akun:permintaan_reset")
    if aksi == "reset":
        if not p.user:
            messages.error(request, "Akun dengan username itu tidak ditemukan. Tolak atau hubungi pemohon.")
            return redirect("akun:permintaan_reset")
        p.user.set_password(p.user.nomor_induk)
        p.user.wajib_ganti_password = True
        p.user.save(update_fields=["password", "wajib_ganti_password"])
        p.status = PermintaanReset.Status.SELESAI
        messages.success(request, f"Password {p.user.nama} direset ke nomor induknya. Kabari pemohon lewat {p.kontak}.")
    elif aksi == "tolak":
        p.status = PermintaanReset.Status.DITOLAK
        messages.info(request, "Permintaan ditolak.")
    else:
        raise PermissionDenied
    p.diproses_oleh, p.diproses_pada = request.user, timezone.now()
    p.save()
    LogAktivitas.catat(request.user, f"reset_{aksi}", p.username)
    return redirect("akun:permintaan_reset")


@hanya_admin
@require_POST
def ganti_mode(request):
    u = request.user
    u.mode_profesional = not u.mode_profesional
    u.save(update_fields=["mode_profesional"])
    messages.success(request, "Mode profesional aktif." if u.mode_profesional else "Kembali ke mode biasa.")
    nxt = request.POST.get("next", "/")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else "/")


@login_required
def notifikasi(request):
    """Daftar notifikasi. Membuka halaman ini = semua ditandai sudah dibaca."""
    daftar = list(request.user.notifikasi.all()[:100])
    request.user.notifikasi.filter(dibaca=False).update(dibaca=True)
    return render(request, "akun/notifikasi.html", {"daftar": daftar})
