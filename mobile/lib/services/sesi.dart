import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../config.dart';
import '../models/pengguna.dart';
import 'api_client.dart';

/// Menyimpan status login (token + data user) dan memberi tahu layar kalau berubah.
/// Dipakai lewat Provider: `context.watch<Sesi>()` / `context.read<Sesi>()`.
class Sesi extends ChangeNotifier {
  static const _kunciToken = 'token';
  static const _kunciServer = 'server';

  late ApiClient api;
  Pengguna? pengguna;
  bool siap = false; // sudah selesai membaca token tersimpan
  String? tokenPerangkat; // token push FCM HP ini

  bool get masuk => pengguna != null;

  /// Dipanggil sekali saat aplikasi dibuka: pakai token yang tersimpan kalau masih berlaku.
  Future<void> mulai() async {
    final pref = await SharedPreferences.getInstance();
    api = ApiClient(server: pref.getString(_kunciServer) ?? Config.serverDefault, token: pref.getString(_kunciToken));
    if (api.token != null) {
      try {
        pengguna = await api.saya();
      } on ApiException catch (e) {
        if (e.belumLogin) await _hapusToken();
        // error koneksi: tetap di layar login, user bisa mencoba lagi
      }
    }
    siap = true;
    notifyListeners();
  }

  Future<void> login(String username, String password) async {
    final token = await api.login(username.trim(), password);
    api.token = token;
    pengguna = await api.saya();
    final pref = await SharedPreferences.getInstance();
    await pref.setString(_kunciToken, token);
    notifyListeners();
  }

  /// Ambil ulang data user (misalnya setelah ganti password atau mode AI).
  Future<void> segarkan() async {
    pengguna = await api.saya();
    notifyListeners();
  }

  Future<void> keluar() async {
    try {
      await api.keluar(tokenPerangkat: tokenPerangkat);
    } on ApiException {
      // tetap keluar walaupun server tidak bisa dihubungi
    }
    await _hapusToken();
    pengguna = null;
    notifyListeners();
  }

  Future<void> _hapusToken() async {
    api.token = null;
    final pref = await SharedPreferences.getInstance();
    await pref.remove(_kunciToken);
  }

  /// Untuk uji coba dengan server lokal (misalnya Laragon lewat Tailscale).
  Future<void> gantiServer(String alamat) async {
    var a = alamat.trim();
    if (a.isEmpty) a = Config.serverDefault;
    if (!a.startsWith('http')) a = 'http://$a';
    api.server = a;
    final pref = await SharedPreferences.getInstance();
    await pref.setString(_kunciServer, a);
    notifyListeners();
  }
}
