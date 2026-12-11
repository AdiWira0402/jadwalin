from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.akademik.models import JamKuliah, Jurusan, Kelas, Pengampu, Prodi, Semester
from apps.akun.models import PemakaiTipe, Role, User
from apps.core import waktu
from apps.core.akses import hanya_admin, perlu
from apps.core.paginasi import halaman

from .forms import AlasanForm, BookingRuangForm, CariRuangForm, CariWaktuRuangForm, SlotKonsultasiForm
from .models import Booking, JadwalTetap, JenisBooking, Ruangan, SlotKonsultasi, StatusBooking
from .services import BookingError, BookingService, DetailBooking

boleh_booking_ruang = perlu(lambda u: u.boleh_booking_ruangan())


def _kembali(request, default):
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect(default)


def _label_sesi(d):
    a, b = d.get("sesi") or "", d.get("sesi_selesai") or ""
    return f"{a}-{b}" if a and b and a != b else (a or b)


def _data_sesi():
    return {j.kode: [f"{j.jam_mulai:%H:%M}", f"{j.jam_selesai:%H:%M}"] for j in JamKuliah.objects.all()}


# ----------------------------------------------------------------------
# Cari ruang kosong
# ----------------------------------------------------------------------
@boleh_booking_ruang
def cari(request):
    """Dua tab: "Pilih Waktu" (waktu diketahui -> ruangan kosong) dan
    "Pilih Ruangan" (ruangan/gedung diketahui -> kapan kosong)."""
    tab = "ruangan" if request.GET.get("tab") == "ruangan" else "waktu"
    hasil = celah = None
    hari_ini = waktu.hari_ini()
    awal = {"tanggal": hari_ini, "jam_mulai": "07:30", "jam_selesai": "09:20"}
    data_waktu = request.GET if tab == "waktu" and "tanggal" in request.GET else None
    form = CariRuangForm(data_waktu, initial=awal)
    if data_waktu and form.is_valid():
        d = form.cleaned_data
        hasil = BookingService().ruang_kosong(d["tanggal"], d["jam_mulai"], d["jam_selesai"],
                                              d.get("kapasitas") or 0, d.get("gedung"))
    data_ruang = request.GET if tab == "ruangan" and "dari" in request.GET else None
    form_ruang = CariWaktuRuangForm(data_ruang, initial={"dari": hari_ini, "sampai": hari_ini + timedelta(days=6),
                                                         "ruangan": request.GET.get("ruangan") or None})
    if data_ruang and form_ruang.is_valid():
        d = form_ruang.cleaned_data
        celah = BookingService().waktu_kosong_ruangan(form_ruang.ruangan_qs(), d["dari"], d["sampai"], d["durasi"],
                                                      d.get("jam_dari"), d.get("jam_sampai"), d.get("urut") or "awal")
    return render(request, "booking/cari.html", {"tab": tab, "form": form, "hasil": hasil, "form_ruang": form_ruang,
                                                 "celah": celah, "sesi": _data_sesi()})


# ----------------------------------------------------------------------
# Form booking ruangan (sekali / berulang)
# ----------------------------------------------------------------------
@boleh_booking_ruang
def baru(request):
    user = request.user
    tawar_antre = None
    if request.method == "POST":
        form = BookingRuangForm(request.POST, user=user)
        if form.is_valid():
            d = form.cleaned_data
            detail = DetailBooking(
                keperluan=d["keperluan"], mata_kuliah=d.get("mata_kuliah"), pemakai_tipe=d["pemakai_tipe"],
                pemakai=d.get("pemakai", ""), antre_jika_penuh=d.get("antre", False), sesi=_label_sesi(d),
                kelas=d.get("kelas_terpilih"), kelas_tambahan=d.get("kelas_tambahan") or (),
            )
            service = BookingService()
            try:
                if d.get("pengulangan") == BookingRuangForm.BERULANG:
                    jadwal, n = service.buat_jadwal_tetap(
                        user, d["ruangan"], d["tanggal"], d["jam_mulai"], d["jam_selesai"], detail,
                        jumlah_minggu=d.get("jumlah_minggu"), ikut_semester=d.get("ikut_semester"))
                    if jadwal.status == StatusBooking.MENUNGGU:
                        messages.info(request, f"{n} pertemuan diajukan. Slot sudah ditahan, menunggu persetujuan admin.")
                    else:
                        messages.success(request, f"Jadwal tetap dibuat: {n} pertemuan setiap {jadwal.nama_hari}.")
                    return redirect("booking:riwayat")
                b = service.buat_booking(user, d["ruangan"], d["tanggal"], d["jam_mulai"], d["jam_selesai"], detail)
                if b.status == StatusBooking.ANTRE:
                    messages.info(request, f"Kamu masuk antrean nomor {b.posisi_antrean()}. "
                                           "Booking otomatis aktif kalau yang di depanmu batal.")
                else:
                    messages.success(request, f"Booking {b.resource} {b.hari} {b.jam_mulai:%H.%M} berhasil.")
                return redirect("booking:detail", pk=b.pk)
            except BookingError as e:
                if e.bisa_antre:
                    tawar_antre = e.pesan
                else:
                    form.add_error(None, e.pesan)
    else:
        awal = {"tanggal": request.GET.get("tanggal") or waktu.hari_ini().isoformat()}
        for k in ("ruangan", "jam_mulai", "jam_selesai"):
            if request.GET.get(k):
                awal[k] = request.GET[k]
        form = BookingRuangForm(initial=awal, user=user)
    return render(request, "booking/form.html", {"form": form, "tawar_antre": tawar_antre, "sesi": _data_sesi()})


