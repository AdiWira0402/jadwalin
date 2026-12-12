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
from apps.akun.models import LogAktivitas, Notifikasi, PemakaiTipe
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
    kelas_tambahan: tuple = ()   # kelas lain yang ikut (kuliah gabungan)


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
        if detail.kelas_tambahan:
            booking.kelas_tambahan.set(detail.kelas_tambahan)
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
        dibuat = Booking.objects.bulk_create([
            Booking(resource=ruangan, user=user, tanggal=t, jam_mulai=mulai, jam_selesai=selesai,
                    keperluan=keperluan, jenis=JenisBooking.TETAP, jadwal_tetap=jadwal, status=status,
                    mata_kuliah=detail.mata_kuliah, pemakai_tipe=pemakai_tipe, pemakai=pemakai)
            for t in daftar
        ])
        if detail.kelas_tambahan:   # kuliah gabungan: kelas lain ikut di setiap pertemuan
            if not all(b.pk for b in dibuat):
                dibuat = list(Booking.objects.filter(jadwal_tetap=jadwal))
            Lewat = Booking.kelas_tambahan.through
            Lewat.objects.bulk_create([Lewat(booking_id=b.pk, kelas_id=k.pk)
                                       for b in dibuat for k in detail.kelas_tambahan])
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
        if booking.user_id != user.pk:   # dibatalkan orang lain (admin / dosen pemilik slot): beri tahu pemiliknya
            Notifikasi.kirim([booking.user], "Booking dibatalkan",
                             f"{booking.resource.nama} {waktu.tanggal_panjang(booking.tanggal)} "
                             f"{booking.jam_mulai:%H.%M}: {booking.catatan}"[:500], "/booking/riwayat/")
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
        Notifikasi.kirim([jadwal.pemohon], "Pengajuan jadwal tetap disetujui",
                         f"{jadwal.keperluan}: setiap {jadwal.nama_hari} {jadwal.jam_mulai:%H.%M} di {jadwal.ruangan}.",
                         "/akun/jadwal-saya/")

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
        Notifikasi.kirim([jadwal.pemohon], "Pengajuan jadwal tetap ditolak", f"{jadwal.keperluan}: {alasan}"[:500],
                         "/booking/riwayat/")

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
                Notifikasi.kirim([b.user], "Antreanmu naik, booking aktif",
                                 f"{resource.nama} {waktu.tanggal_panjang(b.tanggal)} {b.jam_mulai:%H.%M}-{b.jam_selesai:%H.%M}.",
                                 "/booking/riwayat/")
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
    # Pindah jadwal kuliah (dipakai asisten AI, aturannya tetap di sini)
    # ------------------------------------------------------------------
    @staticmethod
    def boleh_pindahkan(user, booking):
        """Admin, pemilik booking, atau dosen pengampu MK + kelas pertemuan itu."""
        if user.adalah_admin() or booking.user_id == user.pk:
            return True
        if user.role != "DOSEN" or not booking.mata_kuliah_id:
            return False
        kelas_kode = booking.jadwal_tetap.kelas.kode if booking.jadwal_tetap_id and booking.jadwal_tetap.kelas_id \
            else booking.pemakai
        return user.mengampu.filter(mata_kuliah_id=booking.mata_kuliah_id, kelas__kode=kelas_kode).exists()

    @staticmethod
    def kelas_booking(booking):
        """Semua kelas yang ikut sebuah booking (kelas utama + kelas gabungan)."""
        from apps.akademik.models import Kelas

        hasil = []
        if booking.jadwal_tetap_id and booking.jadwal_tetap.kelas_id:
            hasil.append(booking.jadwal_tetap.kelas)
        elif booking.pemakai_tipe == PemakaiTipe.KELAS and booking.pemakai:
            k = Kelas.objects.filter(kode=booking.pemakai).first()
            if k:
                hasil.append(k)
        hasil += [k for k in booking.kelas_tambahan.all() if k not in hasil]
        return hasil

    @transaction.atomic
    def pindah_pertemuan(self, user, pertemuan, ruangan, tanggal, mulai, selesai, alasan=""):
        """Batalkan satu/beberapa pertemuan lalu buat SATU kuliah pengganti.
        Beberapa pertemuan (kelas berbeda) = kuliah gabungan di satu ruangan."""
        if not pertemuan:
            raise BookingError("Pilih pertemuan yang mau dipindah.")
        kelas, mk = [], None
        for b in pertemuan:
            if not self.boleh_pindahkan(user, b):
                raise BookingError(f"Kamu tidak berhak memindah {b.keperluan} {waktu.tanggal_panjang(b.tanggal)}.")
            if b.status != StatusBooking.AKTIF or b.sudah_lewat:
                raise BookingError(f"Pertemuan {waktu.tanggal_panjang(b.tanggal)} sudah tidak aktif atau sudah lewat.")
            kelas += [k for k in self.kelas_booking(b) if k not in kelas]
            mk = mk or b.mata_kuliah
        lama = ", ".join(f"{waktu.tanggal_panjang(b.tanggal)} {b.jam_mulai:%H.%M}" for b in pertemuan)
        for b in pertemuan:
            self._kunci(b.resource_id)
            b.status = StatusBooking.DIBATALKAN
            b.catatan = f"Dipindah ke {waktu.tanggal_panjang(tanggal)} {mulai:%H.%M}"[:200]
            b.save(update_fields=["status", "catatan"])
            self.proses_antrean(b.resource_id, b.tanggal)
        detail = DetailBooking(
            keperluan=f"Kuliah pengganti {mk.nama if mk else pertemuan[0].keperluan}"[:200], mata_kuliah=mk,
            pemakai_tipe=PemakaiTipe.KELAS if kelas else "", pemakai=kelas[0].kode if kelas else "",
            kelas_tambahan=tuple(kelas[1:]))
        baru = self.buat_booking(user, ruangan, tanggal, mulai, selesai, detail)
        if alasan:
            baru.catatan = alasan[:200]
            baru.save(update_fields=["catatan"])
        dosen = self._dosen_kelas(mk, kelas)
        Notifikasi.kirim_ke_kelas(
            kelas, f"Jadwal {mk.nama if mk else 'kuliah'} dipindah",
            f"Pertemuan {lama} dipindah ke {waktu.tanggal_panjang(tanggal)} {mulai:%H.%M}-{selesai:%H.%M} "
            f"di {ruangan.nama}." + (f" Alasan: {alasan}" if alasan else ""),
            f"/booking/{baru.pk}/", dosen=dosen, kecuali=user)
        LogAktivitas.catat(user, "pindah_pertemuan", f"{lama} -> {baru}")
        return baru

    @transaction.atomic
    def pindah_jadwal_tetap(self, user, jadwal, mulai_tanggal, mulai, selesai, ruangan):
        """Pindah permanen: sisa pertemuan lama dibatalkan, jadwal baru dibuat sampai akhir semester."""
        contoh = jadwal.pertemuan.first()
        if contoh is None or not self.boleh_pindahkan(user, contoh):
            raise BookingError("Kamu tidak berhak memindah jadwal ini.")
        if jadwal.status != StatusBooking.AKTIF:
            raise BookingError("Jadwal ini sudah tidak aktif.")
        if mulai_tanggal < waktu.hari_ini():
            raise BookingError("Tanggal mulai jadwal baru sudah lewat.")
        sisa = [b for b in jadwal.pertemuan.filter(status__in=StatusBooking.masih_berjalan(),
                                                   tanggal__gte=waktu.hari_ini()) if not b.sudah_lewat]
        for b in sisa:
            b.status = StatusBooking.DIBATALKAN
            b.catatan = "Jadwal dipindah permanen"
        Booking.objects.bulk_update(sisa, ["status", "catatan"])
        jadwal.status = StatusBooking.DIBATALKAN
        jadwal.catatan = "Dipindah permanen"
        jadwal.save(update_fields=["status", "catatan"])
        detail = DetailBooking(keperluan=jadwal.keperluan, mata_kuliah=jadwal.mata_kuliah, kelas=jadwal.kelas,
                               pemakai_tipe=jadwal.pemakai_tipe, pemakai=jadwal.pemakai)
        if jadwal.semester_id:
            baru, jumlah = self.buat_jadwal_tetap(user, ruangan, mulai_tanggal, mulai, selesai, detail,
                                                  ikut_semester=True)
        else:
            baru, jumlah = self.buat_jadwal_tetap(user, ruangan, mulai_tanggal, mulai, selesai, detail,
                                                  jumlah_minggu=max(1, min(24, len(sisa))))
        for tgl in {b.tanggal for b in sisa}:
            self.proses_antrean(jadwal.ruangan_id, tgl)
        kelas = [jadwal.kelas] if jadwal.kelas_id else []
        Notifikasi.kirim_ke_kelas(
            kelas, f"Jadwal {jadwal.keperluan} pindah permanen",
            f"Mulai {waktu.tanggal_panjang(mulai_tanggal)}: setiap {baru.nama_hari} {mulai:%H.%M}-{selesai:%H.%M} "
            f"di {ruangan.nama} ({jumlah} pertemuan).", "/akun/jadwal-saya/",
            dosen=self._dosen_kelas(jadwal.mata_kuliah, kelas), kecuali=user)
        LogAktivitas.catat(user, "pindah_jadwal", f"{jadwal} -> {baru}")
        return baru, jumlah

    @staticmethod
    def _dosen_kelas(mk, kelas):
        if not mk or not kelas:
            return []
        from apps.akun.models import User

        return list(User.objects.filter(mengampu__mata_kuliah=mk, mengampu__kelas__in=kelas).distinct())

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

    def waktu_kosong_ruangan(self, ruangan_qs, dari, sampai, durasi_menit=60, jam_dari=None, jam_sampai=None,
                             urut="awal", batas=200, jam_mulai=None):
        """Kebalikan ruang_kosong: ruangannya sudah dipilih, cari KAPAN kosong.

        Hasil: list dict {ruangan, tanggal, mulai, selesai, menit}, celah kosong >= durasi_menit di antara
        booking yang menempati slot, dalam jam operasional (dan jam_dari..jam_sampai kalau diisi).
        urut: "awal" (paling cepat), "lama" (celah terpanjang dulu), "ruang" (per nama ruangan).
        jam_mulai: kalau diisi, hanya celah yang kosong mulai jam itu selama durasi_menit (cara "Pilih Waktu").
        Setiap hasil juga punya usul_mulai/usul_selesai = jam yang disarankan untuk form booking.
        """
        from datetime import datetime

        buka = max(waktu.jam_buka(), jam_dari or waktu.jam_buka())
        tutup = min(waktu.jam_tutup(), jam_sampai or waktu.jam_tutup())
        ruangan = list(ruangan_qs.filter(aktif=True))
        libur = set(TanggalLibur.objects.filter(tanggal__range=(dari, sampai)).values_list("tanggal", flat=True))
        terisi = {}
        for b in (Booking.objects.filter(resource__in=ruangan, tanggal__range=(dari, sampai),
                                         status__in=StatusBooking.menempati_slot())
                  .values("resource_id", "tanggal", "jam_mulai", "jam_selesai")):
            terisi.setdefault((b["resource_id"], b["tanggal"]), []).append((b["jam_mulai"], b["jam_selesai"]))
        sekarang = waktu.sekarang()
        hasil = []
        tgl = dari
        while tgl <= sampai:
            if tgl not in libur:
                for r in ruangan:
                    awal = buka
                    if tgl == sekarang.date() and sekarang.time() > awal:
                        # mulai dari kelipatan 10 menit berikutnya
                        m = waktu.menit(sekarang.time()) + 9
                        awal = max(awal, datetime.strptime(f"{min(m // 60, 23):02d}:{m % 60 // 10 * 10:02d}", "%H:%M").time())
                    for b_mulai, b_selesai in sorted(terisi.get((r.pk, tgl), [])) + [(tutup, tutup)]:
                        akhir = min(b_mulai, tutup)
                        if waktu.menit(akhir) - waktu.menit(awal) >= durasi_menit:
                            m = waktu.menit(akhir) - waktu.menit(awal)
                            hasil.append({"ruangan": r, "tanggal": tgl, "mulai": awal, "selesai": akhir, "menit": m,
                                          "durasi": (f"{m // 60} jam " if m >= 60 else "") + (f"{m % 60} menit" if m % 60 else "")})
                        awal = max(awal, b_selesai)
            tgl += timedelta(days=1)
        kunci = {"lama": lambda h: (-h["menit"], h["tanggal"], h["mulai"]),
                 "ruang": lambda h: (h["ruangan"].gedung, h["ruangan"].nama, h["tanggal"], h["mulai"])}
        if jam_mulai is not None:
            m0 = waktu.menit(jam_mulai)
            hasil = [h for h in hasil
                     if waktu.menit(h["mulai"]) <= m0 and waktu.menit(h["selesai"]) >= m0 + durasi_menit]
        for h in hasil:
            h["usul_mulai"] = jam_mulai if jam_mulai is not None else h["mulai"]
            m = waktu.menit(h["usul_mulai"]) + durasi_menit
            h["usul_selesai"] = min(h["selesai"], datetime.strptime(f"{min(m // 60, 23):02d}:{m % 60:02d}", "%H:%M").time())
        hasil.sort(key=kunci.get(urut, lambda h: (h["tanggal"], h["mulai"], h["ruangan"].nama)))
        return hasil[:batas]

    @staticmethod
    def booking_harian(tanggal, ruangan_ids):
        return (Booking.objects.filter(tanggal=tanggal, resource_id__in=ruangan_ids,
                                       status__in=StatusBooking.menempati_slot() + [StatusBooking.ANTRE])
                .select_related("user", "mata_kuliah").order_by("jam_mulai"))

    @classmethod
    def jadwal_mingguan(cls, user, senin):
        """Booking yang relevan untuk 'Jadwal Saya' selama 7 hari mulai senin."""
        return cls.jadwal_rentang(user, senin, senin + timedelta(days=6))

    @staticmethod
    def jadwal_rentang(user, dari, sampai):
        """Semua jadwal milik user (sebagai pemesan, anggota kelas, atau dosen pengampu) di rentang tanggal."""
        dasar = Booking.objects.filter(tanggal__range=(dari, sampai)).exclude(
            status__in=[StatusBooking.DIBATALKAN, StatusBooking.DITOLAK])
        filter_ = Q(user=user)
        if user.kelas_id:
            filter_ |= Q(pemakai_tipe=PemakaiTipe.KELAS, pemakai=user.kelas.kode, jenis__in=[
                JenisBooking.TETAP, JenisBooking.INSIDENTAL])
            filter_ |= Q(kelas_tambahan=user.kelas)
        if user.role == "DOSEN":
            filter_ |= Q(resource__slotkonsultasi__dosen=user)
            ampu = list(user.mengampu.values_list("mata_kuliah_id", "kelas__kode"))
            for mk_id, kelas_kode in ampu:
                filter_ |= Q(mata_kuliah_id=mk_id, pemakai=kelas_kode, jenis__in=[
                    JenisBooking.TETAP, JenisBooking.INSIDENTAL])
        return dasar.filter(filter_).select_related("resource__ruangan", "user", "mata_kuliah").distinct().order_by("tanggal", "jam_mulai")
