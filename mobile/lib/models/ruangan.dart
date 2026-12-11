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

  CelahKosong({required this.ruangan, required this.tanggal, required this.mulai, required this.selesai,
      required this.menit, required this.durasi});

  factory CelahKosong.fromJson(Map<String, dynamic> j) => CelahKosong(
        ruangan: Ruangan.fromJson(j['ruangan']),
        tanggal: DateTime.parse(j['tanggal']),
        mulai: j['mulai'],
        selesai: j['selesai'],
        menit: j['menit'] ?? 0,
        durasi: j['durasi'] ?? '',
      );

  /// Jam selesai usulan = mulai + durasi yang dicari (tidak melewati akhir celah).
  String selesaiUntuk(int durasiMenit) {
    final p = mulai.split(':');
    final m = int.parse(p[0]) * 60 + int.parse(p[1]) + (durasiMenit < menit ? durasiMenit : menit);
    return '${(m ~/ 60).toString().padLeft(2, '0')}:${(m % 60).toString().padLeft(2, '0')}';
  }
}
