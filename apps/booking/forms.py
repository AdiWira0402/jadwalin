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


class PilihRuanganSelect(forms.Select):
    """<option> diberi data-gedung supaya daftar ruangan bisa disaring per gedung di browser."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opsi = super().create_option(name, value, label, selected, index, subindex, attrs)
        obj = getattr(value, "instance", None)
        if obj is not None:
            opsi["attrs"]["data-gedung"] = obj.gedung
        return opsi


class CariRuangForm(forms.Form):
    """Satu form Cari Ruang (v1.2).

    - Jam mulai diisi  -> ruangan yang kosong mulai jam itu selama durasi (dulu tab "Pilih Waktu").
    - Jam mulai kosong -> semua waktu kosong >= durasi (dulu tab "Pilih Ruangan").
    Rentang tanggal, gedung, ruangan, dan kapasitas semuanya opsional untuk mempersempit hasil.
    """
    DURASI = [(30, "30 menit"), (60, "1 jam"), (90, "1,5 jam"), (120, "2 jam"), (150, "2,5 jam"),
              (180, "3 jam"), (240, "4 jam")]
    URUT = [("awal", "Paling cepat"), ("lama", "Kosong paling lama"), ("ruang", "Per ruangan")]

    tanggal = forms.DateField(widget=TanggalInput(), label="Tanggal")
    sampai = forms.DateField(required=False, widget=TanggalInput(), label="Sampai tanggal (opsional)")
    jam_mulai = forms.TimeField(required=False, widget=JamInput(), label="Jam mulai (opsional)")
    # IntegerField (bukan ChoiceField) supaya durasi hasil pilihan sesi, mis. A-C = 170 menit, tetap diterima.
    durasi = forms.IntegerField(min_value=10, max_value=900, initial=120, label="Durasi pemakaian",
                                widget=forms.Select(choices=DURASI))
    # Opsional: pakai sesi kuliah. Sesi mulai mengisi jam mulai, sesi selesai menentukan durasi.
    sesi = forms.ChoiceField(required=False, label="Sesi mulai (opsional)")
    sesi_selesai = forms.ChoiceField(required=False, label="Sesi selesai (opsional)")
    gedung = forms.ChoiceField(required=False, label="Gedung")
    ruangan = forms.ModelChoiceField(queryset=Ruangan.objects.filter(aktif=True), required=False,
                                     empty_label="Semua ruangan", label="Ruangan", widget=PilihRuanganSelect)
    kapasitas = forms.IntegerField(min_value=0, required=False, label="Kapasitas minimal")
    urut = forms.ChoiceField(choices=URUT, initial="awal", required=False, label="Urutkan")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        gedung = Ruangan.objects.filter(aktif=True).values_list("gedung", flat=True).distinct().order_by("gedung")
        self.fields["gedung"].choices = [("", "Semua gedung")] + [(g, g) for g in gedung]
        self.fields["sesi"].choices = pilihan_sesi("Tidak pakai sesi")
        self.fields["sesi_selesai"].choices = pilihan_sesi("Sama dengan sesi mulai")

    def clean(self):
        d = super().clean()
        if d.get("sesi"):
            rentang = JamKuliah.rentang_sesi(f"{d['sesi']}-{d.get('sesi_selesai') or d['sesi']}")
            if not rentang:
                self.add_error("sesi_selesai", "Sesi selesai harus sama atau setelah sesi mulai.")
            else:
                mulai, selesai = rentang
                d["jam_mulai"] = mulai
                d["durasi"] = (selesai.hour * 60 + selesai.minute) - (mulai.hour * 60 + mulai.minute)
        dari, sampai = d.get("tanggal"), d.get("sampai")
        if dari and sampai:
            if sampai < dari:
                self.add_error("sampai", "Tanggal akhir harus setelah tanggal awal.")
            elif (sampai - dari).days > 30:
                self.add_error("sampai", "Rentang maksimal 31 hari.")
        return d

    def ruangan_qs(self):
        d = self.cleaned_data
        qs = Ruangan.objects.filter(aktif=True, kapasitas__gte=d.get("kapasitas") or 0)
        if d.get("ruangan"):
            return qs.filter(pk=d["ruangan"].pk)
        if d.get("gedung"):
            qs = qs.filter(gedung=d["gedung"])
        return qs

    def cari(self):
        from .services import BookingService

        d = self.cleaned_data
        return BookingService().waktu_kosong_ruangan(
            self.ruangan_qs(), d["tanggal"], d.get("sampai") or d["tanggal"], d["durasi"],
            urut=d.get("urut") or "awal", jam_mulai=d.get("jam_mulai"))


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
    KELASKU, GABUNGAN, LAIN = "KELASKU", "GABUNGAN", "LAIN"
    pilihan_kelas = forms.ChoiceField(required=False, widget=forms.RadioSelect, label="Kelas yang memakai")
    pemakai_kelas = forms.ModelChoiceField(queryset=Kelas.objects.select_related("prodi"), required=False,
                                           empty_label="Pilih kelas", label="Kelas")
    kelas_gabungan = forms.ModelMultipleChoiceField(queryset=Kelas.objects.select_related("prodi"), required=False,
                                                    widget=forms.CheckboxSelectMultiple,
                                                    label="Kelas yang ikut digabung")
    kelas_lain = forms.ModelChoiceField(queryset=Kelas.objects.select_related("prodi"), required=False,
                                        empty_label="Cari / pilih kelas", label="Kelas lain")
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
        label_kelas = lambda k: f"{k.nama_tampil} ({k.kode})"  # noqa: E731
        for nama_field in ("pemakai_kelas", "kelas_gabungan", "kelas_lain"):
            self.fields[nama_field].label_from_instance = label_kelas
        # Pilihan kelas bertingkat: Kelasku -> Kelas gabungan -> Kelas lain...
        # Daftar "kelas lain" baru tampil setelah opsinya dipilih, supaya user tidak tenggelam di daftar panjang.
        self.kelas_saya = self._kelas_saya(user)
        if self.kelas_saya:
            self.fields["pemakai_kelas"].queryset = Kelas.objects.filter(pk__in=[k.pk for k in self.kelas_saya])
            self.fields["pilihan_kelas"].choices = [(self.KELASKU, "Kelasku"), (self.GABUNGAN, "Kelas gabungan"),
                                                    (self.LAIN, "Kelas lain...")]
            self.fields["pemakai_kelas"].empty_label = None if len(self.kelas_saya) == 1 else "Pilih kelas"
        else:
            self.fields["pilihan_kelas"].choices = [(self.KELASKU, "Satu kelas"), (self.GABUNGAN, "Kelas gabungan")]
        self.fields["pilihan_kelas"].initial = self.KELASKU
        # Dosen: pilihan mata kuliah hanya yang diampu, dan peta MK -> kelas untuk menyaring "Kelasku" di browser.
        self.peta_mk_kelas = {}
        if user is not None and user.role == "DOSEN":
            from apps.akademik.models import Pengampu

            for mk_id, kelas_id in Pengampu.objects.filter(dosen=user).values_list("mata_kuliah_id", "kelas_id"):
                self.peta_mk_kelas.setdefault(str(mk_id), []).append(str(kelas_id))
            self.fields["mata_kuliah"].queryset = MataKuliah.objects.filter(pengampu__dosen=user).distinct()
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

    @staticmethod
    def _kelas_saya(user):
        """Kelas milik user: kelasnya sendiri (korti/mahasiswa) atau kelas yang diampu (dosen)."""
        if user is None:
            return []
        if user.kelas_id:
            return [user.kelas]
        if user.role == "DOSEN":
            return list(Kelas.objects.filter(pengampu__dosen=user).select_related("prodi").distinct())
        return []

    @property
    def bisa_berulang(self):
        return "pengulangan" in self.fields

    def clean(self):
        data = super().clean()
        tipe = data.get("pemakai_tipe")
        data["kelas_terpilih"], data["kelas_tambahan"] = None, ()
        if tipe == PemakaiTipe.KELAS:
            pilihan = data.get("pilihan_kelas") or self.KELASKU
            kelas = data.get("kelas_lain") if pilihan == self.LAIN else data.get("pemakai_kelas")
            if not kelas:
                self.add_error("kelas_lain" if pilihan == self.LAIN else "pemakai_kelas",
                               "Pilih kelas yang memakai ruangan.")
            else:
                data["kelas_terpilih"] = kelas
                data["pemakai_kelas"] = kelas
                data["pemakai"] = kelas.kode
            if pilihan == self.GABUNGAN:
                tambahan = tuple(k for k in data.get("kelas_gabungan") or () if k != kelas)
                if not tambahan:
                    self.add_error("kelas_gabungan", "Centang minimal satu kelas yang ikut digabung.")
                data["kelas_tambahan"] = tambahan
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
