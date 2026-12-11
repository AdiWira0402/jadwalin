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
