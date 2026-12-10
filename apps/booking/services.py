"""
Aturan bisnis booking. Semua tampilan (web dan API) memanggil class ini,
jadi aturannya hanya ditulis sekali (prinsip single source of truth).

Keamanan data saat banyak orang menekan "Booking" bersamaan:
setiap operasi berjalan di dalam transaksi database, dan baris resource
dikunci dengan SELECT ... FOR UPDATE. Orang kedua harus menunggu orang
pertama selesai, lalu melihat slot sudah terisi dan otomatis masuk antrean
(atau ditolak). Urutan antrean = urutan booking dibuat.
"""
from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.db.models import Min, Q

from apps.akademik.models import Semester, TanggalLibur
from apps.akun.models import LogAktivitas, PemakaiTipe
from apps.core import waktu

from .models import Booking, JadwalTetap, JenisBooking, Resource, Ruangan, StatusBooking


class BookingError(Exception):
    """Error aturan booking. bisa_antre=True artinya user boleh memilih masuk antrean."""

    def __init__(self, pesan, bisa_antre=False):
        super().__init__(pesan)
        self.pesan = pesan
        self.bisa_antre = bisa_antre


@dataclass
class DetailBooking:
    """Parameter object: isian tambahan booking supaya method tidak punya belasan parameter."""

    keperluan: str
    mata_kuliah: object = None
    pemakai_tipe: str = ""
    pemakai: str = ""
    antre_jika_penuh: bool = False
    sesi: str = ""
    kelas: object = None


