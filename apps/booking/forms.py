from django import forms

from apps.akademik.models import JamKuliah, Kelas, MataKuliah
from apps.akun.models import PemakaiTipe
from apps.core import waktu

from .models import Ruangan, SlotKonsultasi


class TanggalInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kw):
        super().__init__(format="%Y-%m-%d", attrs={"data-hari": "1", **kw.get("attrs", {})})


class JamInput(forms.TimeInput):
    input_type = "time"

    def __init__(self, **kw):
        super().__init__(format="%H:%M", attrs={"step": 300, **kw.get("attrs", {})})


def pilihan_sesi(kosong="Pilih sesi (opsional)"):
    return [("", kosong)] + [
        (j.kode, f"{j.kode}  {j.jam_mulai:%H.%M}-{j.jam_selesai:%H.%M}") for j in JamKuliah.objects.all()
    ]


class RentangWaktuMixin:
    """Dipakai form yang punya tanggal + jam mulai/selesai."""

    def clean(self):
        data = super().clean()
        mulai, selesai = data.get("jam_mulai"), data.get("jam_selesai")
        if mulai and selesai and selesai <= mulai:
            self.add_error("jam_selesai", "Jam selesai harus setelah jam mulai.")
        return data


class CariRuangForm(RentangWaktuMixin, forms.Form):
    tanggal = forms.DateField(widget=TanggalInput())
    sesi = forms.ChoiceField(required=False, label="Sesi mulai")
    sesi_selesai = forms.ChoiceField(required=False, label="Sesi selesai")
    jam_mulai = forms.TimeField(widget=JamInput())
    jam_selesai = forms.TimeField(widget=JamInput())
    kapasitas = forms.IntegerField(min_value=0, required=False, label="Kapasitas minimal")
    gedung = forms.ChoiceField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        gedung = Ruangan.objects.filter(aktif=True).values_list("gedung", flat=True).distinct().order_by("gedung")
        self.fields["gedung"].choices = [("", "Semua gedung")] + [(g, g) for g in gedung]
        self.fields["sesi"].choices = pilihan_sesi("Opsional")
        self.fields["sesi_selesai"].choices = pilihan_sesi("Opsional")


