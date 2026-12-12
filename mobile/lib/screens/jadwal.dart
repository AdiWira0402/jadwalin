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
      appBar: AppBar(title: const Text('Jadwal Saya'), actions: [
        IconButton(
          tooltip: 'Kalender bulanan',
          icon: const Icon(Icons.calendar_month),
          onPressed: () async {
            final pilih = await showModalBottomSheet<DateTime>(
              context: context,
              isScrollControlled: true,
              builder: (_) => KalenderBulanSheet(awal: _senin),
            );
            if (pilih != null) _geser(_seninDari(pilih).difference(_senin).inDays ~/ 7);
            _pemuat.currentState?.muatUlang();
          },
        ),
        const TombolNotif(),
      ]),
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

/// Popup kalender satu bulan. Tanggal yang punya jadwal diberi titik berwarna;
/// ketuk tanggal untuk melihat jadwalnya. "Buka minggu ini" memindahkan daftar mingguan ke minggu itu.
class KalenderBulanSheet extends StatefulWidget {
  final DateTime awal;

  /// Judul di atas kalender (misalnya nama ruangan). Kosong = kalender jadwal saya.
  final String? judul;

  /// Sumber data. Kosong = jadwal milik user. Dipakai ulang untuk kalender ruangan di Cari Ruang.
  final Future<List<Booking>> Function(DateTime dari, DateTime sampai)? muat;
  const KalenderBulanSheet({super.key, required this.awal, this.judul, this.muat});

  @override
  State<KalenderBulanSheet> createState() => _KalenderBulanSheetState();
}

class _KalenderBulanSheetState extends State<KalenderBulanSheet> {
  late DateTime _bulan = DateTime(widget.awal.year, widget.awal.month);
  late DateTime _dipilih = DateTime(DateTime.now().year, DateTime.now().month, DateTime.now().day);
  Future<Map<DateTime, List<Booking>>>? _data;

  @override
  void initState() {
    super.initState();
    _muat();
  }

  void _muat() {
    final akhir = DateTime(_bulan.year, _bulan.month + 1, 0);
    final muat = widget.muat ?? context.read<Sesi>().api.jadwal;
    _data = muat(_bulan, akhir).then((daftar) {
      final hasil = <DateTime, List<Booking>>{};
      for (final b in daftar) {
        if (b.status == 'DIBATALKAN' || b.status == 'DITOLAK') continue;
        hasil.putIfAbsent(DateTime(b.tanggal.year, b.tanggal.month, b.tanggal.day), () => []).add(b);
      }
      return hasil;
    });
  }

  void _gantiBulan(int n) => setState(() {
        _bulan = DateTime(_bulan.year, _bulan.month + n);
        _dipilih = _bulan;
        _muat();
      });

  @override
  Widget build(BuildContext context) {
    final hariIni = DateTime(DateTime.now().year, DateTime.now().month, DateTime.now().day);
    final kosongDepan = _bulan.weekday - 1; // Senin = kolom pertama
    final jumlahHari = DateTime(_bulan.year, _bulan.month + 1, 0).day;
    return SafeArea(
      child: SizedBox(
        height: MediaQuery.of(context).size.height * 0.85,
        child: FutureBuilder<Map<DateTime, List<Booking>>>(
          future: _data,
          builder: (context, snap) {
            final data = snap.data ?? {};
            final acara = data[_dipilih] ?? [];
            return Column(children: [
              if (widget.judul != null)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Text(widget.judul!, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 17)),
                ),
              Row(children: [
                IconButton(onPressed: () => _gantiBulan(-1), icon: const Icon(Icons.chevron_left)),
                Expanded(
                  child: Text(DateFormat('MMMM yyyy', 'id').format(_bulan), textAlign: TextAlign.center,
                      style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                ),
                IconButton(onPressed: () => _gantiBulan(1), icon: const Icon(Icons.chevron_right)),
              ]),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 8),
                child: Row(children: [
                  for (final h in const ['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min'])
                    Expanded(child: Text(h, textAlign: TextAlign.center,
                        style: const TextStyle(color: Warna.redup, fontSize: 12, fontWeight: FontWeight.w600))),
                ]),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 8),
                child: GridView.count(
                  crossAxisCount: 7,
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  childAspectRatio: 1.05,
                  children: [
                    for (var i = 0; i < kosongDepan; i++) const SizedBox(),
                    for (var d = 1; d <= jumlahHari; d++) _sel(DateTime(_bulan.year, _bulan.month, d), data, hariIni),
                  ],
                ),
              ),
              if (snap.connectionState != ConnectionState.done) const LinearProgressIndicator(),
              const Divider(height: 1),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 10, 8, 4),
                child: Row(children: [
                  Expanded(
                    child: Text(DateFormat('EEEE, d MMMM', 'id').format(_dipilih),
                        style: const TextStyle(fontWeight: FontWeight.w700)),
                  ),
                  if (widget.muat == null)
                    TextButton(onPressed: () => Navigator.pop(context, _dipilih), child: const Text('Buka minggu ini')),
                ]),
              ),
              Expanded(
                child: snap.hasError
                    ? Center(child: Text('${snap.error}'))
                    : acara.isEmpty
                        ? const Center(child: Text('Tidak ada jadwal.', style: TextStyle(color: Warna.redup)))
                        : ListView(padding: const EdgeInsets.fromLTRB(14, 0, 14, 16), children: [
                            for (final b in acara)
                              Padding(
                                padding: const EdgeInsets.only(bottom: 8),
                                child: KartuBooking(b, onTap: () async {
                                  if (await tampilkanDetailBooking(context, b) == true) setState(_muat);
                                }),
                              ),
                          ]),
              ),
            ]);
          },
        ),
      ),
    );
  }

  Widget _sel(DateTime t, Map<DateTime, List<Booking>> data, DateTime hariIni) {
    final dipilih = t == _dipilih;
    final acara = data[t] ?? const <Booking>[];
    final warna = {for (final b in acara) Warna.untukBooking(b.jenis, b.status)}.take(3);
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: () => setState(() => _dipilih = t),
      child: Container(
        margin: const EdgeInsets.all(2),
        decoration: BoxDecoration(
          color: dipilih ? Warna.biru : null,
          borderRadius: BorderRadius.circular(10),
          border: t == hariIni && !dipilih ? Border.all(color: Warna.biru) : null,
        ),
        child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
          Text('${t.day}', style: TextStyle(
              fontWeight: FontWeight.w600,
              color: dipilih ? Colors.white : (t.weekday == DateTime.sunday ? Warna.merah : null))),
          const SizedBox(height: 3),
          Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            for (final w in warna)
              Container(
                width: 5, height: 5, margin: const EdgeInsets.symmetric(horizontal: 1),
                decoration: BoxDecoration(color: dipilih ? Colors.white : w, shape: BoxShape.circle),
              ),
          ]),
        ]),
      ),
    );
  }
}
