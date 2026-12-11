import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/lainnya.dart';
import '../models/pengguna.dart';
import '../models/ruangan.dart';
import '../services/api_client.dart';
import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/umum.dart';
import 'beranda.dart';

String _jam(TimeOfDay t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

/// Cari Ruang dengan dua tab:
/// - Pilih Waktu   : waktu sudah diketahui -> ruangan mana yang kosong.
/// - Pilih Ruangan : ruangan/gedung sudah diketahui -> kapan kosongnya.
class CariRuangScreen extends StatelessWidget {
  const CariRuangScreen({super.key});

  @override
  Widget build(BuildContext context) => DefaultTabController(
        length: 2,
        child: Scaffold(
          appBar: AppBar(
            title: const Text('Cari Ruang'),
            actions: const [TombolNotif()],
            bottom: const TabBar(tabs: [
              Tab(icon: Icon(Icons.schedule), text: 'Pilih Waktu'),
              Tab(icon: Icon(Icons.meeting_room_outlined), text: 'Pilih Ruangan'),
            ]),
          ),
          body: const TabBarView(children: [_TabPilihWaktu(), _TabPilihRuangan()]),
        ),
      );
}

/// Tab 1: cari ruang kosong pada tanggal dan jam tertentu, lalu booking.
class _TabPilihWaktu extends StatefulWidget {
  const _TabPilihWaktu();

  @override
  State<_TabPilihWaktu> createState() => _TabPilihWaktuState();
}

class _TabPilihWaktuState extends State<_TabPilihWaktu> with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  DateTime _tanggal = DateTime.now();
  TimeOfDay _mulai = const TimeOfDay(hour: 8, minute: 0);
  TimeOfDay _selesai = const TimeOfDay(hour: 10, minute: 0);
  final _kapasitas = TextEditingController();
  Future<List<Ruangan>>? _hasil;

  void _cari() {
    if (_selesai.hour * 60 + _selesai.minute <= _mulai.hour * 60 + _mulai.minute) {
      tampilkanPesan(context, 'Jam selesai harus setelah jam mulai.', galat: true);
      return;
    }
    final hasil = context
        .read<Sesi>()
        .api
        .ruangKosong(_tanggal, _jam(_mulai), _jam(_selesai), kapasitas: int.tryParse(_kapasitas.text) ?? 0);
    setState(() {
      _hasil = hasil;
    });
  }

  Future<void> _pilihTanggal() async {
    final t = await showDatePicker(
        context: context,
        initialDate: _tanggal,
        firstDate: DateTime.now().subtract(const Duration(days: 1)),
        lastDate: DateTime.now().add(const Duration(days: 180)));
    if (t != null) setState(() => _tanggal = t);
  }

  Future<void> _pilihJam(bool mulai) async {
    final t = await showTimePicker(context: context, initialTime: mulai ? _mulai : _selesai,
        builder: (c, w) => MediaQuery(data: MediaQuery.of(c).copyWith(alwaysUse24HourFormat: true), child: w!));
    if (t != null) setState(() => mulai ? _mulai = t : _selesai = t);
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final pengguna = context.watch<Sesi>().pengguna!;
    return ListView(padding: const EdgeInsets.all(14), children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(children: [
              _Pilihan(ikon: Icons.event, label: 'Tanggal',
                  nilai: DateFormat('EEEE, d MMM yyyy', 'id').format(_tanggal), onTap: _pilihTanggal),
              const SizedBox(height: 10),
              Row(children: [
                Expanded(child: _Pilihan(ikon: Icons.schedule, label: 'Mulai', nilai: _jam(_mulai), onTap: () => _pilihJam(true))),
                const SizedBox(width: 10),
                Expanded(child: _Pilihan(ikon: Icons.schedule, label: 'Selesai', nilai: _jam(_selesai), onTap: () => _pilihJam(false))),
              ]),
              const SizedBox(height: 10),
              TextField(
                controller: _kapasitas,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Kapasitas minimal (opsional)', prefixIcon: Icon(Icons.groups_outlined)),
              ),
              const SizedBox(height: 14),
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(onPressed: _cari, icon: const Icon(Icons.search), label: const Text('Cari ruang kosong')),
              ),
            ]),
          ),
        ),
        if (_hasil != null)
          FutureBuilder<List<Ruangan>>(
            future: _hasil,
            builder: (context, snap) {
              if (snap.connectionState != ConnectionState.done) {
                return const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()));
              }
              if (snap.hasError) {
                return KeadaanKosong(ikon: Icons.cloud_off, judul: 'Gagal mencari', keterangan: '${snap.error}', cobaLagi: _cari);
              }
              final data = snap.data!;
              if (data.isEmpty) {
                return const KeadaanKosong(ikon: Icons.no_meeting_room, judul: 'Tidak ada ruang kosong',
                    keterangan: 'Coba jam atau tanggal lain.');
              }
              return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                JudulBagian('${data.length} ruang kosong'),
                for (final r in data)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: ListTile(
                        leading: const CircleAvatar(backgroundColor: Warna.biruMuda,
                            child: Icon(Icons.meeting_room_outlined, color: Warna.biru)),
                        title: Text(r.nama, style: const TextStyle(fontWeight: FontWeight.w600)),
                        subtitle: Text('${r.gedung} · ${r.kapasitas} kursi${r.fasilitas.isNotEmpty ? ' · ${r.fasilitas}' : ''}'),
                        trailing: pengguna.bolehBookingRuangan ? const Icon(Icons.chevron_right) : null,
                        onTap: !pengguna.bolehBookingRuangan
                            ? null
                            : () async {
                                final ok = await Navigator.push<bool>(context, MaterialPageRoute(
                                    builder: (_) => BookingFormScreen(ruangan: r, tanggal: _tanggal,
                                        mulai: _jam(_mulai), selesai: _jam(_selesai))));
                                if (ok == true) _cari();
                              },
                      ),
                    ),
                  ),
              ]);
            },
          ),
      ]);
  }
}

