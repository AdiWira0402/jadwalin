/// Data user yang sedang login (dari GET /api/v1/saya/).
class Pengguna {
  final int id;
  final String username;
  final String nama;
  final String role; // ADMIN / DOSEN / KORTI / MAHASISWA / ORGANISASI
  final String namaRole;
  final String? kelas;
  final String? kelasTampil;
  final List<MapEntry<String, String>> info;
  final bool adalahAdmin;
  final bool bolehBookingRuangan;
  final bool bolehBuatJadwalTetap;
  final bool butuhPersetujuanJadwalTetap;
  final bool bolehBookingKonsultasi;
  final bool wajibGantiPassword;
  final String modeAi;
  final int sisaKuotaAi;
  final int notifBelumDibaca;
  final List<MataKuliahTerkait> mataKuliahTerkait;

  Pengguna({
    required this.id,
    required this.username,
    required this.nama,
    required this.role,
    required this.namaRole,
    this.kelas,
    this.kelasTampil,
    required this.info,
    required this.adalahAdmin,
    required this.bolehBookingRuangan,
    required this.bolehBuatJadwalTetap,
    required this.butuhPersetujuanJadwalTetap,
    required this.bolehBookingKonsultasi,
    required this.wajibGantiPassword,
    required this.modeAi,
    required this.sisaKuotaAi,
    required this.notifBelumDibaca,
    required this.mataKuliahTerkait,
  });

  factory Pengguna.fromJson(Map<String, dynamic> j) => Pengguna(
        id: j['id'],
        username: j['username'],
        nama: j['nama'] ?? '',
        role: j['role'],
        namaRole: j['nama_role'] ?? j['role'],
        kelas: j['kelas'],
        kelasTampil: j['kelas_tampil'],
        info: [
          for (final i in (j['info'] as List? ?? [])) MapEntry(i['label'].toString(), i['nilai'].toString())
        ],
        adalahAdmin: j['adalah_admin'] ?? false,
        bolehBookingRuangan: j['boleh_booking_ruangan'] ?? false,
        bolehBuatJadwalTetap: j['boleh_buat_jadwal_tetap'] ?? false,
        butuhPersetujuanJadwalTetap: j['butuh_persetujuan_jadwal_tetap'] ?? false,
        bolehBookingKonsultasi: j['boleh_booking_konsultasi'] ?? false,
        wajibGantiPassword: j['wajib_ganti_password'] ?? false,
        modeAi: j['mode_ai'] ?? 'TANYA',
        sisaKuotaAi: j['sisa_kuota_ai'] ?? 0,
        notifBelumDibaca: j['notif_belum_dibaca'] ?? 0,
        mataKuliahTerkait: [
          for (final m in (j['mata_kuliah_terkait'] as List? ?? [])) MataKuliahTerkait.fromJson(m)
        ],
      );

  /// Inisial untuk avatar, misalnya "Gede Arsana" -> "GA".
  String get inisial {
    final kata = nama.trim().split(RegExp(r'\s+')).where((k) => k.isNotEmpty).toList();
    if (kata.isEmpty) return '?';
    return (kata.first[0] + (kata.length > 1 ? kata[1][0] : '')).toUpperCase();
  }
}

class MataKuliahTerkait {
  final int mkId;
  final String mataKuliah;
  final String? kelas; // untuk dosen: kode kelas yang diampu
  final String? kelasTampil;
  final String? dosen; // untuk mahasiswa: nama dosen pengampu

  MataKuliahTerkait({required this.mkId, required this.mataKuliah, this.kelas, this.kelasTampil, this.dosen});

  factory MataKuliahTerkait.fromJson(Map<String, dynamic> j) => MataKuliahTerkait(
        mkId: j['mk_id'],
        mataKuliah: j['mata_kuliah'],
        kelas: j['kelas'],
        kelasTampil: j['kelas_tampil'],
        dosen: j['dosen'],
      );

  String get label => kelasTampil != null ? '$mataKuliah · $kelasTampil' : mataKuliah;
}
