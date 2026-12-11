from rest_framework import serializers

from apps.booking.models import Booking, Ruangan, SlotKonsultasi


class RuanganSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ruangan
        fields = ["id", "nama", "gedung", "kapasitas", "fasilitas", "aktif"]


class BookingSerializer(serializers.ModelSerializer):
    resource_nama = serializers.CharField(source="resource.nama", read_only=True)
    hari = serializers.CharField(read_only=True)
    status_tampil = serializers.CharField(read_only=True)
    pemakai_tampil = serializers.CharField(read_only=True)
    mata_kuliah_nama = serializers.CharField(source="mata_kuliah.nama", read_only=True, default=None)
    posisi_antrean = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = ["id", "resource", "resource_nama", "tanggal", "hari", "jam_mulai", "jam_selesai", "keperluan",
                  "jenis", "status", "status_tampil", "mata_kuliah", "mata_kuliah_nama", "pemakai_tipe",
                  "pemakai", "pemakai_tampil", "catatan", "posisi_antrean", "dibuat_pada"]
        read_only_fields = fields

    def get_posisi_antrean(self, obj):
        return obj.posisi_antrean()


class BuatBookingSerializer(serializers.Serializer):
    ruangan = serializers.PrimaryKeyRelatedField(queryset=Ruangan.objects.filter(aktif=True))
    tanggal = serializers.DateField()
    jam_mulai = serializers.TimeField()
    jam_selesai = serializers.TimeField()
    keperluan = serializers.CharField(max_length=200)
    mata_kuliah = serializers.IntegerField(required=False, allow_null=True)
    pemakai_tipe = serializers.CharField(required=False, allow_blank=True)
    pemakai = serializers.CharField(required=False, allow_blank=True, max_length=100)
    antre = serializers.BooleanField(required=False, default=False)
    kelas_tambahan = serializers.ListField(child=serializers.CharField(max_length=40), required=False, default=list)


class SlotSerializer(serializers.ModelSerializer):
    dosen_nama = serializers.CharField(source="dosen.nama", read_only=True)
    mata_kuliah_nama = serializers.CharField(source="mata_kuliah.nama", read_only=True, default=None)
    terisi = serializers.IntegerField(read_only=True)

    class Meta:
        model = SlotKonsultasi
        fields = ["id", "dosen", "dosen_nama", "mata_kuliah", "mata_kuliah_nama", "tanggal", "jam_mulai",
                  "jam_selesai", "kuota", "terisi", "lokasi"]
