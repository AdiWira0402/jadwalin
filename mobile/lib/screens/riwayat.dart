import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/booking.dart';
import '../services/api_client.dart';
import '../services/sesi.dart';
import '../widgets/detail_booking.dart';
import '../widgets/kartu_booking.dart';
import '../widgets/umum.dart';
import 'beranda.dart';

/// Semua booking yang pernah dibuat user, terbaru dulu. Halaman berikutnya dimuat saat digulir ke bawah.
class RiwayatScreen extends StatefulWidget {
  final bool denganAppBarKembali;
  const RiwayatScreen({super.key, this.denganAppBarKembali = false});

  @override
  State<RiwayatScreen> createState() => _RiwayatScreenState();
}

class _RiwayatScreenState extends State<RiwayatScreen> {
  final List<Booking> _data = [];
  int _halaman = 0;
  bool _adaLagi = true;
  bool _memuat = false;
  String? _galat;

  @override
  void initState() {
    super.initState();
    _muatBerikutnya();
  }

  Future<void> _muatUlang() async {
    setState(() {
      _data.clear();
      _halaman = 0;
      _adaLagi = true;
    });
    await _muatBerikutnya();
  }

  Future<void> _muatBerikutnya() async {
    if (_memuat || !_adaLagi) return;
    setState(() {
      _memuat = true;
      _galat = null;
    });
    try {
      final (data, adaLagi) = await context.read<Sesi>().api.riwayat(_halaman + 1);
      setState(() {
        _data.addAll(data);
        _halaman++;
        _adaLagi = adaLagi;
      });
    } on ApiException catch (e) {
      setState(() => _galat = e.pesan);
    } finally {
      if (mounted) setState(() => _memuat = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    Widget isi;
    if (_data.isEmpty && _memuat) {
      isi = const Center(child: CircularProgressIndicator());
    } else if (_data.isEmpty && _galat != null) {
      isi = KeadaanKosong(ikon: Icons.cloud_off, judul: 'Gagal memuat', keterangan: _galat, cobaLagi: _muatUlang);
    } else if (_data.isEmpty) {
      isi = const KeadaanKosong(ikon: Icons.history, judul: 'Belum ada riwayat booking');
    } else {
      isi = RefreshIndicator(
        onRefresh: _muatUlang,
        child: NotificationListener<ScrollNotification>(
          onNotification: (n) {
            if (n.metrics.pixels > n.metrics.maxScrollExtent - 300) _muatBerikutnya();
            return false;
          },
          child: ListView.builder(
            padding: const EdgeInsets.all(14),
            itemCount: _data.length + 1,
            itemBuilder: (_, i) {
              if (i == _data.length) {
                return Padding(
                  padding: const EdgeInsets.all(16),
                  child: Center(child: _memuat ? const CircularProgressIndicator() : const SizedBox()),
                );
              }
              return Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: KartuBooking(_data[i], tampilTanggal: true, onTap: () async {
                  if (await tampilkanDetailBooking(context, _data[i]) == true) _muatUlang();
                }),
              );
            },
          ),
        ),
      );
    }
    return Scaffold(
      appBar: AppBar(
        title: const Text('Riwayat Booking'),
        automaticallyImplyLeading: widget.denganAppBarKembali,
        actions: const [TombolNotif()],
      ),
      body: isi,
    );
  }
}
