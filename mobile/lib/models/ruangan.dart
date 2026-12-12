class Ruangan {
  final int id;
  final String nama;
  final String gedung;
  final int kapasitas;
  final String fasilitas;

  Ruangan({required this.id, required this.nama, required this.gedung, required this.kapasitas, required this.fasilitas});

  factory Ruangan.fromJson(Map<String, dynamic> j) => Ruangan(
        id: j['id'],
        nama: j['nama'],
        gedung: j['gedung'] ?? '',
        kapasitas: j['kapasitas'] ?? 0,
        fasilitas: j['fasilitas'] ?? '',
      );
}

/// Satu rentang waktu kosong sebuah ruangan (hasil tab "Pilih Ruangan").
class CelahKosong {
  final Ruangan ruangan;
  final DateTime tanggal;
  final String mulai;
  final String selesai;
  final int menit;
  final String durasi;
  final String usulMulai; // jam yang disarankan untuk form booking
  final String usulSelesai;

  CelahKosong({required this.ruangan, required this.tanggal, required this.mulai, required this.selesai,
      required this.menit, required this.durasi, required this.usulMulai, required this.usulSelesai});

  factory CelahKosong.fromJson(Map<String, dynamic> j) => CelahKosong(
        ruangan: Ruangan.fromJson(j['ruangan']),
        tanggal: DateTime.parse(j['tanggal']),
        mulai: j['mulai'],
        selesai: j['selesai'],
        menit: j['menit'] ?? 0,
        durasi: j['durasi'] ?? '',
        usulMulai: j['usul_mulai'] ?? j['mulai'],
        usulSelesai: j['usul_selesai'] ?? j['selesai'],
      );
}
