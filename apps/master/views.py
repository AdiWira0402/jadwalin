from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.akademik.models import Kelas
from apps.akun.models import LogAktivitas
from apps.core.akses import hanya_admin
from apps.core.paginasi import halaman

from .csv_formats import FORMAT_PER_FILE, SEMUA_FORMAT
from .entitas import ENTITAS, SEMUA_ENTITAS
from .importer import (Importer, baca_teks, baris_gagal_csv, batalkan_impor, ekspor_csv, ekspor_zip,
                       file_dari_excel, file_dari_zip, kenali_format, template_csv)
from .models import RiwayatImpor

KUNCI_SESI = "impor_tertunda"
KUNCI_GAGAL = "impor_gagal"
BATAS_SESI = 3 * 1024 * 1024


def _entitas(slug):
    e = ENTITAS.get(slug)
    if not e:
        raise Http404
    return e


@hanya_admin
def index(request):
    kartu = [{"e": e, "jumlah": e.model.objects.count()} for e in SEMUA_ENTITAS]
    from apps.akun.models import PermintaanReset

    return render(request, "master/index.html", {"kartu": kartu, "semua_format": SEMUA_FORMAT,
                                                 "jumlah_reset": PermintaanReset.objects.filter(status="BARU").count(),
                                                 "log": LogAktivitas.objects.select_related("user")[:15]})


@hanya_admin
def daftar(request, slug):
    e = _entitas(slug)
    qs = e.urutkan(e.saring(e.queryset(), request.GET), request.GET.get("urut"))
    page = halaman(request, qs, 50)
    baris = [{"obj": o, "sel": [(k.label, k.ambil(o), k.kecil) for k in e.kolom]} for o in page]
    pro = request.user.mode_profesional
    obj_ubah = form_pro = None
    if pro:
        # Mode profesional: form tambah/ubah langsung di bawah tabel, seperti Jadwalin v4.
        if request.GET.get("ubah", "").isdigit():
            obj_ubah = e.model.objects.filter(pk=request.GET["ubah"]).first()
        form_pro = e.form_class(obj_ubah)(instance=obj_ubah)
    params = request.GET.copy()
    params.pop("ubah", None)
    return render(request, "master/daftar.html", {
        "pro": pro, "obj_ubah": obj_ubah, "form_pro": form_pro, "semua_entitas": SEMUA_ENTITAS,
        "query_tanpa_ubah": params.urlencode(),
        "e": e, "page": page, "baris": baris, "filter": e.filter_aktif(request.GET), "q": request.GET.get("q", ""),
        "aksi": e.aksi_massal(), "fmt": e.format_csv, "total": qs.count(),
        "kelas_pilihan": Kelas.objects.select_related("prodi") if slug == "users" else [],
        "pakai_rentang": slug == "tanggal-libur",
        "pilihan_urut": [(k, label) for k, label, _ in e.pilihan_urut], "urut": request.GET.get("urut", ""),
    })