/// Tab 2: ruangan/gedung sudah diketahui, cari kapan kosongnya (bisa diurutkan).
class _TabPilihRuangan extends StatefulWidget {
  const _TabPilihRuangan();

  @override
  State<_TabPilihRuangan> createState() => _TabPilihRuanganState();
}

class _TabPilihRuanganState extends State<_TabPilihRuangan> with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  static const _durasi = {30: '30 menit', 60: '1 jam', 90: '1,5 jam', 120: '2 jam', 180: '3 jam', 240: '4 jam'};
  static const _urut = {'awal': 'Paling cepat', 'lama': 'Kosong paling lama', 'ruang': 'Per ruangan'};

  late final Future<List<Ruangan>> _semuaRuangan = context.read<Sesi>().api.ruangan();
  String? _gedung;
  int? _ruangan;
  DateTimeRange _rentang = DateTimeRange(start: DateTime.now(), end: DateTime.now().add(const Duration(days: 6)));
  int _menit = 60;
  String _urutan = 'awal';
  Future<List<CelahKosong>>? _hasil;

  void _cari() {
    if (_gedung == null && _ruangan == null) {
      tampilkanPesan(context, 'Pilih gedung atau ruangan dulu.', galat: true);
      return;
    }
    setState(() {
      _hasil = context.read<Sesi>().api.waktuKosong(
          ruangan: _ruangan, gedung: _gedung, dari: _rentang.start, sampai: _rentang.end, durasi: _menit, urut: _urutan);
    });
  }

  Future<void> _pilihRentang() async {
    final r = await showDateRangePicker(
        context: context,
        initialDateRange: _rentang,
        firstDate: DateTime.now().subtract(const Duration(days: 1)),
        lastDate: DateTime.now().add(const Duration(days: 180)));
    if (r == null) return;
    if (r.end.difference(r.start).inDays > 30) {
      if (mounted) tampilkanPesan(context, 'Rentang maksimal 31 hari.', galat: true);
      return;
    }
    setState(() => _rentang = r);
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final pengguna = context.watch<Sesi>().pengguna!;
    final fmt = DateFormat('d MMM', 'id');
    return ListView(padding: const EdgeInsets.all(14), children: [
      Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: FutureBuilder<List<Ruangan>>(
            future: _semuaRuangan,
            builder: (context, snap) {
              final semua = snap.data ?? <Ruangan>[];
              final gedung = {for (final r in semua) r.gedung}.toList()..sort();
              final ruangan = [for (final r in semua) if (_gedung == null || r.gedung == _gedung) r];
              return Column(children: [
                DropdownButtonFormField<String?>(
                  initialValue: _gedung,
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Gedung', prefixIcon: Icon(Icons.apartment)),
                  items: [
                    const DropdownMenuItem(value: null, child: Text('Pilih gedung')),
                    for (final g in gedung) DropdownMenuItem(value: g, child: Text(g)),
                  ],
                  onChanged: (v) => setState(() {
                    _gedung = v;
                    _ruangan = null;
                  }),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<int?>(
                  key: ValueKey(_gedung),
                  initialValue: _ruangan,
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Ruangan', prefixIcon: Icon(Icons.meeting_room_outlined)),
                  items: [
                    const DropdownMenuItem(value: null, child: Text('Semua ruangan di gedung')),
                    for (final r in ruangan)
                      DropdownMenuItem(value: r.id, child: Text('${r.nama} · ${r.kapasitas} kursi', overflow: TextOverflow.ellipsis)),
                  ],
                  onChanged: (v) => setState(() => _ruangan = v),
                ),
                const SizedBox(height: 10),
                _Pilihan(ikon: Icons.date_range, label: 'Rentang tanggal',
                    nilai: '${fmt.format(_rentang.start)} – ${fmt.format(_rentang.end)}', onTap: _pilihRentang),
                const SizedBox(height: 10),
                Row(children: [
                  Expanded(
                    child: DropdownButtonFormField<int>(
                      initialValue: _menit,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Butuh minimal'),
                      items: [for (final e in _durasi.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
                      onChanged: (v) => setState(() => _menit = v ?? 60),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      initialValue: _urutan,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Urutkan'),
                      items: [for (final e in _urut.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
                      onChanged: (v) {
                        setState(() => _urutan = v ?? 'awal');
                        if (_hasil != null) _cari();
                      },
                    ),
                  ),
                ]),
                const SizedBox(height: 14),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(onPressed: _cari, icon: const Icon(Icons.search), label: const Text('Cari waktu kosong')),
                ),
              ]);
            },
          ),
        ),
      ),
      if (_hasil != null)
        FutureBuilder<List<CelahKosong>>(
          future: _hasil,
          builder: (context, snap) {
            if (snap.connectionState != ConnectionState.done) {
              return const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()));
            }
            if (snap.hasError) {
              return KeadaanKosong(ikon: Icons.cloud_off, judul: 'Gagal mencari', keterangan: '${snap.error}', cobaLagi: _cari);
            }
            final data = snap.data!;
            if (data.isEmpty) {
              return const KeadaanKosong(ikon: Icons.event_busy, judul: 'Tidak ada waktu kosong',
                  keterangan: 'Coba rentang tanggal lain atau durasi lebih pendek.');
            }
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              JudulBagian('${data.length} waktu kosong'),
              for (final c in data)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Card(
                    child: ListTile(
                      leading: const CircleAvatar(backgroundColor: Warna.biruMuda,
                          child: Icon(Icons.event_available, color: Warna.biru)),
                      title: Text('${DateFormat('EEE, d MMM', 'id').format(c.tanggal)} · ${c.mulai}–${c.selesai}',
                          style: const TextStyle(fontWeight: FontWeight.w700)),
                      subtitle: Text('${c.ruangan.nama} · ${c.ruangan.gedung} · ${c.durasi}'),
                      trailing: pengguna.bolehBookingRuangan ? const Icon(Icons.chevron_right) : null,
                      onTap: !pengguna.bolehBookingRuangan
                          ? null
                          : () async {
                              final ok = await Navigator.push<bool>(context, MaterialPageRoute(
                                  builder: (_) => BookingFormScreen(ruangan: c.ruangan, tanggal: c.tanggal,
                                      mulai: c.mulai, selesai: c.selesaiUntuk(_menit))));
                              if (ok == true) _cari();
                            },
                    ),
                  ),
                ),
            ]);
          },
        ),
    ]);
  }
}

