/// Model kecil lain: notifikasi, slot konsultasi, pengajuan (untuk admin), ringkasan admin.
class Notifikasi {
  final int id;
  final String judul;
  final String isi;
  final bool dibaca;
  final DateTime waktu;

  Notifikasi({required this.id, required this.judul, required this.isi, required this.dibaca, required this.waktu});

  factory Notifikasi.fromJson(Map<String, dynamic> j) => Notifikasi(
        id: j['id'],
        judul: j['judul'] ?? '',
        isi: j['isi'] ?? '',
        dibaca: j['dibaca'] ?? false,
        waktu: DateTime.parse(j['waktu']).toLocal(),
      );
}

class SlotKonsultasi {
  final int id;
  final String dosen;
  final String? mataKuliah;
  final DateTime tanggal;
  final String jamMulai;
  final String jamSelesai;
  final int kuota;
  final int terisi;
  final String lokasi;

  SlotKonsultasi({required this.id, required this.dosen, this.mataKuliah, required this.tanggal,
      required this.jamMulai, required this.jamSelesai, required this.kuota, required this.terisi, required this.lokasi});

  factory SlotKonsultasi.fromJson(Map<String, dynamic> j) => SlotKonsultasi(
        id: j['id'],
        dosen: j['dosen_nama'] ?? '',
        mataKuliah: j['mata_kuliah_nama'],
        tanggal: DateTime.parse(j['tanggal']),
        jamMulai: j['jam_mulai'].toString().substring(0, 5),
        jamSelesai: j['jam_selesai'].toString().substring(0, 5),
        kuota: j['kuota'] ?? 1,
        terisi: j['terisi'] ?? 0,
        lokasi: j['lokasi'] ?? '',
      );

  bool get penuh => terisi >= kuota;
}

class Pengajuan {
  final String id;
  final String keperluan;
  final String pemohon;
  final String pemohonRole;
  final String ruangan;
  final String hari;
  final String jamMulai;
  final String jamSelesai;
  final String kelas;
  final int jumlahPertemuan;
  final DateTime? mulai;

  Pengajuan({required this.id, required this.keperluan, required this.pemohon, required this.pemohonRole,
      required this.ruangan, required this.hari, required this.jamMulai, required this.jamSelesai,
      required this.kelas, required this.jumlahPertemuan, this.mulai});

  factory Pengajuan.fromJson(Map<String, dynamic> j) => Pengajuan(
        id: j['id'],
        keperluan: j['keperluan'] ?? '',
        pemohon: j['pemohon'] ?? '',
        pemohonRole: j['pemohon_role'] ?? '',
        ruangan: j['ruangan'] ?? '',
        hari: j['hari'] ?? '',
        jamMulai: j['jam_mulai'] ?? '',
        jamSelesai: j['jam_selesai'] ?? '',
        kelas: j['kelas'] ?? '',
        jumlahPertemuan: j['jumlah_pertemuan'] ?? 0,
        mulai: j['mulai'] != null ? DateTime.parse(j['mulai']) : null,
      );
}

class RingkasanAdmin {
  final int pengajuanMenunggu;
  final int permintaanReset;
  final int bookingHariIni;
  final int ruanganTerpakai;
  final int ruanganAktif;
  final int antrean;
  final int pengguna;
  final List<MapEntry<DateTime, int>> booking7Hari;

  RingkasanAdmin({required this.pengajuanMenunggu, required this.permintaanReset, required this.bookingHariIni,
      required this.ruanganTerpakai, required this.ruanganAktif, required this.antrean, required this.pengguna,
      required this.booking7Hari});

  factory RingkasanAdmin.fromJson(Map<String, dynamic> j) => RingkasanAdmin(
        pengajuanMenunggu: j['pengajuan_menunggu'] ?? 0,
        permintaanReset: j['permintaan_reset'] ?? 0,
        bookingHariIni: j['booking_hari_ini'] ?? 0,
        ruanganTerpakai: j['ruangan_terpakai_hari_ini'] ?? 0,
        ruanganAktif: j['ruangan_aktif'] ?? 0,
        antrean: j['antrean_hari_ini'] ?? 0,
        pengguna: j['pengguna'] ?? 0,
        booking7Hari: [
          for (final b in (j['booking_7_hari'] as List? ?? []))
            MapEntry(DateTime.parse(b['tanggal']), b['jumlah'] as int)
        ],
      );
}

/// Kelas (untuk pilihan "Kelas lain..." dan "Kelas gabungan" di form booking).
class KelasRingkas {
  final String kode;
  final String nama;
  KelasRingkas({required this.kode, required this.nama});

  factory KelasRingkas.fromJson(Map<String, dynamic> j) => KelasRingkas(kode: j['kode'], nama: j['nama'] ?? j['kode']);

  @override
  bool operator ==(Object other) => other is KelasRingkas && other.kode == kode;

  @override
  int get hashCode => kode.hashCode;
}
