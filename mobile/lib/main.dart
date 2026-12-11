import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'screens/beranda.dart';
import 'screens/ganti_password.dart';
import 'screens/login.dart';
import 'services/push.dart';
import 'services/sesi.dart';
import 'tema.dart';

/// Kunci navigator global: dipakai saat notifikasi push diketuk (membuka layar dari luar widget).
final navigatorKey = GlobalKey<NavigatorState>();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await initializeDateFormatting('id');   // nama hari/bulan dalam Bahasa Indonesia
  await PushService.mulai();
  final sesi = Sesi();
  sesi.mulai();
  runApp(ChangeNotifierProvider.value(value: sesi, child: const JadwalinApp()));
}

class JadwalinApp extends StatelessWidget {
  const JadwalinApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Jadwalin',
      navigatorKey: navigatorKey,
      debugShowCheckedModeBanner: false,
      theme: temaJadwalin(),
      home: const _Gerbang(),
    );
  }
}

/// Menentukan layar pertama: memuat -> login -> (ganti password) -> beranda.
class _Gerbang extends StatefulWidget {
  const _Gerbang();

  @override
  State<_Gerbang> createState() => _GerbangState();
}

class _GerbangState extends State<_Gerbang> {
  bool _lewatiGantiPassword = false;

  @override
  Widget build(BuildContext context) {
    final sesi = context.watch<Sesi>();
    if (!sesi.siap) return const _LayarMuat();
    if (!sesi.masuk) return const LoginScreen();
    if (sesi.pengguna!.wajibGantiPassword && !_lewatiGantiPassword) {
      return GantiPasswordScreen(awal: true, saatLewati: () => setState(() => _lewatiGantiPassword = true));
    }
    return const BerandaScreen();
  }
}

class _LayarMuat extends StatelessWidget {
  const _LayarMuat();

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Colors.white,
        body: Center(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Image.asset('assets/logo.png', width: 88),
            const SizedBox(height: 16),
            const Text('Jadwalin', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
            const SizedBox(height: 24),
            const SizedBox(width: 26, height: 26, child: CircularProgressIndicator(strokeWidth: 3)),
          ]),
        ),
      );
}