class _Pilihan extends StatelessWidget {
  final IconData ikon;
  final String label;
  final String nilai;
  final VoidCallback onTap;
  const _Pilihan({required this.ikon, required this.label, required this.nilai, required this.onTap});

  @override
  Widget build(BuildContext context) => InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: InputDecorator(
          decoration: InputDecoration(labelText: label, prefixIcon: Icon(ikon)),
          child: Text(nilai, style: const TextStyle(fontSize: 15)),
        ),
      );
}

/// Form booking: sekali pakai atau jadwal tetap mingguan.
class BookingFormScreen extends StatefulWidget {
  final Ruangan ruangan;
  final DateTime tanggal;
  final String mulai;
  final String selesai;
  const BookingFormScreen({super.key, required this.ruangan, required this.tanggal, required this.mulai, required this.selesai});

  @override
  State<BookingFormScreen> createState() => _BookingFormScreenState();
}

class _BookingFormScreenState extends State<BookingFormScreen> {
  final _keperluan = TextEditingController();
  final _minggu = TextEditingController();
  bool _tetap = false;
  MataKuliahTerkait? _mk;
  // Pilihan kelas bertingkat: Kelasku -> Kelas gabungan -> Kelas lain...
  String _pilihanKelas = 'KELASKU';
  KelasRingkas? _kelasLain;
  final List<KelasRingkas> _gabungan = [];