class BookingRuangForm(RentangWaktuMixin, forms.Form):
    SEKALI, BERULANG = "SEKALI", "BERULANG"

    ruangan = forms.ModelChoiceField(queryset=Ruangan.objects.none(), empty_label="Pilih ruangan")
    tanggal = forms.DateField(widget=TanggalInput())
    jam_mulai = forms.TimeField(label="Mulai", widget=JamInput())
    jam_selesai = forms.TimeField(label="Selesai", widget=JamInput())
    sesi = forms.ChoiceField(required=False, label="Sesi mulai")
    sesi_selesai = forms.ChoiceField(required=False, label="Sesi selesai")
    keperluan = forms.CharField(max_length=200, widget=forms.TextInput(
        attrs={"placeholder": "Contoh: Kuliah pengganti, rapat himpunan"}))
    mata_kuliah = forms.ModelChoiceField(queryset=MataKuliah.objects.all(), required=False,
                                         empty_label="Tidak terkait mata kuliah", label="Mata kuliah (opsional)")
    pemakai_tipe = forms.ChoiceField(choices=PemakaiTipe.choices, label="Dipakai oleh",
                                     widget=forms.RadioSelect)
    pemakai_kelas = forms.ModelChoiceField(queryset=Kelas.objects.select_related("prodi"), required=False,
                                           empty_label="Pilih kelas", label="Kelas")
    pemakai_nama = forms.CharField(max_length=100, required=False, label="Nama organisasi / keterangan",
                                   widget=forms.TextInput(attrs={"placeholder": "Contoh: HMJ TI, Umum"}))
    pengulangan = forms.ChoiceField(choices=[(SEKALI, "Sekali saja"), (BERULANG, "Ulangi tiap minggu")],
                                    initial=SEKALI, widget=forms.RadioSelect, label="Pengulangan")
    jumlah_minggu = forms.IntegerField(min_value=1, max_value=24, required=False, initial=16)
    ikut_semester = forms.BooleanField(required=False, label="Ikuti sampai akhir semester aktif")
    antre = forms.BooleanField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["ruangan"].queryset = Ruangan.objects.filter(aktif=True).order_by("gedung", "nama")
        self.fields["ruangan"].label_from_instance = lambda r: f"{r.nama} · {r.gedung} · {r.kapasitas} org"
        self.fields["sesi"].choices = pilihan_sesi("Opsional")
        self.fields["sesi_selesai"].choices = pilihan_sesi("Opsional")
        self.fields["pemakai_kelas"].label_from_instance = lambda k: f"{k.nama_tampil} ({k.kode})"
        tipe, nama = user.pemakai_default()
        self.fields["pemakai_tipe"].initial = tipe
        if tipe == PemakaiTipe.KELAS and user.kelas_id:
            self.fields["pemakai_kelas"].initial = user.kelas_id
        elif nama:
            self.fields["pemakai_nama"].initial = nama
        if tipe == PemakaiTipe.ORGANISASI:
            # Organisasi selalu memakai nama sendiri
            self.fields["pemakai_tipe"].choices = [(PemakaiTipe.ORGANISASI, "Organisasi")]
            self.fields["pemakai_nama"].disabled = True
        if not user.boleh_buat_jadwal_tetap():
            del self.fields["pengulangan"], self.fields["jumlah_minggu"], self.fields["ikut_semester"]

    @property
    def bisa_berulang(self):
        return "pengulangan" in self.fields

    def clean(self):
        data = super().clean()
        tipe = data.get("pemakai_tipe")
        if tipe == PemakaiTipe.KELAS:
            if not data.get("pemakai_kelas"):
                self.add_error("pemakai_kelas", "Pilih kelas yang memakai ruangan.")
            else:
                data["pemakai"] = data["pemakai_kelas"].kode
        else:
            data["pemakai"] = (data.get("pemakai_nama") or "").strip()
            if tipe == PemakaiTipe.ORGANISASI and not data["pemakai"]:
                self.add_error("pemakai_nama", "Isi nama organisasi.")
        if data.get("pengulangan") == self.BERULANG and not data.get("ikut_semester") and not data.get("jumlah_minggu"):
            self.add_error("jumlah_minggu", "Isi jumlah minggu atau centang ikuti semester.")
        return data

    @property
    def hari(self):
        t = self["tanggal"].value()
        try:
            return waktu.hari_dari(waktu.parse_tanggal(str(t))) if t else ""
        except ValueError:
            return ""


class SlotKonsultasiForm(RentangWaktuMixin, forms.ModelForm):
    class Meta:
        model = SlotKonsultasi
        fields = ["tanggal", "jam_mulai", "jam_selesai", "mata_kuliah", "kuota", "lokasi", "kode_akses"]
        widgets = {"tanggal": TanggalInput(), "jam_mulai": JamInput(), "jam_selesai": JamInput()}
        labels = {"kode_akses": "Kode akses (opsional)", "mata_kuliah": "Mata kuliah (opsional)"}

    def __init__(self, *args, dosen=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mata_kuliah"].queryset = MataKuliah.objects.filter(pengampu__dosen=dosen).distinct()
        self.fields["mata_kuliah"].empty_label = "Semua kelas yang saya ampu"
        self.fields["kuota"].widget.attrs.update(min=1, max=50)

    def clean(self):
        data = super().clean()
        t, m = data.get("tanggal"), data.get("jam_mulai")
        if t and m and waktu.sudah_lewat(t, m):
            raise forms.ValidationError("Waktu slot sudah lewat.")
        k = data.get("kuota")
        if k is not None and not 1 <= k <= 50:
            self.add_error("kuota", "Kuota 1 sampai 50.")
        return data


class AlasanForm(forms.Form):
    alasan = forms.CharField(max_length=200, min_length=3)
