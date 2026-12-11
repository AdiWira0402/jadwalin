import 'package:intl/intl.dart';

/// Satu booking / pertemuan (dari BookingSerializer di Django).
class Booking {
  final int id;
  final int resource;
  final String ruangan;
  final DateTime tanggal;
  final String hari;
  final String jamMulai; // "07:30"
  final String jamSelesai;
  final String keperluan;
  final String jenis; // TETAP / INSIDENTAL / KONSULTASI
  final String status; // AKTIF / MENUNGGU / ANTRE / DIBATALKAN / DITOLAK
  final String statusTampil;
  final String? mataKuliah;
  final String pemakaiTampil;
  final String catatan;
  final int? posisiAntrean;

  Booking({
    required this.id,
    required this.resource,
    required this.ruangan,
    required this.tanggal,
    required this.hari,
    required this.jamMulai,
    required this.jamSelesai,
    required this.keperluan,
    required this.jenis,
    required this.status,
    required this.statusTampil,
    this.mataKuliah,
    required this.pemakaiTampil,
    required this.catatan,
    this.posisiAntrean,
  });

  static String _jam(dynamic t) => (t ?? '').toString().length >= 5 ? t.toString().substring(0, 5) : '$t';

  factory Booking.fromJson(Map<String, dynamic> j) => Booking(
        id: j['id'],
        resource: j['resource'],
        ruangan: j['resource_nama'] ?? '',
        tanggal: DateTime.parse(j['tanggal']),
        hari: j['hari'] ?? '',
        jamMulai: _jam(j['jam_mulai']),
        jamSelesai: _jam(j['jam_selesai']),
        keperluan: j['keperluan'] ?? '',
        jenis: j['jenis'] ?? '',
        status: j['status'] ?? '',
        statusTampil: j['status_tampil'] ?? '',
        mataKuliah: j['mata_kuliah_nama'],
        pemakaiTampil: j['pemakai_tampil'] ?? '',
        catatan: j['catatan'] ?? '',
        posisiAntrean: j['posisi_antrean'],
      );

  /// Judul yang tampil: nama mata kuliah kalau ada, kalau tidak keperluan.
  String get judul => mataKuliah ?? keperluan;
  String get jam => '$jamMulai–$jamSelesai';
  String get tanggalPanjang => DateFormat('EEEE, d MMM yyyy', 'id').format(tanggal);
  bool get bisaDibatalkan => status == 'AKTIF' || status == 'MENUNGGU' || status == 'ANTRE';
}