  /// Kode kelas utama yang dikirim ke server (null = server memakai bawaan akun).
  String? _kelasUtama(Pengguna p) => _pilihanKelas == 'LAIN' ? _kelasLain?.kode : (_mk?.kelas ?? p.kelas);

  Future<void> _pilihKelas({required bool banyak}) async {
    final hasil = await showModalBottomSheet<List<KelasRingkas>>(
      context: context,
      isScrollControlled: true,
      builder: (_) => PilihKelasSheet(banyak: banyak, awal: banyak ? _gabungan : [?_kelasLain]),
    );
    if (hasil == null) return;
    setState(() {
      if (banyak) {
        _gabungan
          ..clear()
          ..addAll(hasil);
      } else {
        _kelasLain = hasil.isEmpty ? null : hasil.first;
      }
    });
  }
  bool _memuat = false;

  Future<void> _simpan({bool antre = false}) async {
    if (_keperluan.text.trim().length < 3) {
      return tampilkanPesan(context, 'Keperluan wajib diisi (minimal 3 huruf).', galat: true);
    }
    final p = context.read<Sesi>().pengguna!;
    if (_pilihanKelas == 'LAIN' && _kelasLain == null) {
      return tampilkanPesan(context, 'Pilih kelasnya dulu.', galat: true);
    }
    if (_pilihanKelas == 'GABUNGAN' && _gabungan.isEmpty) {
      return tampilkanPesan(context, 'Pilih minimal satu kelas yang ikut digabung.', galat: true);
    }
    final tambahan = _pilihanKelas == 'GABUNGAN' ? [for (final k in _gabungan) k.kode] : <String>[];
    final api = context.read<Sesi>().api;
    setState(() => _memuat = true);
    try {
      String pesan;
      if (_tetap) {
        pesan = await api.buatJadwalTetap(
            ruangan: widget.ruangan.id, mulaiTanggal: widget.tanggal, mulai: widget.mulai, selesai: widget.selesai,
            keperluan: _keperluan.text.trim(), jumlahMinggu: int.tryParse(_minggu.text),
            mataKuliah: _mk?.mkId, kelas: _kelasUtama(p), kelasTambahan: tambahan);
      } else {
        final b = await api.buatBooking(
            ruangan: widget.ruangan.id, tanggal: widget.tanggal, mulai: widget.mulai, selesai: widget.selesai,
            keperluan: _keperluan.text.trim(), mataKuliah: _mk?.mkId,
            kelas: _pilihanKelas == 'KELASKU' ? _mk?.kelas : _kelasUtama(p), kelasTambahan: tambahan, antre: antre);
        pesan = b.status == 'ANTRE' ? 'Kamu masuk antrean ke-${b.posisiAntrean ?? '?'}.' : 'Booking tersimpan.';
      }
      if (!mounted) return;
      tampilkanPesan(context, pesan);
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _memuat = false);
      if (e.bisaAntre && !antre) {
        final ya = await showDialog<bool>(
          context: context,
          builder: (c) => AlertDialog(
            title: const Text('Ruangan sudah terisi'),
            content: Text('${e.pesan}\n\nMau masuk antrean? Kalau booking di depanmu batal, booking-mu otomatis aktif.'),
            actions: [
              TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Tidak')),
              FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Masuk antrean')),
            ],
          ),
        );
        if (ya == true) _simpan(antre: true);
      } else {
        tampilkanPesan(context, e.pesan, galat: true);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = context.watch<Sesi>().pengguna!;
    final r = widget.ruangan;
    final pilihanMk = p.role == 'DOSEN' ? p.mataKuliahTerkait : <MataKuliahTerkait>[];
    return Scaffold(
      appBar: AppBar(title: const Text('Booking ruangan')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Card(
          child: ListTile(
            leading: const Icon(Icons.meeting_room, color: Warna.biru),
            title: Text(r.nama, style: const TextStyle(fontWeight: FontWeight.w700)),
            subtitle: Text('${DateFormat('EEEE, d MMM yyyy', 'id').format(widget.tanggal)}\n'
                '${widget.mulai}–${widget.selesai} · ${r.kapasitas} kursi'),
            isThreeLine: true,
          ),
        ),
        const SizedBox(height: 16),
        TextField(
          controller: _keperluan,
          maxLength: 200,
          decoration: const InputDecoration(labelText: 'Keperluan', hintText: 'Contoh: Kuliah pengganti, rapat himpunan'),
        ),
        if (pilihanMk.isNotEmpty) ...[
          const SizedBox(height: 6),
          DropdownButtonFormField<MataKuliahTerkait?>(
            initialValue: _mk,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Mata kuliah & kelas (opsional)'),
            items: [
              const DropdownMenuItem(value: null, child: Text('Tidak terkait mata kuliah')),
              for (final m in pilihanMk) DropdownMenuItem(value: m, child: Text(m.label, overflow: TextOverflow.ellipsis)),
            ],
            onChanged: (v) => setState(() => _mk = v),
          ),
        ],
        if (p.role == 'DOSEN' || p.kelas != null || p.role == 'ADMIN') ...[
          const SizedBox(height: 10),
          const Text('Kelas yang memakai', style: TextStyle(fontWeight: FontWeight.w600)),
          const SizedBox(height: 6),
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'KELASKU', label: Text('Kelasku')),
              ButtonSegment(value: 'GABUNGAN', label: Text('Gabungan')),
              ButtonSegment(value: 'LAIN', label: Text('Kelas lain')),
            ],
            selected: {_pilihanKelas},
            onSelectionChanged: (v) => setState(() => _pilihanKelas = v.first),
          ),
          const SizedBox(height: 6),
          if (_pilihanKelas == 'KELASKU')
            Text(p.kelasTampil != null && pilihanMk.isEmpty ? 'Kelas ${p.kelasTampil}' : 'Kelas dari mata kuliah di atas (kalau dipilih).',
                style: const TextStyle(color: Warna.redup)),
          if (_pilihanKelas == 'GABUNGAN') ...[
            Text('Kelas utama: ${_mk?.kelasTampil ?? p.kelasTampil ?? 'pilih mata kuliah di atas'}',
                style: const TextStyle(color: Warna.redup)),
            Wrap(spacing: 6, runSpacing: 4, children: [
              for (final k in _gabungan) Chip(label: Text(k.nama), onDeleted: () => setState(() => _gabungan.remove(k))),
              ActionChip(avatar: const Icon(Icons.add, size: 18), label: const Text('Tambah kelas'),
                  onPressed: () => _pilihKelas(banyak: true)),
            ]),
          ],
          if (_pilihanKelas == 'LAIN')
            OutlinedButton.icon(
              onPressed: () => _pilihKelas(banyak: false),
              icon: const Icon(Icons.search),
              label: Text(_kelasLain?.nama ?? 'Pilih kelas...'),
            ),
        ],
        if (p.bolehBuatJadwalTetap) ...[
          const SizedBox(height: 10),
          Card(
            child: SwitchListTile(
              value: _tetap,
              onChanged: (v) => setState(() => _tetap = v),
              title: const Text('Jadwal tetap (setiap minggu)'),
              subtitle: Text(p.butuhPersetujuanJadwalTetap
                  ? 'Berulang setiap ${DateFormat('EEEE', 'id').format(widget.tanggal)}. Perlu persetujuan admin.'
                  : 'Berulang setiap ${DateFormat('EEEE', 'id').format(widget.tanggal)}.'),
            ),
          ),
          if (_tetap) ...[
            const SizedBox(height: 10),
            TextField(
              controller: _minggu,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(labelText: 'Jumlah minggu (1–24)', helperText: 'Kosongkan = sampai akhir semester'),
            ),
          ],
        ],
        const SizedBox(height: 22),
        FilledButton(
          onPressed: _memuat ? null : () => _simpan(),
          child: _memuat
              ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white))
              : Text(_tetap ? (p.butuhPersetujuanJadwalTetap ? 'Ajukan jadwal tetap' : 'Simpan jadwal tetap') : 'Booking sekarang'),
        ),
      ]),
    );
  }
}

