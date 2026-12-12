import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../config.dart';
import '../models/asisten.dart';
import '../models/booking.dart';
import '../models/lainnya.dart';
import '../models/pengguna.dart';
import '../models/ruangan.dart';

/// Error dari server yang pesannya aman ditampilkan ke user.
class ApiException implements Exception {
  final String pesan;
  final int? kode;
  final bool bisaAntre; // booking penuh tapi boleh masuk antrean (HTTP 409)
  final Map<String, dynamic>? data; // isi lengkap balasan error (misalnya galat per field)

  ApiException(this.pesan, {this.kode, this.bisaAntre = false, this.data});

  bool get belumLogin => kode == 401;

  @override
  String toString() => pesan;
}

/// Satu-satunya class yang berbicara dengan server Django (encapsulation).
/// Layar tidak pernah memanggil http langsung, cukup memanggil method di sini.
class ApiClient {
  String server;
  String? token;
  final http.Client _http;

  /// [klien] bisa diganti dengan MockClient saat tes otomatis.
  ApiClient({required this.server, this.token, http.Client? klien}) : _http = klien ?? http.Client();

  Uri _url(String path, [Map<String, String>? query]) =>
      Uri.parse('${server.replaceAll(RegExp(r'/+$'), '')}/api/v1/$path').replace(queryParameters: query);

  Map<String, String> get _header => {
        'Accept': 'application/json',
        if (token != null) 'Authorization': 'Token $token',
      };

  // ------------------------------------------------------------------
  // Dasar: GET / POST + penanganan error yang seragam
  // ------------------------------------------------------------------
  Future<dynamic> _kirim(Future<http.Response> Function() aksi) async {
    final http.Response r;
    try {
      r = await aksi().timeout(Config.batasWaktu);
    } on TimeoutException {
      throw ApiException('Server terlalu lama menjawab. Coba lagi sebentar lagi.');
    } on SocketException {
      throw ApiException('Tidak bisa terhubung ke server. Periksa koneksi internet.');
    } on http.ClientException {
      throw ApiException('Koneksi ke server terputus. Coba lagi.');
    }
    final teks = utf8.decode(r.bodyBytes);
    dynamic data;
    try {
      data = teks.isEmpty ? null : jsonDecode(teks);
    } on FormatException {
      data = null;
    }
    if (r.statusCode >= 200 && r.statusCode < 300) return data;
    throw ApiException(_pesanError(r.statusCode, data), kode: r.statusCode,
        bisaAntre: data is Map && data['bisa_antre'] == true, data: data is Map ? Map<String, dynamic>.from(data) : null);
  }

  String _pesanError(int kode, dynamic data) {
    if (data is Map) {
      if (data['detail'] != null) return data['detail'].toString();
      if (data['non_field_errors'] != null) return (data['non_field_errors'] as List).join(' ');
      if (data.isNotEmpty) {
        final pertama = data.values.first;
        return pertama is List ? pertama.join(' ') : pertama.toString();
      }
    }
    if (kode == 401) return 'Sesi login berakhir. Silakan masuk lagi.';
    if (kode == 403) return 'Akunmu tidak punya akses untuk ini.';
    if (kode == 429) return 'Terlalu banyak permintaan. Tunggu sebentar.';
    if (kode >= 500) return 'Server sedang bermasalah (error $kode). Coba lagi nanti.';
    return 'Permintaan gagal (error $kode).';
  }

  Future<dynamic> get(String path, [Map<String, String>? query]) =>
      _kirim(() => _http.get(_url(path, query), headers: _header));

  Future<dynamic> hapus(String path) => _kirim(() => _http.delete(_url(path), headers: _header));

  Future<dynamic> post(String path, [Map<String, dynamic>? body]) => _kirim(() => _http.post(_url(path),
      headers: {..._header, 'Content-Type': 'application/json'}, body: jsonEncode(body ?? {})));

  // ------------------------------------------------------------------
  // Akun
  // ------------------------------------------------------------------
  Future<String> login(String username, String password) async {
    final data = await post('token/', {'username': username, 'password': password});
    return data['token'];
  }

  Future<Pengguna> saya() async => Pengguna.fromJson(await get('saya/'));

  Future<void> keluar({String? tokenPerangkat}) => post('keluar/', {if (tokenPerangkat != null) 'token_perangkat': tokenPerangkat});

  Future<void> gantiPassword(String lama, String baru) => post('password/', {'lama': lama, 'baru': baru});

  Future<void> daftarPerangkat(String tokenFcm) => post('perangkat/', {'token': tokenFcm, 'platform': 'android'});

  Future<Map<String, dynamic>> versi() async => Map<String, dynamic>.from(await get('versi/'));

  // ------------------------------------------------------------------
  // Jadwal dan booking
  // ------------------------------------------------------------------
  static String tgl(DateTime d) =>
      '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

  Future<List<Booking>> jadwal(DateTime dari, DateTime sampai) async {
    final data = await get('jadwal/', {'dari': tgl(dari), 'sampai': tgl(sampai)});
    return [for (final b in data['jadwal']) Booking.fromJson(b)];
  }