@hanya_admin
def ubah(request, slug, pk=None):
    e = _entitas(slug)
    obj = get_object_or_404(e.model, pk=pk) if pk else None
    Form = e.form_class(obj)
    form = Form(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        disimpan = form.save()
        LogAktivitas.catat(request.user, f"{'ubah' if pk else 'tambah'}_{slug}", str(disimpan))
        messages.success(request, f"{e.judul} '{disimpan}' tersimpan.")
        kembali = request.POST.get("kembali", "")
        url = redirect("master:daftar", slug=slug).url
        return redirect(f"{url}?{kembali}" if kembali else url)
    return render(request, "master/form.html", {"e": e, "form": form, "obj": obj})


@hanya_admin
@require_POST
def hapus(request, slug, pk):
    e = _entitas(slug)
    obj = get_object_or_404(e.model, pk=pk)
    try:
        teks = str(obj)
        status = e.hapus(obj)
        LogAktivitas.catat(request.user, f"hapus_{slug}", teks)
        messages.success(request, f"'{teks}' {status}.")
    except ValueError as err:
        messages.error(request, str(err))
    return redirect("master:daftar", slug=slug)


@hanya_admin
@require_POST
def aksi_massal(request, slug):
    e = _entitas(slug)
    ids = request.POST.getlist("id")
    aksi = request.POST.get("aksi")
    if not ids:
        messages.warning(request, "Pilih minimal satu baris dulu.")
    else:
        qs = e.model.objects.filter(pk__in=ids)
        data = {"kelas_tujuan": request.POST.get("kelas_tujuan"), "_user_id": request.user.pk}
        try:
            teks, gagal = e.jalankan_aksi(aksi, qs, data)
            LogAktivitas.catat(request.user, f"massal_{aksi}_{slug}", f"{len(ids)} baris: {teks}")
            messages.success(request, teks + ".")
            for g in gagal[:5]:
                messages.error(request, g)
        except ValueError as err:
            messages.error(request, str(err))
    kembali = request.POST.get("kembali", "")
    return redirect(request.path.replace("aksi/", "") + (f"?{kembali}" if kembali else ""))


# ----------------------------------------------------------------------
# Impor: unggah -> pratinjau (tidak disimpan) -> konfirmasi -> simpan
# ----------------------------------------------------------------------
def _fmt_slug(slug):
    """Format CSV untuk tab impor tertentu (None = paket, bebas jenis apa saja)."""
    if slug == "paket":
        return None
    if slug == "jadwal":
        return FORMAT_PER_FILE["jadwal.csv"]
    return _entitas(slug).format_csv


def _baca_unggahan(request, slug):
    """Semua file unggahan -> {nama: isi CSV}. Boleh .csv/.txt, .xlsx, atau .zip; nama file bebas."""
    berkas = request.FILES.getlist("berkas")
    if not berkas:
        raise ValueError("Pilih file dulu (CSV, Excel .xlsx, atau .zip).")
    fmt_tab = _fmt_slug(slug)
    file_teks = {}
    for f in berkas:
        if f.size > BATAS_SESI:
            raise ValueError(f"{f.name} terlalu besar (maks 3 MB). Saran: pecah jadi beberapa file.")
        data = f.read()
        nama = f.name.rsplit("/", 1)[-1]
        kecil = nama.lower()
        if kecil.endswith(".zip"):
            isi = file_dari_zip(data)
        elif kecil.endswith((".xlsx", ".xlsm")):
            try:
                isi = file_dari_excel(data, nama.rsplit(".", 1)[0])
            except Exception:  # noqa: BLE001 - file rusak / bukan Excel
                raise ValueError(f"{nama}: file Excel tidak bisa dibuka. Saran: simpan ulang sebagai .xlsx atau CSV.")
        elif kecil.endswith((".csv", ".txt")):
            isi = {nama: baca_teks(data)}
        else:
            raise ValueError(f"{nama}: jenis file tidak didukung. Pakai .csv, .xlsx, atau .zip. "
                             f"Data mentah (PDF, foto, teks bebas) bisa lewat Asisten AI.")
        for n, teks in isi.items():
            # Di tab tertentu (mis. Ruangan), file yang jenisnya tidak bisa ditebak dianggap jenis tab itu.
            if fmt_tab and kenali_format(n, teks) is None:
                n = fmt_tab.nama_file if fmt_tab.nama_file not in file_teks else f"{len(file_teks)}-{fmt_tab.nama_file}"
            file_teks[n] = teks
    if not file_teks:
        raise ValueError("Tidak ada data CSV di dalam file yang diunggah.")
    return file_teks


def _judul_impor(slug):
    if slug == "paket":
        return "Paket data (beberapa file)"
    if slug == "jadwal":
        return "Jadwal tetap"
    return _entitas(slug).judul


def _gagal_ke_sesi(request, hasil):
    request.session[KUNCI_GAGAL] = [
        {"nama_file": g.nama_file, "baris": g.baris, "data": g.data, "pesan": g.pesan, "saran": g.saran}
        for g in hasil.gagal[:2000]]


@hanya_admin
def impor(request, slug):
    judul = _judul_impor(slug)
    hasil = None
    langkah = request.POST.get("langkah") if request.method == "POST" else None
    if langkah == "pratinjau":
        try:
            file_teks = _baca_unggahan(request, slug)
            hasil = Importer(request.user, dry_run=True, sebagian=True).jalankan(file_teks)
            _gagal_ke_sesi(request, hasil)
            if hasil.jumlah_valid:
                request.session[KUNCI_SESI] = {"slug": slug, "file": file_teks}
        except ValueError as err:
            messages.error(request, str(err))
    elif langkah == "simpan":
        tertunda = request.session.pop(KUNCI_SESI, None)
        if not tertunda or tertunda["slug"] != slug:
            messages.error(request, "Data pratinjau sudah kedaluwarsa. Unggah ulang filenya.")
            return redirect("master:impor", slug=slug)
        sebagian = request.POST.get("mode") == "valid"
        hasil = Importer(request.user, dry_run=False, sebagian=sebagian).jalankan(tertunda["file"])
        _gagal_ke_sesi(request, hasil)
        if hasil.disimpan:
            messages.success(request, f"Impor selesai: {hasil.total_perubahan} perubahan tersimpan. "
                                      f"Kalau keliru, bisa dibatalkan di Riwayat impor.")
            if not hasil.gagal:
                if slug == "jadwal":
                    return redirect("booking:jadwal_tetap")
                if slug == "paket":
                    return redirect("master:index")
                return redirect("master:daftar", slug=slug)
    return render(request, "master/impor.html", {"slug": slug, "judul": judul, "hasil": hasil, "fmt": _fmt_slug(slug),
                                                 "semua_format": SEMUA_FORMAT})


@hanya_admin
def unduh_template(request, nama):
    fmt = FORMAT_PER_FILE.get(nama)
    if not fmt:
        raise Http404
    resp = HttpResponse(template_csv(fmt), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="contoh_{fmt.nama_file}"'
    return resp


@hanya_admin
def unduh_gagal(request):
    gagal = request.session.get(KUNCI_GAGAL) or []
    if not gagal:
        messages.info(request, "Tidak ada baris gagal untuk diunduh.")
        return redirect("master:index")
    resp = HttpResponse(baris_gagal_csv(gagal), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="baris_gagal.csv"'
    return resp


@hanya_admin
def riwayat_impor(request):
    page = halaman(request, RiwayatImpor.objects.select_related("user"), 30)
    return render(request, "master/riwayat_impor.html", {"page": page})


@hanya_admin
@require_POST
def batalkan(request, pk):
    r = get_object_or_404(RiwayatImpor, pk=pk)
    try:
        for p in batalkan_impor(r, request.user):
            messages.warning(request, p)
        messages.success(request, "Impor dibatalkan. Data dikembalikan seperti sebelum impor.")
    except ValueError as err:
        messages.error(request, str(err))
    return redirect("master:riwayat_impor")


@hanya_admin
def ekspor(request, slug):
    if slug == "paket":
        data = ekspor_zip(request.user)
        resp = HttpResponse(data, content_type="application/zip")
        nama = f"jadwalin-data-{timezone.localdate():%Y%m%d}.zip"
    else:
        fmt = FORMAT_PER_FILE["jadwal.csv"] if slug == "jadwal" else _entitas(slug).format_csv
        resp = HttpResponse(ekspor_csv(fmt, request.user), content_type="text/csv; charset=utf-8")
        nama = fmt.nama_file
    resp["Content-Disposition"] = f'attachment; filename="{nama}"'
    LogAktivitas.catat(request.user, "ekspor", nama)
    return resp
