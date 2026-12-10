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
from .importer import Importer, baca_teks, ekspor_csv, ekspor_zip, file_dari_zip

KUNCI_SESI = "impor_tertunda"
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
    qs = e.saring(e.queryset(), request.GET)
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
def _baca_unggahan(request, slug):
    berkas = request.FILES.getlist("berkas")
    if not berkas:
        raise ValueError("Pilih file CSV atau ZIP dulu.")
    file_teks = {}
    for f in berkas:
        if f.size > BATAS_SESI:
            raise ValueError(f"{f.name} terlalu besar (maks 3 MB).")
        data = f.read()
        nama = f.name.lower().rsplit("/", 1)[-1]
        if nama.endswith(".zip"):
            file_teks.update(file_dari_zip(data))
        elif nama.endswith(".csv"):
            if slug != "paket":
                nama = _entitas(slug).format_csv.nama_file  # tab tertentu: nama file bebas
            elif nama not in FORMAT_PER_FILE:
                raise ValueError(f"Nama file '{f.name}' tidak dikenali.")
            file_teks[nama] = baca_teks(data)
        else:
            raise ValueError(f"{f.name}: hanya file .csv atau .zip.")
    return file_teks


@hanya_admin
def impor(request, slug):
    if slug == "paket":
        judul = "Paket data (beberapa file)"
    elif slug == "jadwal":
        judul = "Jadwal tetap (jadwal.csv)"
    else:
        judul = _entitas(slug).judul
    hasil = None
    if request.method == "POST" and request.POST.get("langkah") == "pratinjau":
        try:
            if slug == "jadwal":
                f = request.FILES.get("berkas")
                if not f:
                    raise ValueError("Pilih file jadwal.csv dulu.")
                file_teks = {"jadwal.csv": baca_teks(f.read())}
            else:
                file_teks = _baca_unggahan(request, slug)
            hasil = Importer(request.user, dry_run=True).jalankan(file_teks)
            if not hasil.error:
                request.session[KUNCI_SESI] = {"slug": slug, "file": file_teks}
        except ValueError as err:
            messages.error(request, str(err))
    elif request.method == "POST" and request.POST.get("langkah") == "simpan":
        tertunda = request.session.pop(KUNCI_SESI, None)
        if not tertunda or tertunda["slug"] != slug:
            messages.error(request, "Data pratinjau sudah kedaluwarsa. Unggah ulang filenya.")
            return redirect("master:impor", slug=slug)
        file_teks = tertunda["file"]
        hasil = Importer(request.user, dry_run=False).jalankan(file_teks)
        if hasil.disimpan:
            messages.success(request, f"Impor selesai: {hasil.total_perubahan} perubahan tersimpan.")
            if slug == "jadwal":
                return redirect("booking:jadwal_tetap")
            return redirect("master:index" if slug == "paket" else "master:daftar", **({} if slug == "paket" else {"slug": slug}))
    fmt = None if slug in ("paket",) else (FORMAT_PER_FILE["jadwal.csv"] if slug == "jadwal" else _entitas(slug).format_csv)
    return render(request, "master/impor.html", {"slug": slug, "judul": judul, "hasil": hasil, "fmt": fmt,
                                                 "semua_format": SEMUA_FORMAT})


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