  Future<(List<Booking>, bool)> riwayat(int halaman) async {
    final data = await get('riwayat/', {'halaman': '$halaman'});
    return ([for (final b in data['booking']) Booking.fromJson(b)], data['ada_lagi'] == true);
  }

  Future<List<Ruangan>> ruangKosong(DateTime tanggal, String mulai, String selesai, {int kapasitas = 0}) async {
    final data = await get('ruang-kosong/',
        {'tanggal': tgl(tanggal), 'mulai': mulai, 'selesai': selesai, 'kapasitas': '$kapasitas'});
    return [for (final r in data) Ruangan.fromJson(r)];
  }

  Future<List<KelasRingkas>> daftarKelas() async => [for (final k in await get('kelas/')) KelasRingkas.fromJson(k)];

  Future<List<Ruangan>> ruangan() async => [for (final r in await get('ruangan/')) Ruangan.fromJson(r)];

  /// Cari Ruang (v1.2). [jamMulai] kosong = semua waktu kosong; diisi = ruangan kosong mulai jam itu.
  Future<List<CelahKosong>> waktuKosong({required DateTime dari, DateTime? sampai, int durasi = 100, String? jamMulai,
      int? ruangan, String? gedung, int kapasitas = 0, String urut = 'awal'}) async {
    final data = await get('waktu-kosong/', {
      'dari': tgl(dari),
      if (sampai != null) 'sampai': tgl(sampai),
      'durasi': '$durasi',
      if (jamMulai != null) 'jam_mulai': jamMulai,
      if (ruangan != null) 'ruangan': '$ruangan',
      if (gedung != null) 'gedung': gedung,
      if (kapasitas > 0) 'kapasitas': '$kapasitas',
      'urut': urut,
    });
    return [for (final c in data) CelahKosong.fromJson(c)];
  }

  /// Pemakaian satu ruangan (untuk kalender ruangan).
  Future<List<Booking>> jadwalRuangan(int id, DateTime dari, DateTime sampai) async {
    final data = await get('ruangan/$id/jadwal/', {'dari': tgl(dari), 'sampai': tgl(sampai)});
    return [for (final b in data['jadwal']) Booking.fromJson(b)];
  }

  Future<Booking> buatBooking({required int ruangan, required DateTime tanggal, required String mulai,
      required String selesai, required String keperluan, int? mataKuliah, String? kelas,
      List<String> kelasTambahan = const [], bool antre = false}) async {
    final data = await post('booking/', {
      'ruangan': ruangan, 'tanggal': tgl(tanggal), 'jam_mulai': mulai, 'jam_selesai': selesai,
      'keperluan': keperluan, 'antre': antre, if (mataKuliah != null) 'mata_kuliah': mataKuliah,
      if (kelas != null) ...{'pemakai_tipe': 'KELAS', 'pemakai': kelas},
      if (kelasTambahan.isNotEmpty) 'kelas_tambahan': kelasTambahan,
    });
    return Booking.fromJson(data);
  }

  /// Mengembalikan pesan hasil dari server, misalnya "15 pertemuan diajukan, menunggu persetujuan admin."
  Future<String> buatJadwalTetap({required int ruangan, required DateTime mulaiTanggal, required String mulai,
      required String selesai, required String keperluan, int? jumlahMinggu, int? mataKuliah, String? kelas,
      List<String> kelasTambahan = const []}) async {
    final data = await post('jadwal-tetap/', {
      'ruangan': ruangan, 'tanggal_mulai': tgl(mulaiTanggal), 'jam_mulai': mulai, 'jam_selesai': selesai,
      'keperluan': keperluan, if (jumlahMinggu != null) 'jumlah_minggu': jumlahMinggu, if (mataKuliah != null) 'mata_kuliah': mataKuliah, if (kelas != null) 'kelas': kelas,
      if (kelasTambahan.isNotEmpty) 'kelas_tambahan': kelasTambahan,
    });
    return data['pesan'];
  }

  Future<void> batalBooking(int id, {String alasan = ''}) => post('booking/$id/batal/', {'alasan': alasan});

  // ------------------------------------------------------------------
  // Konsultasi
  // ------------------------------------------------------------------
  Future<List<SlotKonsultasi>> slotKonsultasi() async {
    final data = await get('konsultasi/');
    final daftar = data is Map ? data['results'] : data;   // API memakai paginasi bawaan DRF
    return [for (final s in daftar) SlotKonsultasi.fromJson(s)];
  }

  Future<List<SlotKonsultasi>> slotSaya() async => [for (final s in await get('konsultasi/saya/')) SlotKonsultasi.fromJson(s)];

  Future<String> bukaSlot(Map<String, dynamic> data) async => (await post('konsultasi/saya/', data))['pesan'];

  Future<List<Map<String, dynamic>>> pesertaSlot(int id) async =>
      [for (final p in await get('konsultasi/$id/')) Map<String, dynamic>.from(p)];

