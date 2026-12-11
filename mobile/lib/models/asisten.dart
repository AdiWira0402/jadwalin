/// Satu pesan di chat asisten AI.
class PesanAI {
  final int id;
  final bool dariUser;
  final String isi;
  final String lampiran;
  final DateTime waktu;
  final String status; // PROSES / SELESAI / GAGAL
  final String galat;
  final List<RencanaAI> rencana;

  PesanAI({required this.id, required this.dariUser, required this.isi, required this.lampiran,
      required this.waktu, required this.status, required this.galat, required this.rencana});

  bool get gagal => status == 'GAGAL';

  factory PesanAI.fromJson(Map<String, dynamic> j) => PesanAI(
        id: j['id'],
        dariUser: j['peran'] == 'user',
        isi: j['isi'] ?? '',
        lampiran: j['lampiran'] ?? '',
        waktu: DateTime.parse(j['waktu']).toLocal(),
        status: j['status'] ?? 'SELESAI',
        galat: j['galat'] ?? '',
        rencana: [for (final r in (j['rencana'] as List? ?? [])) RencanaAI.fromJson(r)],
      );
}

/// Rencana aksi dari AI yang menunggu tombol Setujui (mode "Tanya dulu").
class RencanaAI {
  final String id;
  final String judul;
  final List<String> rincian;
  final String peringatan;
  final String status; // MENUNGGU / DIJALANKAN / DIBATALKAN / GAGAL
  final String statusTampil;
  final String hasil;

  RencanaAI({required this.id, required this.judul, required this.rincian, required this.peringatan,
      required this.status, required this.statusTampil, required this.hasil});

  factory RencanaAI.fromJson(Map<String, dynamic> j) => RencanaAI(
        id: j['id'],
        judul: j['judul'] ?? '',
        rincian: [for (final r in (j['rincian'] as List? ?? [])) r.toString()],
        peringatan: j['peringatan'] ?? '',
        status: j['status'] ?? '',
        statusTampil: j['status_tampil'] ?? '',
        hasil: j['hasil'] ?? '',
      );

  bool get menunggu => status == 'MENUNGGU';
}

/// Kuota pesan AI hari ini (untuk cincin kuota).
class KuotaAI {
  final int terpakai;
  final int total;
  final int tokenHariIni;
  final String model;

  KuotaAI({required this.terpakai, required this.total, required this.tokenHariIni, required this.model});

  factory KuotaAI.fromJson(Map<String, dynamic> j) => KuotaAI(
        terpakai: j['terpakai'] ?? 0,
        total: j['total'] ?? 0,
        tokenHariIni: j['token_hari_ini'] ?? 0,
        model: j['model'] ?? '',
      );

  int get sisa => (total - terpakai).clamp(0, total);
  double get persen => total == 0 ? 1 : (terpakai / total).clamp(0, 1).toDouble();
}
