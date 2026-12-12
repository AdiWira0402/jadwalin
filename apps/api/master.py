"""API Data Master untuk admin di aplikasi HP: daftar, cari, tambah, ubah, hapus.

Form-nya memakai Django form yang sama dengan versi web (apps/master/entitas.py), lalu
diubah menjadi daftar field JSON supaya aplikasi bisa menggambar form secara otomatis.
Impor data dilakukan lewat Asisten AI (kirim file / foto), bukan lewat API ini.
"""
from django import forms
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.akun.models import LogAktivitas
from apps.master.entitas import ENTITAS, SEMUA_ENTITAS

from .views import IZIN, KhususAdmin

PER_HALAMAN = 30


def _tipe(field):
    w = field.widget
    if isinstance(field, forms.BooleanField):
        return "bool"
    if isinstance(field, (forms.ChoiceField, forms.ModelChoiceField)) and not isinstance(
            field, (forms.MultipleChoiceField, forms.ModelMultipleChoiceField)):
        return "pilih"
    if isinstance(w, forms.PasswordInput):
        return "password"
    if isinstance(field, (forms.IntegerField, forms.DecimalField, forms.FloatField)):
        return "angka"
    if isinstance(field, forms.DateField):
        return "tanggal"
    if isinstance(field, forms.TimeField):
        return "jam"
    if isinstance(w, forms.Textarea):
        return "panjang"
    return "teks"


def _nilai(bf):
    v = bf.value()
    if v is None:
        return ""
    if isinstance(v, bool):
        return v
    if hasattr(v, "isoformat"):
        return v.strftime("%H:%M") if hasattr(v, "hour") and not hasattr(v, "year") else v.isoformat()
    return str(v)


def _form_json(form):
    hasil = []
    for bf in form:
        f = bf.field
        if f.disabled or isinstance(f.widget, forms.HiddenInput) or isinstance(
                f, (forms.MultipleChoiceField, forms.ModelMultipleChoiceField)):
            continue
        item = {"nama": bf.name, "label": str(bf.label), "tipe": _tipe(f), "wajib": f.required,
                "nilai": _nilai(bf), "bantuan": str(f.help_text or "")}
        if item["tipe"] == "pilih":
            item["pilihan"] = [[str(k), str(v)] for k, v in f.choices]
        hasil.append(item)
    return hasil


def _data_form(form_class, body):
    """JSON dari aplikasi -> data form. Boolean false = field tidak dikirim (seperti checkbox HTML)."""
    data = {}
    for k, v in (body or {}).items():
        if v is True:
            data[k] = "on"
        elif v is False or v is None:
            continue
        else:
            data[k] = str(v)
    return data


@api_view(["GET"])
@permission_classes(IZIN + [KhususAdmin])
def daftar_entitas(request):
    return Response([{"slug": e.slug, "judul": e.judul, "jumlah": e.model.objects.count(),
                      "keterangan": e.keterangan} for e in SEMUA_ENTITAS])


@api_view(["GET"])
@permission_classes(IZIN + [KhususAdmin])
def daftar(request, slug):
    e = ENTITAS.get(slug)
    if not e:
        return Response({"detail": "Data tidak dikenal."}, status=404)
    qs = e.urutkan(e.saring(e.queryset(), request.query_params), request.query_params.get("urut"))
    try:
        hal = max(1, int(request.query_params.get("halaman") or 1))
    except ValueError:
        hal = 1
    total = qs.count()
    potong = qs[(hal - 1) * PER_HALAMAN: hal * PER_HALAMAN]
    data = []
    for o in potong:
        kolom = [(k.label, k.ambil(o)) for k in e.kolom]
        data.append({"id": o.pk, "judul": str(kolom[0][1]) if kolom else str(o),
                     "keterangan": " · ".join(str(v) for _, v in kolom[1:] if v not in (None, "", "-"))})
    saringan = None
    if hal == 1:   # pilihan filter & urutan cukup dikirim di halaman pertama
        saringan = {"filter": [{"param": f["param"], "label": f["label"],
                                "pilihan": [[str(v), str(t)] for v, t in f["pilihan"]]} for f in e.filter_aktif({})],
                    "urut": [[k, label] for k, label, _ in e.pilihan_urut]}
    return Response({"judul": e.judul, "total": total, "halaman": hal,
                     "ada_lagi": hal * PER_HALAMAN < total, "data": data, "saringan": saringan})


@api_view(["GET", "POST", "DELETE"])
@permission_classes(IZIN + [KhususAdmin])
def ubah(request, slug, pk=None):
    e = ENTITAS.get(slug)
    if not e:
        return Response({"detail": "Data tidak dikenal."}, status=404)
    obj = get_object_or_404(e.model, pk=pk) if pk else None
    Form = e.form_class(obj)
    if request.method == "DELETE":
        if obj is None:
            return Response({"detail": "Pilih data yang mau dihapus."}, status=400)
        teks = str(obj)
        try:
            status = e.hapus(obj)
        except ValueError as err:
            return Response({"detail": str(err)}, status=400)
        LogAktivitas.catat(request.user, f"hapus_{slug}", teks)
        return Response({"pesan": f"'{teks}' {status}."})
    if request.method == "POST":
        form = Form(_data_form(Form, request.data), instance=obj)
        if form.is_valid():
            disimpan = form.save()
            LogAktivitas.catat(request.user, f"{'ubah' if obj else 'tambah'}_{slug}", str(disimpan))
            return Response({"id": disimpan.pk, "pesan": f"{e.judul} '{disimpan}' tersimpan."})
        galat = {k: [str(m) for m in v] for k, v in form.errors.items()}
        ringkas = " ".join(m for v in galat.values() for m in v)
        return Response({"detail": ringkas or "Periksa lagi isian.", "galat": galat}, status=400)
    form = Form(instance=obj)
    return Response({"judul": f"{'Ubah' if obj else 'Tambah'} {e.judul}", "id": pk,
                     "nama": str(obj) if obj else "", "field": _form_json(form)})