  Future<String> hapusSlot(int id) async => (await hapus('konsultasi/$id/'))['pesan'];

  Future<void> ambilKonsultasi(int id, {String kodeAkses = '', bool antre = false}) =>
      post('konsultasi/$id/ambil/', {'kode_akses': kodeAkses, 'antre': antre});

  // ------------------------------------------------------------------
  // Notifikasi
  // ------------------------------------------------------------------
  Future<List<Notifikasi>> notifikasi() async {
    final data = await get('notifikasi/');
    return [for (final n in data['notifikasi']) Notifikasi.fromJson(n)];
  }

  Future<void> tandaiNotifikasiDibaca() => post('notifikasi/');

  // ------------------------------------------------------------------
  // Asisten AI
  // ------------------------------------------------------------------
  Future<({List<PesanAI> pesan, bool aktif, String mode, List<String> contoh})> riwayatAsisten() async {
    final d = await get('asisten/');
    return (
      pesan: [for (final p in d['pesan']) PesanAI.fromJson(p)],
      aktif: d['aktif'] == true,
      mode: d['mode'] as String,
      contoh: [for (final c in (d['contoh'] as List? ?? [])) c.toString()],
    );
  }

  /// Kirim pesan; AI bekerja di latar server. Pantau dengan [statusAsisten].
  Future<void> kirimAsisten(String pesan, {List<File> berkas = const []}) async {
    final req = http.MultipartRequest('POST', _url('asisten/kirim/'))
      ..headers.addAll(_header)
      ..fields['pesan'] = pesan;
    for (final f in berkas) {
      req.files.add(await http.MultipartFile.fromPath('berkas', f.path));
    }
    await _kirim(() async => http.Response.fromStream(await _http.send(req)));
  }

  Future<({bool proses, DateTime? mulai, String galat, KuotaAI kuota})> statusAsisten() async {
    final d = await get('asisten/status/');
    return (
      proses: d['proses'] == true,
      mulai: d['mulai'] != null ? DateTime.parse(d['mulai']).toLocal() : null,
      galat: (d['galat_terakhir'] ?? '') as String,
      kuota: KuotaAI.fromJson(d['kuota']),
    );
  }

  Future<RencanaAI> prosesRencana(String id, bool setujui) async =>
      RencanaAI.fromJson(await post('asisten/rencana/$id/${setujui ? 'setujui' : 'batal'}/'));

  Future<void> gantiModeAi(String mode) => post('asisten/mode/', {'mode': mode});

  Future<void> hapusRiwayatAsisten() => post('asisten/hapus/');

  // ------------------------------------------------------------------
  // Admin
  // ------------------------------------------------------------------
  Future<RingkasanAdmin> ringkasanAdmin() async => RingkasanAdmin.fromJson(await get('admin/ringkasan/'));

  /// Sesi kuliah: [{kode, jam_mulai, jam_selesai}] untuk pilihan sesi di Cari Ruang.
  Future<List<Map<String, dynamic>>> jamKuliah() async =>
      [for (final j in await get('jam-kuliah/')) Map<String, dynamic>.from(j)];

  /// Isi satu kartu ringkasan admin: {judul, item: [{judul, sub, ket}]}.
  Future<Map<String, dynamic>> ringkasanDetail(String jenis, {DateTime? tanggal}) async =>
      Map<String, dynamic>.from(await get('admin/ringkasan/$jenis/',
          tanggal == null ? null : {'tanggal': tanggal.toIso8601String().substring(0, 10)}));

  Future<List<Pengajuan>> pengajuan() async => [for (final p in await get('admin/pengajuan/')) Pengajuan.fromJson(p)];

  Future<void> prosesPengajuan(String id, bool setujui, {String alasan = ''}) =>
      post('admin/pengajuan/$id/${setujui ? 'setujui' : 'tolak'}/', {'alasan': alasan});

  // ------------------------------------------------------------------
  // Data master (admin)
  // ------------------------------------------------------------------
  Future<List<Map<String, dynamic>>> masterEntitas() async =>
      [for (final e in await get('admin/master/')) Map<String, dynamic>.from(e)];

  Future<Map<String, dynamic>> masterDaftar(String slug,
          {String q = '', int halaman = 1, Map<String, String> saring = const {}, String? urut}) async =>
      Map<String, dynamic>.from(await get('admin/master/$slug/',
          {'q': q, 'halaman': '$halaman', ...saring, if (urut != null) 'urut': urut}));

  Future<Map<String, dynamic>> masterForm(String slug, int? id) async =>
      Map<String, dynamic>.from(await get(id == null ? 'admin/master/$slug/baru/' : 'admin/master/$slug/$id/'));

  Future<String> masterSimpan(String slug, int? id, Map<String, dynamic> data) async =>
      (await post(id == null ? 'admin/master/$slug/baru/' : 'admin/master/$slug/$id/', data))['pesan'];

  Future<String> masterHapus(String slug, int id) async => (await hapus('admin/master/$slug/$id/'))['pesan'];
}