@login_required
def detail(request, pk):
    b = get_object_or_404(Booking.objects.select_related("resource", "user", "mata_kuliah", "jadwal_tetap"), pk=pk)
    user = request.user
    boleh_lihat = (user.adalah_admin() or b.user_id == user.pk or user.boleh_membatalkan(b)
                   or b.resource.konkret().__class__ is Ruangan)
    if not boleh_lihat:
        raise PermissionDenied
    return render(request, "booking/detail.html", {
        "b": b, "resource": b.resource.konkret(), "boleh_batal": user.boleh_membatalkan(b) and b.bisa_dibatalkan,
        "alasan_form": AlasanForm(),
    })


@login_required
@require_POST
def batal(request, pk):
    b = get_object_or_404(Booking, pk=pk)
    try:
        BookingService().batalkan(request.user, b, request.POST.get("alasan", ""))
        messages.success(request, "Booking dibatalkan.")
    except BookingError as e:
        messages.error(request, e.pesan)
    return _kembali(request, "booking:riwayat")


@login_required
@require_POST
def batal_sisa(request, pk):
    jadwal = get_object_or_404(JadwalTetap, pk=pk)
    try:
        n = BookingService().batalkan_sisa(request.user, jadwal)
        messages.success(request, f"{n} pertemuan berikutnya dibatalkan.")
    except BookingError as e:
        messages.error(request, e.pesan)
    return _kembali(request, "booking:riwayat")


@hanya_admin
@require_POST
def hapus(request, pk):
    b = get_object_or_404(Booking, pk=pk)
    BookingService().hapus_permanen(request.user, b)
    messages.success(request, "Booking dihapus permanen.")
    return _kembali(request, "booking:riwayat")


# ----------------------------------------------------------------------
# Riwayat booking
# ----------------------------------------------------------------------
PERIODE = [
    ("akan_datang", "Akan datang"), ("minggu_ini", "Minggu ini"), ("bulan_ini", "Bulan ini"),
    ("30_hari", "30 hari terakhir"), ("rentang", "Pilih rentang"), ("semua", "Semua"),
]


def _filter_periode(qs, request):
    p = request.GET.get("periode") or "akan_datang"
    hari_ini = waktu.hari_ini()
    if p == "akan_datang":
        qs = qs.filter(tanggal__gte=hari_ini)
    elif p == "minggu_ini":
        senin = waktu.senin_dari(hari_ini)
        qs = qs.filter(tanggal__range=(senin, senin + timedelta(days=6)))
    elif p == "bulan_ini":
        qs = qs.filter(tanggal__year=hari_ini.year, tanggal__month=hari_ini.month)
    elif p == "30_hari":
        qs = qs.filter(tanggal__range=(hari_ini - timedelta(days=30), hari_ini))
    elif p == "rentang":
        try:
            if request.GET.get("dari"):
                qs = qs.filter(tanggal__gte=waktu.parse_tanggal(request.GET["dari"]))
            if request.GET.get("sampai"):
                qs = qs.filter(tanggal__lte=waktu.parse_tanggal(request.GET["sampai"]))
        except ValueError:
            pass
    return qs, p