/// Lembar bawah untuk mencari dan memilih kelas (satu atau beberapa).
class PilihKelasSheet extends StatefulWidget {
  final bool banyak;
  final List<KelasRingkas> awal;
  const PilihKelasSheet({super.key, required this.banyak, this.awal = const []});

  @override
  State<PilihKelasSheet> createState() => _PilihKelasSheetState();
}

class _PilihKelasSheetState extends State<PilihKelasSheet> {
  late final Future<List<KelasRingkas>> _semua = context.read<Sesi>().api.daftarKelas();
  late final Set<KelasRingkas> _pilih = {...widget.awal};
  String _cari = '';

  @override
  Widget build(BuildContext context) => SafeArea(
        child: SizedBox(
          height: MediaQuery.of(context).size.height * 0.75,
          child: Column(children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
              child: TextField(
                autofocus: true,
                decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Cari kelas, misal SI 2025'),
                onChanged: (v) => setState(() => _cari = v.toLowerCase()),
              ),
            ),
            Expanded(
              child: FutureBuilder<List<KelasRingkas>>(
                future: _semua,
                builder: (context, snap) {
                  if (!snap.hasData) {
                    return snap.hasError
                        ? Center(child: Text('${snap.error}'))
                        : const Center(child: CircularProgressIndicator());
                  }
                  final kata = _cari.split(' ').where((k) => k.isNotEmpty);
                  final data = [
                    for (final k in snap.data!)
                      if (kata.every((w) => '${k.kode} ${k.nama}'.toLowerCase().contains(w))) k
                  ];
                  return ListView(children: [
                    for (final k in data)
                      widget.banyak
                          ? CheckboxListTile(
                              value: _pilih.contains(k),
                              title: Text(k.nama),
                              subtitle: Text(k.kode),
                              onChanged: (v) => setState(() => v == true ? _pilih.add(k) : _pilih.remove(k)),
                            )
                          : ListTile(title: Text(k.nama), subtitle: Text(k.kode), onTap: () => Navigator.pop(context, [k])),
                  ]);
                },
              ),
            ),
            if (widget.banyak)
              Padding(
                padding: const EdgeInsets.all(12),
                child: SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: () => Navigator.pop(context, _pilih.toList()),
                    child: Text('Pilih ${_pilih.length} kelas'),
                  ),
                ),
              ),
          ]),
        ),
      );
}