class BookingService:
    # ------------------------------------------------------------------
    # Bantuan internal
    # ------------------------------------------------------------------
    @staticmethod
    def _kunci(resource_id):
        """Kunci baris resource sampai transaksi selesai (SELECT ... FOR UPDATE)."""
        return Resource.objects.select_for_update().get(pk=resource_id).konkret()

    @staticmethod
    def _tumpang_tindih(qs, mulai, selesai):
        return qs.filter(jam_mulai__lt=selesai, jam_selesai__gt=mulai)

    def _bentrok(self, resource, tanggal, mulai, selesai):
        qs = Booking.objects.filter(resource_id=resource.pk, tanggal=tanggal,
                                    status__in=StatusBooking.menempati_slot())
        return list(self._tumpang_tindih(qs, mulai, selesai).order_by("dibuat_pada", "id"))

    @staticmethod
    def _isi_pemakai(user, detail):
        tipe_default, nama_default = user.pemakai_default()
        if tipe_default == PemakaiTipe.ORGANISASI:
            # Akun organisasi selalu memakai nama organisasinya sendiri.
            return tipe_default, nama_default
        tipe = detail.pemakai_tipe or tipe_default
        nama = (detail.pemakai or "").strip() or (nama_default if tipe == tipe_default else "")
        return tipe, nama

    # ------------------------------------------------------------------
    # Booking sekali pakai (insidental) dan konsultasi
    # ------------------------------------------------------------------
    @transaction.atomic
    def buat_booking(self, user, resource, tanggal, mulai, selesai, detail, jenis=JenisBooking.INSIDENTAL):
        resource = self._kunci(resource.pk)
        if not resource.boleh_dibooking_oleh(user):
            raise BookingError(f"Akun kamu tidak bisa membooking {resource.label_jenis.lower()} ini.")
        keperluan = (detail.keperluan or "").strip()
        if len(keperluan) < 3:
            raise BookingError("Keperluan wajib diisi (minimal 3 huruf).")
        error = resource.validasi_waktu(tanggal, mulai, selesai, jenis)
        if error:
            raise BookingError(error)

        punya_sendiri = self._tumpang_tindih(
            Booking.objects.filter(resource_id=resource.pk, tanggal=tanggal, user=user,
                                   status__in=StatusBooking.masih_berjalan()), mulai, selesai)
        if punya_sendiri.exists():
            raise BookingError("Kamu sudah punya booking di tempat dan jam yang sama.")

        status = StatusBooking.AKTIF
        bentrok = self._bentrok(resource, tanggal, mulai, selesai)
        if len(bentrok) >= resource.kapasitas_bersamaan():
            # Jadwal tetap yang sudah AKTIF tidak bisa diantre. Pengajuan korti yang masih
            # MENUNGGU boleh diantre: kalau ditolak admin, antrean otomatis naik.
            tetap = next((b for b in bentrok if b.jenis == JenisBooking.TETAP and b.status == StatusBooking.AKTIF), None)
            if tetap and isinstance(resource, Ruangan):
                raise BookingError(resource.pesan_bentrok(tetap))
            if not detail.antre_jika_penuh:
                raise BookingError(resource.pesan_bentrok(bentrok[0]), bisa_antre=True)
            status = StatusBooking.ANTRE

        pemakai_tipe, pemakai = self._isi_pemakai(user, detail)
        booking = Booking.objects.create(
            resource=resource, user=user, tanggal=tanggal, jam_mulai=mulai, jam_selesai=selesai,
            keperluan=keperluan, jenis=jenis, status=status, mata_kuliah=detail.mata_kuliah,
            pemakai_tipe=pemakai_tipe, pemakai=pemakai,
        )
        LogAktivitas.catat(user, "booking", f"{booking} status={status}")
        return booking

    def ambil_konsultasi(self, user, slot, kode_akses="", antre=False, keperluan=""):
        if not user.boleh_booking_konsultasi():
            raise BookingError("Hanya mahasiswa dan korti yang bisa mengambil slot konsultasi.")
        if not slot.diampu_untuk(user.kelas) and not slot.cek_kode_akses(kode_akses):
            raise BookingError("Dosen ini tidak mengampu kelasmu. Masukkan kode akses dari dosen.")
        detail = DetailBooking(
            keperluan=keperluan or f"Konsultasi {slot.mata_kuliah.nama if slot.mata_kuliah else slot.dosen.nama}",
            mata_kuliah=slot.mata_kuliah, pemakai_tipe=PemakaiTipe.UMUM, pemakai=user.nama,
            antre_jika_penuh=antre,
        )
        return self.buat_booking(user, slot, slot.tanggal, slot.jam_mulai, slot.jam_selesai,
                                 detail, jenis=JenisBooking.KONSULTASI)

    # ------------------------------------------------------------------
    # Jadwal tetap (berulang tiap minggu)
    # ------------------------------------------------------------------
    @staticmethod
    def tanggal_berulang(tanggal_mulai, jumlah_minggu=None, sampai=None):
        """Daftar tanggal mingguan. Tanggal libur dilewati."""
        if sampai is None:
            sampai = tanggal_mulai + timedelta(weeks=(jumlah_minggu or 1) - 1)
        libur = set(TanggalLibur.objects.filter(tanggal__range=(tanggal_mulai, sampai))
                    .values_list("tanggal", flat=True))
        hasil, t = [], tanggal_mulai
        while t <= sampai:
            if t not in libur:
                hasil.append(t)
            t += timedelta(weeks=1)
        return hasil

    @transaction.atomic
    def buat_jadwal_tetap(self, user, ruangan, tanggal_mulai, mulai, selesai, detail,
                          jumlah_minggu=None, ikut_semester=False):
        if not user.boleh_buat_jadwal_tetap():
            raise BookingError("Akun kamu tidak bisa membuat jadwal tetap.")
        ruangan = self._kunci(ruangan.pk)
        if not ruangan.boleh_dibooking_oleh(user):
            raise BookingError("Ruangan ini tidak bisa dibooking.")
        keperluan = (detail.keperluan or "").strip()
        if len(keperluan) < 3:
            raise BookingError("Keperluan wajib diisi (minimal 3 huruf).")

        semester = Semester.aktif_sekarang()
        if ikut_semester:
            if not semester:
                raise BookingError("Belum ada semester aktif. Minta admin mengaturnya.")
            if tanggal_mulai > semester.tanggal_selesai:
                raise BookingError("Tanggal mulai melewati akhir semester aktif.")
            daftar = self.tanggal_berulang(tanggal_mulai, sampai=semester.tanggal_selesai)
        else:
            if not jumlah_minggu or not 1 <= jumlah_minggu <= 24:
                raise BookingError("Jumlah minggu harus 1 sampai 24.")
            daftar = self.tanggal_berulang(tanggal_mulai, jumlah_minggu=jumlah_minggu)
        if not daftar:
            raise BookingError("Semua tanggal jatuh pada hari libur.")

        for ke, tgl in enumerate(daftar, start=1):
            error = ruangan.validasi_waktu(tgl, mulai, selesai, JenisBooking.TETAP)
            if error:
                raise BookingError(f"Pertemuan ke-{ke} ({waktu.tanggal_panjang(tgl)}): {error}")
            bentrok = self._bentrok(ruangan, tgl, mulai, selesai)
            if bentrok:
                raise BookingError(f"Pertemuan ke-{ke} ({waktu.tanggal_panjang(tgl)}) bentrok: "
                                   f"{ruangan.pesan_bentrok(bentrok[0])} Tidak ada yang disimpan.")

        status = StatusBooking.MENUNGGU if user.butuh_persetujuan_jadwal_tetap() else StatusBooking.AKTIF
        pemakai_tipe, pemakai = self._isi_pemakai(user, detail)
        if detail.kelas is not None:
            pemakai_tipe, pemakai = PemakaiTipe.KELAS, detail.kelas.kode
        kelas = detail.kelas
        if kelas is None and pemakai_tipe == PemakaiTipe.KELAS and pemakai:
            from apps.akademik.models import Kelas

            kelas = Kelas.objects.filter(kode=pemakai).first()
        jadwal = JadwalTetap.objects.create(
            ruangan=ruangan, pemohon=user, hari=tanggal_mulai.weekday(), jam_mulai=mulai, jam_selesai=selesai,
            sesi=detail.sesi, keperluan=keperluan, mata_kuliah=detail.mata_kuliah, kelas=kelas,
            pemakai_tipe=pemakai_tipe, pemakai=pemakai, semester=semester if ikut_semester else None,
            status=status,
        )
        Booking.objects.bulk_create([
            Booking(resource=ruangan, user=user, tanggal=t, jam_mulai=mulai, jam_selesai=selesai,
                    keperluan=keperluan, jenis=JenisBooking.TETAP, jadwal_tetap=jadwal, status=status,
                    mata_kuliah=detail.mata_kuliah, pemakai_tipe=pemakai_tipe, pemakai=pemakai)
            for t in daftar
        ])
        LogAktivitas.catat(user, "jadwal_tetap", f"{jadwal} {len(daftar)} pertemuan status={status}")
        return jadwal, len(daftar)

    # ------------------------------------------------------------------
    # Pembatalan, persetujuan, dan antrean
    # ------------------------------------------------------------------
    @transaction.atomic
    def batalkan(self, user, booking, alasan=""):
        if not user.boleh_membatalkan(booking):
            raise BookingError("Kamu tidak berhak membatalkan booking ini.")
        self._kunci(booking.resource_id)
        booking.refresh_from_db()
        if not booking.bisa_dibatalkan:
            raise BookingError("Booking ini sudah selesai atau sudah tidak aktif.")
        booking.status = StatusBooking.DIBATALKAN
        booking.catatan = (alasan or f"Dibatalkan oleh {user.nama}")[:200]
        booking.save(update_fields=["status", "catatan"])
        self.proses_antrean(booking.resource_id, booking.tanggal)
        LogAktivitas.catat(user, "batal", str(booking))
        return booking

    @transaction.atomic
    def batalkan_sisa(self, user, jadwal):
        if not (user.adalah_admin() or jadwal.pemohon_id == user.pk):
            raise BookingError("Kamu tidak berhak membatalkan jadwal ini.")
        self._kunci(jadwal.ruangan_id)
        sisa = [b for b in jadwal.pertemuan.filter(status__in=StatusBooking.masih_berjalan()) if not b.sudah_lewat]
        for b in sisa:
            b.status = StatusBooking.DIBATALKAN
            b.catatan = f"Sisa jadwal dibatalkan oleh {user.nama}"
        Booking.objects.bulk_update(sisa, ["status", "catatan"])
        jadwal.status = StatusBooking.DIBATALKAN
        jadwal.save(update_fields=["status"])
        for tgl in {b.tanggal for b in sisa}:
            self.proses_antrean(jadwal.ruangan_id, tgl)
        LogAktivitas.catat(user, "batal_sisa", f"{jadwal} {len(sisa)} pertemuan")
        return len(sisa)

    @transaction.atomic
    def setujui(self, admin, jadwal):
        if not admin.adalah_admin():
            raise BookingError("Hanya admin yang bisa menyetujui.")
        if jadwal.status != StatusBooking.MENUNGGU:
            raise BookingError("Pengajuan ini sudah diproses.")
        jadwal.pertemuan.filter(status=StatusBooking.MENUNGGU).update(status=StatusBooking.AKTIF)
        jadwal.status = StatusBooking.AKTIF
        jadwal.save(update_fields=["status"])
        LogAktivitas.catat(admin, "setujui", str(jadwal))

    @transaction.atomic
    def tolak(self, admin, jadwal, alasan):
        if admin is not None and not admin.adalah_admin():
            raise BookingError("Hanya admin yang bisa menolak.")
        alasan = (alasan or "").strip()
        if len(alasan) < 3:
            raise BookingError("Alasan penolakan wajib diisi.")
        if jadwal.status != StatusBooking.MENUNGGU:
            raise BookingError("Pengajuan ini sudah diproses.")
        self._kunci(jadwal.ruangan_id)
        tanggal = list(jadwal.pertemuan.filter(status=StatusBooking.MENUNGGU).values_list("tanggal", flat=True))
        jadwal.pertemuan.filter(status=StatusBooking.MENUNGGU).update(status=StatusBooking.DITOLAK, catatan=alasan[:200])
        jadwal.status = StatusBooking.DITOLAK
        jadwal.catatan = alasan[:200]
        jadwal.save(update_fields=["status", "catatan"])
        for tgl in set(tanggal):
            self.proses_antrean(jadwal.ruangan_id, tgl)
        LogAktivitas.catat(admin, "tolak", f"{jadwal}: {alasan}")

    def tolak_kedaluwarsa(self):
        """Pengajuan korti yang belum diproses sampai H-1 pertemuan pertama otomatis ditolak."""
        besok = waktu.hari_ini() + timedelta(days=1)
        kedaluwarsa = (JadwalTetap.objects.filter(status=StatusBooking.MENUNGGU)
                       .annotate(pertama=Min("pertemuan__tanggal")).filter(pertama__lte=besok))
        jumlah = 0
        for jadwal in kedaluwarsa:
            self.tolak(None, jadwal, "Otomatis ditolak: tidak diproses admin sampai H-1.")
            jumlah += 1
        return jumlah

    @staticmethod
    def proses_antrean(resource_id, tanggal):
        """Naikkan antrean paling awal selama slotnya muat. Dipanggil di dalam transaksi."""
        resource = Resource.objects.get(pk=resource_id).konkret()
        kapasitas = resource.kapasitas_bersamaan()
        naik = 0
        antrean = Booking.objects.filter(resource_id=resource_id, tanggal=tanggal,
                                         status=StatusBooking.ANTRE).order_by("dibuat_pada", "id")
        for b in antrean:
            terisi = Booking.objects.filter(
                resource_id=resource_id, tanggal=tanggal, status__in=StatusBooking.menempati_slot(),
                jam_mulai__lt=b.jam_selesai, jam_selesai__gt=b.jam_mulai,
            ).count()
            if terisi < kapasitas and not b.sudah_lewat:
                b.status = StatusBooking.AKTIF
                b.catatan = "Naik dari antrean"
                b.save(update_fields=["status", "catatan"])
                naik += 1
        return naik

    @transaction.atomic
    def hapus_permanen(self, admin, booking):
        if not admin.adalah_admin():
            raise BookingError("Hanya admin yang bisa menghapus permanen.")
        self._kunci(booking.resource_id)
        resource_id, tanggal, teks = booking.resource_id, booking.tanggal, str(booking)
        booking.delete()
        self.proses_antrean(resource_id, tanggal)
        LogAktivitas.catat(admin, "hapus_booking", teks)

    @transaction.atomic
    def hapus_jadwal_permanen(self, admin, jadwal):
        if not admin.adalah_admin():
            raise BookingError("Hanya admin yang bisa menghapus permanen.")
        self._kunci(jadwal.ruangan_id)
        ruangan_id, teks = jadwal.ruangan_id, str(jadwal)
        tanggal = set(jadwal.pertemuan.values_list("tanggal", flat=True))
        jadwal.delete()
        for tgl in tanggal:
            self.proses_antrean(ruangan_id, tgl)
        LogAktivitas.catat(admin, "hapus_jadwal", teks)

    @transaction.atomic
    def batalkan_karena_libur(self, tanggal, keterangan):
        kena = Booking.objects.filter(tanggal=tanggal, jenis=JenisBooking.TETAP,
                                      status__in=StatusBooking.menempati_slot())
        resource_ids = set(kena.values_list("resource_id", flat=True))
        jumlah = kena.update(status=StatusBooking.DIBATALKAN, catatan=f"Hari libur: {keterangan}"[:200])
        for rid in resource_ids:
            self.proses_antrean(rid, tanggal)
        return jumlah

    # ------------------------------------------------------------------
    # Pencarian
    # ------------------------------------------------------------------
    def ruang_kosong(self, tanggal, mulai, selesai, kapasitas_min=0, gedung=""):
        terisi = Booking.objects.filter(tanggal=tanggal, status__in=StatusBooking.menempati_slot(),
                                        jam_mulai__lt=selesai, jam_selesai__gt=mulai).values("resource_id")
        qs = Ruangan.objects.filter(aktif=True, kapasitas__gte=kapasitas_min or 0).exclude(pk__in=terisi)
        if gedung:
            qs = qs.filter(gedung=gedung)
        return qs.order_by("kapasitas", "gedung", "nama")

    @staticmethod
    def booking_harian(tanggal, ruangan_ids):
        return (Booking.objects.filter(tanggal=tanggal, resource_id__in=ruangan_ids,
                                       status__in=StatusBooking.menempati_slot() + [StatusBooking.ANTRE])
                .select_related("user", "mata_kuliah").order_by("jam_mulai"))

    @staticmethod
    def jadwal_mingguan(user, senin):
        """Booking yang relevan untuk 'Jadwal Saya' selama 7 hari mulai senin."""
        minggu = (senin, senin + timedelta(days=6))
        dasar = Booking.objects.filter(tanggal__range=minggu).exclude(
            status__in=[StatusBooking.DIBATALKAN, StatusBooking.DITOLAK])
        filter_ = Q(user=user)
        if user.kelas_id:
            filter_ |= Q(pemakai_tipe=PemakaiTipe.KELAS, pemakai=user.kelas.kode, jenis__in=[
                JenisBooking.TETAP, JenisBooking.INSIDENTAL])
        if user.role == "DOSEN":
            filter_ |= Q(resource__slotkonsultasi__dosen=user)
            ampu = list(user.mengampu.values_list("mata_kuliah_id", "kelas__kode"))
            for mk_id, kelas_kode in ampu:
                filter_ |= Q(mata_kuliah_id=mk_id, pemakai=kelas_kode, jenis=JenisBooking.TETAP)
        return dasar.filter(filter_).select_related("resource__ruangan", "user", "mata_kuliah").distinct().order_by("tanggal", "jam_mulai")