@login_required
def riwayat(request):
    user = request.user
    qs = Booking.objects.select_related("resource", "user", "mata_kuliah", "jadwal_tetap")
    if not user.adalah_admin():
        qs = qs.filter(user=user)
    qs, periode = _filter_periode(qs, request)
    ringkas = user.role == Role.MAHASISWA  # mahasiswa hanya bisa konsultasi

    f = request.GET
    if f.get("q"):
        q = f["q"].strip()
        qs = qs.filter(Q(keperluan__icontains=q) | Q(resource__nama__icontains=q) | Q(pemakai__icontains=q)
                       | Q(user__nama__icontains=q) | Q(user__username__icontains=q))
    if f.get("status"):
        if f["status"] == "SELESAI":
            qs = qs.filter(status=StatusBooking.AKTIF, tanggal__lt=waktu.hari_ini())
        else:
            qs = qs.filter(status=f["status"])
    if f.get("jenis") and not ringkas:
        qs = qs.filter(jenis=f["jenis"])
    if f.get("ruangan") and not ringkas:
        qs = qs.filter(resource_id=f["ruangan"])

    urut = "tanggal" if periode == "akan_datang" else "-tanggal"
    page = halaman(request, qs.order_by(urut, "jam_mulai"))
    return render(request, "booking/riwayat.html", {
        "page": page, "periode": periode, "daftar_periode": PERIODE, "ringkas": ringkas,
        "status_pilihan": StatusBooking.choices + [("SELESAI", "Selesai")],
        "jenis_pilihan": JenisBooking.choices,
        "ruangan_pilihan": Ruangan.objects.all() if not ringkas else [],
    })


# ----------------------------------------------------------------------
# Jadwal tetap (admin)
# ----------------------------------------------------------------------
@hanya_admin
def jadwal_tetap(request):
    service = BookingService()
    service.tolak_kedaluwarsa()
    tab = request.GET.get("tab", "semua")
    qs = (JadwalTetap.objects.select_related("ruangan", "mata_kuliah", "kelas__prodi__jurusan", "pemohon", "semester")
          .annotate(jumlah=Count("pertemuan", filter=Q(pertemuan__status__in=StatusBooking.menempati_slot()))))
    jumlah_pengajuan = JadwalTetap.objects.filter(status=StatusBooking.MENUNGGU).count()
    if tab == "pengajuan":
        qs = qs.filter(status=StatusBooking.MENUNGGU)
    f = request.GET
    if f.get("q"):
        q = f["q"].strip()
        qs = qs.filter(Q(keperluan__icontains=q) | Q(ruangan__nama__icontains=q) | Q(mata_kuliah__nama__icontains=q)
                       | Q(mata_kuliah__kode__icontains=q) | Q(pemakai__icontains=q))
    filter_map = {
        "hari": "hari", "ruangan": "ruangan_id", "gedung": "ruangan__gedung", "prodi": "kelas__prodi_id",
        "jurusan": "kelas__prodi__jurusan_id", "angkatan": "kelas__angkatan", "kelas": "kelas_id",
        "status": "status", "semester": "semester_id",
    }
    for param, lookup in filter_map.items():
        if f.get(param) not in (None, ""):
            qs = qs.filter(**{lookup: f[param]})
    if f.get("dosen"):
        cocok = Q(pk__in=[])
        for mk_id, kelas_id in Pengampu.objects.filter(dosen_id=f["dosen"]).values_list("mata_kuliah_id", "kelas_id"):
            cocok |= Q(mata_kuliah_id=mk_id, kelas_id=kelas_id)
        qs = qs.filter(cocok)
    page = halaman(request, qs.order_by("hari", "jam_mulai", "ruangan__nama"))
    return render(request, "booking/jadwal_tetap.html", {
        "page": page, "tab": tab, "jumlah_pengajuan": jumlah_pengajuan,
        "pilihan": {
            "hari": list(enumerate(waktu.NAMA_HARI)),
            "gedung": Ruangan.objects.values_list("gedung", flat=True).distinct().order_by("gedung"),
            "ruangan": Ruangan.objects.order_by("nama"),
            "jurusan": Jurusan.objects.all(), "prodi": Prodi.objects.all(),
            "angkatan": Kelas.objects.values_list("angkatan", flat=True).distinct().order_by("-angkatan"),
            "kelas": Kelas.objects.select_related("prodi"),
            "dosen": User.objects.filter(role=Role.DOSEN, is_active=True),
            "status": StatusBooking.choices, "semester": Semester.objects.all(),
        },
        "alasan_form": AlasanForm(),
    })


@hanya_admin
@require_POST
def jadwal_setujui(request, pk):
    try:
        BookingService().setujui(request.user, get_object_or_404(JadwalTetap, pk=pk))
        messages.success(request, "Pengajuan disetujui. Semua pertemuan sekarang aktif.")
    except BookingError as e:
        messages.error(request, e.pesan)
    return _kembali(request, "booking:jadwal_tetap")


@hanya_admin
@require_POST
def jadwal_tolak(request, pk):
    try:
        BookingService().tolak(request.user, get_object_or_404(JadwalTetap, pk=pk), request.POST.get("alasan", ""))
        messages.success(request, "Pengajuan ditolak.")
    except BookingError as e:
        messages.error(request, e.pesan)
    return _kembali(request, "booking:jadwal_tetap")


@hanya_admin
@require_POST
def jadwal_hapus(request, pk):
    BookingService().hapus_jadwal_permanen(request.user, get_object_or_404(JadwalTetap, pk=pk))
    messages.success(request, "Jadwal tetap dan semua pertemuannya dihapus permanen.")
    return _kembali(request, "booking:jadwal_tetap")


