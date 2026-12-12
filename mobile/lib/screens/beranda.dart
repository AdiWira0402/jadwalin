import 'package:material_ui/material_ui.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../main.dart';
import '../models/peran.dart';
import '../services/push.dart';
import '../services/sesi.dart';
import 'admin.dart';
import 'asisten.dart';
import 'cari_ruang.dart';
import 'jadwal.dart';
import 'konsultasi.dart';
import 'notifikasi.dart';
import 'profil.dart';
import 'riwayat.dart';

/// Kerangka utama setelah login: menu bawah sesuai role (lihat models/peran.dart).
class BerandaScreen extends StatefulWidget {
  const BerandaScreen({super.key});

  @override
  State<BerandaScreen> createState() => _BerandaScreenState();
}

class _BerandaScreenState extends State<BerandaScreen> {
  int _indeks = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _setelahMasuk());
  }

  Future<void> _setelahMasuk() async {
    final sesi = context.read<Sesi>();
    PushService.saatDiketuk = () => navigatorKey.currentState
        ?.push(MaterialPageRoute(builder: (_) => const NotifikasiScreen()));
    sesi.tokenPerangkat = await PushService.daftarkan(sesi.api);
    await _cekUpdate(sesi);
  }

  /// Bandingkan versi aplikasi di HP dengan versi APK terbaru di server.
  Future<void> _cekUpdate(Sesi sesi) async {
    try {
      final info = await PackageInfo.fromPlatform();
      final v = await sesi.api.versi();
      final terbaru = (v['apk_versi'] ?? '').toString();
      final url = (v['apk_url'] ?? '').toString();
      if (url.isEmpty || !_lebihBaru(terbaru, info.version) || !mounted) return;
      showDialog(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('Versi baru tersedia'),
          content: Text('Jadwalin $terbaru sudah tersedia (punyamu ${info.version}).'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c), child: const Text('Nanti')),
            FilledButton(
              onPressed: () {
                Navigator.pop(c);
                launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
              },
              child: const Text('Unduh'),
            ),
          ],
        ),
      );
    } catch (_) {}
  }

  static bool _lebihBaru(String a, String b) {
    // Ambil angkanya saja: 'v.1.2.2' / 'v1.2.2' / '1.2.2' -> [1, 2, 2]
    List<int> angka(String v) => RegExp(r'\d+').allMatches(v).map((m) => int.parse(m.group(0)!)).toList();
    final x = angka(a), y = angka(b);
    for (var i = 0; i < 3; i++) {
      final p = i < x.length ? x[i] : 0, q = i < y.length ? y[i] : 0;
      if (p != q) return p > q;
    }
    return false;
  }

  Widget _layar(MenuTab tab) => switch (tab) {
        MenuTab.ringkasan => const RingkasanAdminScreen(),
        MenuTab.pengajuan => const PengajuanScreen(),
        MenuTab.jadwal => const JadwalScreen(),
        MenuTab.cariRuang => const CariRuangScreen(),
        MenuTab.konsultasi => const KonsultasiScreen(),
        MenuTab.asisten => const AsistenScreen(),
        MenuTab.riwayat => const RiwayatScreen(),
        MenuTab.profil => const ProfilScreen(),
      };

  @override
  Widget build(BuildContext context) {
    final pengguna = context.watch<Sesi>().pengguna!;
    final menu = Peran.dari(pengguna.role).menu;
    if (_indeks >= menu.length) _indeks = 0;
    return Scaffold(
      // IndexedStack: semua tab tetap hidup, jadi pindah tab tidak memuat ulang (dan chat AI tidak hilang).
      body: IndexedStack(index: _indeks, children: [for (final t in menu) _layar(t)]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _indeks,
        onDestinationSelected: (i) => setState(() => _indeks = i),
        destinations: [
          for (final t in menu)
            NavigationDestination(icon: Icon(t.ikon), selectedIcon: Icon(t.ikonAktif), label: t.label),
        ],
      ),
    );
  }
}

/// Ikon lonceng dengan angka notifikasi belum dibaca. Dipakai di AppBar setiap tab.
class TombolNotif extends StatelessWidget {
  const TombolNotif({super.key});

  @override
  Widget build(BuildContext context) {
    final jumlah = context.watch<Sesi>().pengguna?.notifBelumDibaca ?? 0;
    return IconButton(
      tooltip: 'Notifikasi',
      onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const NotifikasiScreen())),
      icon: Badge(isLabelVisible: jumlah > 0, label: Text('$jumlah'), child: const Icon(Icons.notifications_outlined)),
    );
  }
}
