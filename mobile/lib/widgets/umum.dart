import 'package:material_ui/material_ui.dart';

import '../services/api_client.dart';
import '../tema.dart';

/// Tampilan saat data kosong atau gagal dimuat, dengan tombol coba lagi.
class KeadaanKosong extends StatelessWidget {
  final IconData ikon;
  final String judul;
  final String? keterangan;
  final VoidCallback? cobaLagi;

  const KeadaanKosong({super.key, required this.ikon, required this.judul, this.keterangan, this.cobaLagi});

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Container(
              padding: const EdgeInsets.all(18),
              decoration: const BoxDecoration(color: Warna.biruMuda, shape: BoxShape.circle),
              child: Icon(ikon, size: 34, color: Warna.biru),
            ),
            const SizedBox(height: 14),
            Text(judul, textAlign: TextAlign.center, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            if (keterangan != null) ...[
              const SizedBox(height: 6),
              Text(keterangan!, textAlign: TextAlign.center, style: const TextStyle(color: Warna.redup)),
            ],
            if (cobaLagi != null) ...[
              const SizedBox(height: 14),
              OutlinedButton.icon(onPressed: cobaLagi, icon: const Icon(Icons.refresh), label: const Text('Coba lagi')),
            ],
          ]),
        ),
      );
}

/// Memuat data async dengan tampilan memuat / error / isi yang seragam.
/// Contoh: Pemuat(muat: () => api.riwayat(1), isi: (data) => ...)
class Pemuat<T> extends StatefulWidget {
  final Future<T> Function() muat;
  final Widget Function(BuildContext context, T data, Future<void> Function() muatUlang) isi;

  const Pemuat({super.key, required this.muat, required this.isi});

  @override
  State<Pemuat<T>> createState() => PemuatState<T>();
}

class PemuatState<T> extends State<Pemuat<T>> {
  late Future<T> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.muat();
  }

  Future<void> muatUlang() async {
    final f = widget.muat();
    setState(() {
      _future = f;
    });
    try {
      await f;
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return KeadaanKosong(
                ikon: Icons.cloud_off, judul: 'Gagal memuat', keterangan: '${snap.error}', cobaLagi: muatUlang);
          }
          return widget.isi(context, snap.data as T, muatUlang);
        },
      );
}

/// Pesan singkat di bawah layar.
void tampilkanPesan(BuildContext context, String pesan, {bool galat = false}) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(
      content: Text(pesan),
      behavior: SnackBarBehavior.floating,
      backgroundColor: galat ? Warna.merah : const Color(0xFF1F2937),
    ));
}

/// Jalankan aksi ke server; tampilkan pesan error kalau gagal. Mengembalikan true kalau berhasil.
Future<bool> jalankan(BuildContext context, Future<void> Function() aksi, {String? berhasil}) async {
  try {
    await aksi();
    if (berhasil != null && context.mounted) tampilkanPesan(context, berhasil);
    return true;
  } on ApiException catch (e) {
    if (context.mounted) tampilkanPesan(context, e.pesan, galat: true);
    return false;
  }
}

/// Lencana status kecil (Aktif, Menunggu, ...).
class Lencana extends StatelessWidget {
  final String teks;
  final Color warna;

  const Lencana(this.teks, {super.key, this.warna = Warna.redup});

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
        decoration: BoxDecoration(
          color: warna.withValues(alpha: .1),
          borderRadius: BorderRadius.circular(99),
          border: Border.all(color: warna.withValues(alpha: .3)),
        ),
        child: Text(teks, style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: warna)),
      );
}

/// Judul bagian kecil, misalnya "SENIN, 14 DES".
class JudulBagian extends StatelessWidget {
  final String teks;
  final Widget? kanan;
  const JudulBagian(this.teks, {super.key, this.kanan});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(4, 18, 4, 8),
        child: Row(children: [
          Expanded(
            child: Text(teks.toUpperCase(),
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: .6, color: Warna.redup)),
          ),
          ?kanan,
        ]),
      );
}