# ----------------------------------------------------------------------
# Konsultasi: mahasiswa & korti mengambil slot, dosen mengelola slot
# ----------------------------------------------------------------------
@perlu(lambda u: u.boleh_booking_konsultasi())
def konsultasi(request):
    user = request.user
    qs = (SlotKonsultasi.objects.filter(tanggal__gte=waktu.hari_ini())
          .select_related("dosen", "mata_kuliah")
          .annotate(terisi=Count("booking", filter=Q(booking__status__in=StatusBooking.menempati_slot())),
                    antre=Count("booking", filter=Q(booking__status=StatusBooking.ANTRE))))
    hanya_pengampu = request.GET.get("semua") != "1"
    if hanya_pengampu and user.kelas_id:
        qs = qs.filter(dosen__mengampu__kelas_id=user.kelas_id).distinct()
    if request.GET.get("q"):
        q = request.GET["q"]
        qs = qs.filter(Q(dosen__nama__icontains=q) | Q(mata_kuliah__nama__icontains=q) | Q(lokasi__icontains=q))
    milik = set(Booking.objects.filter(user=user, status__in=StatusBooking.masih_berjalan(),
                                       resource__slotkonsultasi__isnull=False).values_list("resource_id", flat=True))
    slots = list(qs.order_by("tanggal", "jam_mulai")[:100])
    for s in slots:
        s.sudah_ambil = s.pk in milik
        s.penuh = s.terisi >= s.kuota
        s.butuh_kode = not s.diampu_untuk(user.kelas)
        s.lewat = waktu.sudah_lewat(s.tanggal, s.jam_mulai)
    return render(request, "booking/konsultasi.html", {"slots": slots, "hanya_pengampu": hanya_pengampu})


@perlu(lambda u: u.boleh_booking_konsultasi())
@require_POST
def ambil_slot(request, pk):
    slot = get_object_or_404(SlotKonsultasi, pk=pk)
    try:
        b = BookingService().ambil_konsultasi(request.user, slot, request.POST.get("kode_akses", ""),
                                              antre=request.POST.get("antre") == "1",
                                              keperluan=request.POST.get("keperluan", "").strip())
        if b.status == StatusBooking.ANTRE:
            messages.info(request, f"Kuota penuh. Kamu antrean nomor {b.posisi_antrean()}.")
        else:
            messages.success(request, "Slot konsultasi berhasil diambil.")
    except BookingError as e:
        if e.bisa_antre:
            messages.warning(request, e.pesan + " Tekan 'Antre' untuk masuk daftar tunggu.")
        else:
            messages.error(request, e.pesan)
    return redirect(reverse("booking:konsultasi") + ("?semua=1" if request.POST.get("semua") else ""))


@perlu(lambda u: u.role == Role.DOSEN)
def slot_saya(request):
    dosen = request.user
    form = SlotKonsultasiForm(request.POST or None, dosen=dosen)
    if request.method == "POST" and form.is_valid():
        slot = form.save(commit=False)
        slot.dosen = dosen
        slot.nama = f"Konsultasi {dosen.nama}"
        slot.save()
        messages.success(request, "Slot konsultasi dibuka.")
        return redirect("booking:slot_saya")
    lama = request.GET.get("lama") == "1"
    qs = SlotKonsultasi.objects.filter(dosen=dosen).select_related("mata_kuliah").annotate(
        terisi=Count("booking", filter=Q(booking__status__in=StatusBooking.menempati_slot())),
        antre=Count("booking", filter=Q(booking__status=StatusBooking.ANTRE)))
    qs = qs.filter(tanggal__lt=waktu.hari_ini()).order_by("-tanggal") if lama else \
        qs.filter(tanggal__gte=waktu.hari_ini()).order_by("tanggal", "jam_mulai")
    return render(request, "booking/slot_saya.html", {"form": form, "slots": qs[:100], "lama": lama})


@perlu(lambda u: u.role == Role.DOSEN)
def slot_detail(request, pk):
    slot = get_object_or_404(SlotKonsultasi, pk=pk, dosen=request.user)
    peserta = (Booking.objects.filter(resource=slot).select_related("user__kelas__prodi")
               .order_by("dibuat_pada", "id"))
    return render(request, "booking/slot_detail.html", {"slot": slot, "peserta": peserta})


@perlu(lambda u: u.role == Role.DOSEN)
@require_POST
def slot_hapus(request, pk):
    slot = get_object_or_404(SlotKonsultasi, pk=pk, dosen=request.user)
    slot.delete()
    messages.success(request, "Slot konsultasi dihapus.")
    return redirect("booking:slot_saya")
