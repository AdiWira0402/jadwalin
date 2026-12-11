import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/booking.dart';
import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/detail_booking.dart';
import '../widgets/kartu_booking.dart';
import '../widgets/umum.dart';
import 'beranda.dart';

/// Jadwal saya per minggu: kuliah, booking, dan konsultasi, dikelompokkan per hari.
class JadwalScreen extends StatefulWidget {
  const JadwalScreen({super.key});

  @override
  State<JadwalScreen> createState() => _JadwalScreenState();
}

class _JadwalScreenState extends State<JadwalScreen> {
  late DateTime _senin = _seninDari(DateTime.now());
  final _pemuat = GlobalKey<PemuatState<List<Booking>>>();

  static DateTime _seninDari(DateTime d) => DateTime(d.year, d.month, d.day).subtract(Duration(days: d.weekday - 1));

  void _geser(int minggu) {
    setState(() => _senin = _senin.add(Duration(days: 7 * minggu)));
    _pemuat.currentState?.muatUlang();
  }

  @override
  Widget build(BuildContext context) {
    final api = context.read<Sesi>().api;
    final minggu = _senin.add(const Duration(days: 6));
    final fmt = DateFormat('d MMM', 'id');
    final iniMingguIni = _senin == _seninDari(DateTime.now());
    return Scaffold(
      appBar: AppBar(title: const Text('Jadwal Saya'), actions: const [TombolNotif()]),
      body: Column(children: [
        Container(
          color: Colors.white,
          padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
          child: Row(children: [
            IconButton(onPressed: () => _geser(-1), icon: const Icon(Icons.chevron_left)),
            Expanded(
              child: Column(children: [
                Text('${fmt.format(_senin)} – ${fmt.format(minggu)} ${minggu.year}',
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                if (!iniMingguIni)
                  GestureDetector(
                    onTap: () => _geser(_seninDari(DateTime.now()).difference(_senin).inDays ~/ 7),
                    child: const Text('Kembali ke minggu ini', style: TextStyle(color: Warna.biru, fontSize: 12.5)),
                  )
                else
                  const Text('Minggu ini', style: TextStyle(color: Warna.redup, fontSize: 12.5)),
              ]),
            ),
            IconButton(onPressed: () => _geser(1), icon: const Icon(Icons.chevron_right)),
          ]),
        ),
        const Divider(height: 1),
        Expanded(
          child: Pemuat<List<Booking>>(
            key: _pemuat,
            muat: () => api.jadwal(_senin, minggu),
            isi: (context, data, muatUlang) {
              if (data.isEmpty) {
                return RefreshIndicator(
                  onRefresh: muatUlang,
                  child: ListView(children: const [
                    SizedBox(height: 80),
                    KeadaanKosong(ikon: Icons.event_available, judul: 'Tidak ada jadwal minggu ini',
                        keterangan: 'Jadwal kuliah, booking, dan konsultasimu akan tampil di sini.'),
                  ]),
                );
              }
              // kelompokkan per tanggal
              final perHari = <DateTime, List<Booking>>{};
              for (final b in data) {
                perHari.putIfAbsent(b.tanggal, () => []).add(b);
              }
              final hariIni = DateTime(DateTime.now().year, DateTime.now().month, DateTime.now().day);
              return RefreshIndicator(
                onRefresh: muatUlang,
                child: ListView(padding: const EdgeInsets.fromLTRB(14, 0, 14, 24), children: [
                  for (final e in perHari.entries) ...[
                    JudulBagian(DateFormat('EEEE, d MMM', 'id').format(e.key),
                        kanan: e.key == hariIni ? const Lencana('Hari ini', warna: Warna.biru) : null),
                    for (final b in e.value)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: KartuBooking(b, onTap: () async {
                          if (await tampilkanDetailBooking(context, b) == true) muatUlang();
                        }),
                      ),
                  ],
                ]),
              );
            },
          ),
        ),
      ]),
    );
  }
}
