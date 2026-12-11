import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/api_client.dart';
import '../services/sesi.dart';
import '../tema.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _username = TextEditingController();
  final _password = TextEditingController();
  bool _sembunyi = true;
  bool _memuat = false;
  String? _galat;

  Future<void> _masuk() async {
    if (_username.text.trim().isEmpty || _password.text.isEmpty) {
      setState(() => _galat = 'Isi username dan password.');
      return;
    }
    setState(() {
      _memuat = true;
      _galat = null;
    });
    try {
      await context.read<Sesi>().login(_username.text, _password.text);
    } on ApiException catch (e) {
      setState(() => _galat = e.kode == 400 ? 'Username atau password salah.' : e.pesan);
    } finally {
      if (mounted) setState(() => _memuat = false);
    }
  }

  /// Ketuk logo 5x untuk mengganti alamat server (khusus uji coba dengan server lokal).
  int _ketukLogo = 0;
  Future<void> _aturServer() async {
    final sesi = context.read<Sesi>();
    final ctrl = TextEditingController(text: sesi.api.server);
    final hasil = await showDialog<String>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Alamat server'),
        content: TextField(controller: ctrl, decoration: const InputDecoration(hintText: 'https://jadwalin-production-ed122807.up.railway.app')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, ''), child: const Text('Bawaan')),
          FilledButton(onPressed: () => Navigator.pop(c, ctrl.text), child: const Text('Simpan')),
        ],
      ),
    );
    if (hasil != null) await sesi.gantiServer(hasil);
  }

  @override
  Widget build(BuildContext context) {
    final sesi = context.watch<Sesi>();
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                GestureDetector(
                  onTap: () {
                    if (++_ketukLogo >= 5) {
                      _ketukLogo = 0;
                      _aturServer();
                    }
                  },
                  child: Image.asset('assets/logo.png', height: 84),
                ),
                const SizedBox(height: 14),
                const Text('Jadwalin', textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 28, fontWeight: FontWeight.w800)),
                const SizedBox(height: 4),
                const Text('Cek ruang kosong dan booking ruangan kampus',
                    textAlign: TextAlign.center, style: TextStyle(color: Warna.redup)),
                const SizedBox(height: 32),
                TextField(
                  controller: _username,
                  textInputAction: TextInputAction.next,
                  autofillHints: const [AutofillHints.username],
                  decoration: const InputDecoration(labelText: 'Username / NIM / NIP', prefixIcon: Icon(Icons.person_outline)),
                ),
                const SizedBox(height: 14),
                TextField(
                  controller: _password,
                  obscureText: _sembunyi,
                  onSubmitted: (_) => _masuk(),
                  autofillHints: const [AutofillHints.password],
                  decoration: InputDecoration(
                    labelText: 'Password',
                    prefixIcon: const Icon(Icons.lock_outline),
                    suffixIcon: IconButton(
                      icon: Icon(_sembunyi ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                      onPressed: () => setState(() => _sembunyi = !_sembunyi),
                    ),
                  ),
                ),
                if (_galat != null) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(color: const Color(0xFFFEE2E2), borderRadius: BorderRadius.circular(10)),
                    child: Text(_galat!, style: const TextStyle(color: Warna.merah)),
                  ),
                ],
                const SizedBox(height: 20),
                FilledButton(
                  onPressed: _memuat ? null : _masuk,
                  child: _memuat
                      ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white))
                      : const Text('Masuk', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                ),
                if (_memuat) ...[
                  const SizedBox(height: 10),
                  const Text('Kalau server baru bangun, masuk pertama bisa butuh hingga 1 menit.',
                      textAlign: TextAlign.center, style: TextStyle(color: Warna.redup, fontSize: 12.5)),
                ],
                const SizedBox(height: 12),
                TextButton(
                  onPressed: () => launchUrl(Uri.parse('${sesi.api.server}/akun/lupa-password/'),
                      mode: LaunchMode.externalApplication),
                  child: const Text('Lupa password? Hubungi admin'),
                ),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}
