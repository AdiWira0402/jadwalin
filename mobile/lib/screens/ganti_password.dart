import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/umum.dart';

/// Ganti password. [awal] = tampil otomatis setelah login pertama (boleh dilewati, sama seperti web).
class GantiPasswordScreen extends StatefulWidget {
  final bool awal;
  final VoidCallback? saatLewati;
  const GantiPasswordScreen({super.key, this.awal = false, this.saatLewati});

  @override
  State<GantiPasswordScreen> createState() => _GantiPasswordScreenState();
}

class _GantiPasswordScreenState extends State<GantiPasswordScreen> {
  final _lama = TextEditingController();
  final _baru = TextEditingController();
  final _ulang = TextEditingController();
  bool _memuat = false;

  Future<void> _simpan() async {
    if (_baru.text.length < 6) return tampilkanPesan(context, 'Password baru minimal 6 karakter.', galat: true);
    if (_baru.text != _ulang.text) return tampilkanPesan(context, 'Ulangi password baru tidak sama.', galat: true);
    setState(() => _memuat = true);
    final sesi = context.read<Sesi>();
    final ok = await jalankan(context, () async {
      await sesi.api.gantiPassword(_lama.text, _baru.text);
      await sesi.segarkan();
    }, berhasil: 'Password baru tersimpan.');
    if (!mounted) return;
    setState(() => _memuat = false);
    if (ok && !widget.awal) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(widget.awal ? 'Ganti password awal' : 'Ganti password')),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          if (widget.awal)
            const Padding(
              padding: EdgeInsets.only(bottom: 16),
              child: Text('Password awalmu masih nomor induk. Ganti sekarang supaya akunmu aman.',
                  style: TextStyle(color: Warna.redup)),
            ),
          TextField(controller: _lama, obscureText: true, decoration: const InputDecoration(labelText: 'Password lama')),
          const SizedBox(height: 12),
          TextField(controller: _baru, obscureText: true, decoration: const InputDecoration(labelText: 'Password baru (min. 6 karakter)')),
          const SizedBox(height: 12),
          TextField(controller: _ulang, obscureText: true, decoration: const InputDecoration(labelText: 'Ulangi password baru')),
          const SizedBox(height: 20),
          FilledButton(onPressed: _memuat ? null : _simpan, child: const Text('Simpan password')),
          if (widget.awal) TextButton(onPressed: widget.saatLewati, child: const Text('Lewati dulu, ganti nanti')),
        ]),
      );
}
