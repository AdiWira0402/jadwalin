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
import 'jadwal.dart';

String _jam(TimeOfDay t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

/// Cari Ruang (v1.2): satu form ringkas.
/// - Jam mulai diisi  -> ruangan yang kosong mulai jam itu selama durasi.
/// - Jam mulai kosong -> semua waktu kosong (bisa dipersempit dengan gedung/ruangan/rentang tanggal).
/// Ikon kalender di setiap hasil membuka jadwal ruangan itu sebulan.
class CariRuangScreen extends StatefulWidget {
  const CariRuangScreen({super.key});

  @override
  State<CariRuangScreen> createState() => _CariRuangScreenState();
}

class _CariRuangScreenState extends State<CariRuangScreen> {
  static const _durasi = {30: '30 menit', 60: '1 jam', 90: '1,5 jam', 120: '2 jam', 150: '2,5 jam', 180: '3 jam',
      240: '4 jam'};
  static const _urut = {'awal': 'Tercepat', 'lama': 'Terlama', 'ruang': 'Ruangan'};

  late final Future<List<Ruangan>> _semuaRuangan =
      context.read<Sesi>().api.ruangan().catchError((_) => <Ruangan>[]);   // daftar pilihan saja, gagal = kosong
  DateTime _tanggal = DateTime.now();
  DateTime? _sampai;
  TimeOfDay? _jamMulai;
  int _menit = 120;
  // Sesi opsional: sesi mulai mengisi jam mulai, sesi selesai menentukan durasi.
  late final Future<List<Map<String, dynamic>>> _sesiKuliah =
      context.read<Sesi>().api.jamKuliah().catchError((_) => <Map<String, dynamic>>[]);
  String? _sesiMulai, _sesiSelesai;

  static int _keMenit(String j) => int.parse(j.substring(0, 2)) * 60 + int.parse(j.substring(3, 5));

  void _aturSesi(List<Map<String, dynamic>> semua, {String? mulai, String? selesai}) {
    setState(() {
      _sesiMulai = mulai;
      _sesiSelesai = selesai;
      if (mulai == null) {
        _sesiSelesai = null;
        return;
      }
      final a = semua.firstWhere((s) => s['kode'] == mulai);
      var b = semua.firstWhere((s) => s['kode'] == (selesai ?? mulai), orElse: () => a);
      if (_keMenit(b['jam_selesai']) <= _keMenit(a['jam_mulai'])) {
        b = a;
        _sesiSelesai = null;
      }
      _jamMulai = TimeOfDay(hour: _keMenit(a['jam_mulai']) ~/ 60, minute: _keMenit(a['jam_mulai']) % 60);
      _menit = _keMenit(b['jam_selesai']) - _keMenit(a['jam_mulai']);
    });
  }

  String _labelMenit(int m) {
    if (_durasi.containsKey(m)) return _durasi[m]!;
    final teks = '${m >= 60 ? '${m ~/ 60} jam ' : ''}${m % 60 > 0 ? '${m % 60} mnt' : ''}'.trim();
    return _sesiMulai == null ? teks : 'Sesi $_sesiMulai${_sesiSelesai != null && _sesiSelesai != _sesiMulai ? '-$_sesiSelesai' : ''} ($teks)';
  }
  String? _gedung;
  int? _ruangan;
  String _urutan = 'awal';
  final _kapasitas = TextEditingController();
  Future<List<CelahKosong>>? _hasil;

  void _cari() {
    setState(() {
      _hasil = context.read<Sesi>().api.waktuKosong(
            dari: _tanggal, sampai: _sampai, durasi: _menit, jamMulai: _jamMulai == null ? null : _jam(_jamMulai!),
            ruangan: _ruangan, gedung: _gedung, kapasitas: int.tryParse(_kapasitas.text) ?? 0, urut: _urutan);
    });
  }

  Future<void> _pilihTanggal({bool akhir = false}) async {
    final awal = akhir ? (_sampai ?? _tanggal) : _tanggal;
    final t = await showDatePicker(
        context: context,
        initialDate: awal,
        firstDate: akhir ? _tanggal : DateTime.now().subtract(const Duration(days: 1)),
        lastDate: akhir ? _tanggal.add(const Duration(days: 30)) : DateTime.now().add(const Duration(days: 180)));
    if (t == null) return;
    setState(() {
      if (akhir) {
        _sampai = t;
      } else {
        _tanggal = t;
        if (_sampai != null && (_sampai!.isBefore(t) || _sampai!.difference(t).inDays > 30)) _sampai = null;
      }
    });
  }

  Future<void> _pilihJam() async {
    final t = await showTimePicker(context: context, initialTime: _jamMulai ?? const TimeOfDay(hour: 7, minute: 30),
        builder: (c, w) => MediaQuery(data: MediaQuery.of(c).copyWith(alwaysUse24HourFormat: true), child: w!));
    if (t != null) {
      setState(() {
        _jamMulai = t;
        _sesiMulai = _sesiSelesai = null;
      });
    }
  }

  void _kalenderRuangan(Ruangan r, DateTime awal) => showModalBottomSheet(
        context: context,
        isScrollControlled: true,
        builder: (_) => KalenderBulanSheet(
          awal: awal,
          judul: '${r.nama} · ${r.gedung}',
          muat: (dari, sampai) => context.read<Sesi>().api.jadwalRuangan(r.id, dari, sampai),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final pengguna = context.watch<Sesi>().pengguna!;
    final fmt = DateFormat('EEE, d MMM', 'id');
    final adaFilter = _sampai != null || _gedung != null || _ruangan != null || _kapasitas.text.isNotEmpty;
    return Scaffold(
      appBar: AppBar(title: const Text('Cari Ruang'), actions: const [TombolNotif()]),
      body: ListView(padding: const EdgeInsets.all(14), children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(14, 14, 14, 6),
            child: Column(children: [
              _Pilihan(ikon: Icons.event, label: 'Tanggal', nilai: DateFormat('EEEE, d MMM yyyy', 'id').format(_tanggal),
                  onTap: _pilihTanggal),
              const SizedBox(height: 10),
              Row(children: [
                Expanded(
                  child: _Pilihan(
                    ikon: Icons.schedule,
                    label: 'Jam mulai',
                    nilai: _jamMulai == null ? 'Bebas' : _jam(_jamMulai!),
                    onTap: _pilihJam,
                    hapus: _jamMulai == null ? null : () => setState(() {
                      _jamMulai = null;
                      _sesiMulai = _sesiSelesai = null;
                    }),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: DropdownButtonFormField<int>(
                    key: ValueKey('durasi-$_menit-$_sesiMulai-$_sesiSelesai'),
                    initialValue: _menit,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Durasi', prefixIcon: Icon(Icons.timelapse)),
                    items: [
                      for (final m in {..._durasi.keys, _menit}.toList()..sort())
                        DropdownMenuItem(value: m, child: Text(_labelMenit(m), overflow: TextOverflow.ellipsis)),
                    ],
                    onChanged: (v) => setState(() {
                      _menit = v ?? 120;
                      _sesiMulai = _sesiSelesai = null;   // durasi diubah manual: tidak lagi mengikuti sesi
                    }),
                  ),
                ),
              ]),
              const SizedBox(height: 10),
              FutureBuilder<List<Map<String, dynamic>>>(
                future: _sesiKuliah,
                builder: (context, snap) {
                  final semua = snap.data ?? const <Map<String, dynamic>>[];
                  if (semua.isEmpty) return const SizedBox.shrink();
                  DropdownMenuItem<String?> item(Map<String, dynamic> s) => DropdownMenuItem(
                      value: s['kode'] as String, child: Text('${s['kode']}  ${s['jam_mulai']}', overflow: TextOverflow.ellipsis));
                  return Row(children: [
                    Expanded(
                      child: DropdownButtonFormField<String?>(
                        key: ValueKey('sesi-$_sesiMulai'),
                        initialValue: _sesiMulai,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Sesi mulai', prefixIcon: Icon(Icons.first_page)),
                        items: [const DropdownMenuItem(value: null, child: Text('Opsional')), for (final s in semua) item(s)],
                        onChanged: (v) => _aturSesi(semua, mulai: v, selesai: _sesiSelesai),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<String?>(
                        key: ValueKey('sesi-akhir-$_sesiMulai-$_sesiSelesai'),
                        initialValue: _sesiSelesai,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Sesi selesai', prefixIcon: Icon(Icons.last_page)),
                        items: [
                          const DropdownMenuItem(value: null, child: Text('Opsional')),
                          for (final s in semua)
                            if (_sesiMulai == null || _keMenit(s['jam_selesai']) > _keMenit(
                                semua.firstWhere((x) => x['kode'] == _sesiMulai)['jam_mulai']))
                              DropdownMenuItem(value: s['kode'] as String,
                                  child: Text('${s['kode']}  ${s['jam_selesai']}', overflow: TextOverflow.ellipsis)),
                        ],
                        onChanged: _sesiMulai == null ? null : (v) => _aturSesi(semua, mulai: _sesiMulai, selesai: v),
                      ),
                    ),
                  ]);
                },
              ),
              Theme(
                data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
                child: ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  childrenPadding: const EdgeInsets.only(bottom: 8),
                  initiallyExpanded: adaFilter,
                  leading: const Icon(Icons.tune, color: Warna.biru),
                  title: Text(adaFilter ? 'Filter lainnya (aktif)' : 'Filter lainnya',
                      style: const TextStyle(color: Warna.biru, fontWeight: FontWeight.w600, fontSize: 14)),
                  children: [
                    const SizedBox(height: 8), // ruang untuk label yang melayang supaya tidak terpotong
                    _Pilihan(
                      ikon: Icons.date_range,
                      label: 'Sampai tanggal',
                      nilai: _sampai == null ? 'Opsional' : fmt.format(_sampai!),
                      onTap: () => _pilihTanggal(akhir: true),
                      hapus: _sampai == null ? null : () => setState(() => _sampai = null),
                    ),
                    const SizedBox(height: 10),
                    FutureBuilder<List<Ruangan>>(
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
                              const DropdownMenuItem(value: null, child: Text('Semua gedung')),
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
                              const DropdownMenuItem(value: null, child: Text('Semua ruangan')),
                              for (final r in ruangan)
                                DropdownMenuItem(value: r.id, child: Text('${r.nama} · ${r.kapasitas} kursi', overflow: TextOverflow.ellipsis)),
                            ],
                            onChanged: (v) => setState(() => _ruangan = v),
                          ),
                        ]);
                      },
                    ),
                    const SizedBox(height: 10),
                    Row(children: [
                      Expanded(
                        child: TextField(
                          controller: _kapasitas,
                          keyboardType: TextInputType.number,
                          decoration: const InputDecoration(labelText: 'Kapasitas', hintText: 'min.', prefixIcon: Icon(Icons.groups_outlined)),
                          onChanged: (_) => setState(() {}),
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
                  ],
                ),
              ),
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(onPressed: _cari, icon: const Icon(Icons.search), label: const Text('Cari')),
              ),
              const SizedBox(height: 8),
            ]),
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
                return const KeadaanKosong(ikon: Icons.no_meeting_room, judul: 'Tidak ada yang kosong',
                    keterangan: 'Coba jam lain, durasi lebih pendek, atau tambah rentang tanggal.');
              }
              return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                JudulBagian(_jamMulai != null
                    ? '${data.length} ruangan kosong mulai ${_jam(_jamMulai!)}'
                    : '${data.length} waktu kosong'),
                for (final c in data)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: ListTile(
                        contentPadding: const EdgeInsets.only(left: 14, right: 4),
                        leading: const CircleAvatar(backgroundColor: Warna.biruMuda,
                            child: Icon(Icons.meeting_room_outlined, color: Warna.biru)),
                        title: Text('${c.ruangan.nama} · ${c.ruangan.kapasitas} kursi',
                            style: const TextStyle(fontWeight: FontWeight.w700)),
                        subtitle: Text('${fmt.format(c.tanggal)} · kosong ${c.mulai}–${c.selesai}\n${c.ruangan.gedung}'),
                        isThreeLine: true,
                        trailing: IconButton(
                          tooltip: 'Jadwal ruangan ini',
                          icon: const Icon(Icons.calendar_month, color: Warna.biru),
                          onPressed: () => _kalenderRuangan(c.ruangan, c.tanggal),
                        ),
                        onTap: !pengguna.bolehBookingRuangan
                            ? () => _kalenderRuangan(c.ruangan, c.tanggal)
                            : () async {
                                final ok = await Navigator.push<bool>(context, MaterialPageRoute(
                                    builder: (_) => BookingFormScreen(ruangan: c.ruangan, tanggal: c.tanggal,
                                        mulai: c.usulMulai, selesai: c.usulSelesai)));
                                if (ok == true) _cari();
                              },
                      ),
                    ),
                  ),
              ]);
            },
          ),
      ]),
    );
  }
}

class _Pilihan extends StatelessWidget {
  final IconData ikon;
  final String label;
  final String nilai;
  final VoidCallback onTap;
  final VoidCallback? hapus; // tombol x untuk mengosongkan isian opsional
  const _Pilihan({required this.ikon, required this.label, required this.nilai, required this.onTap, this.hapus});

  @override
  Widget build(BuildContext context) => InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: InputDecorator(
          decoration: InputDecoration(
            labelText: label,
            prefixIcon: Icon(ikon),
            suffixIcon: hapus == null ? null : IconButton(icon: const Icon(Icons.close, size: 18), onPressed: hapus),
          ),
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
  int? _mkId;          // mata kuliah (opsional, khusus dosen)
  String? _kelasku;    // kode kelas dari 'Kelasku' (dosen: salah satu kelas yang diampu)
  bool _ubahKelas = false;
  // Pilihan kelas bertingkat: Kelasku -> Kelas gabungan -> Kelas lain...
  String _pilihanKelas = 'KELASKU';
  KelasRingkas? _kelasLain;
  final List<KelasRingkas> _gabungan = [];

  /// Kode kelas utama yang dikirim ke server (null = server memakai bawaan akun).
  String? _kelasUtama(Pengguna p) => _pilihanKelas == 'LAIN' ? _kelasLain?.kode : (_kelasku ?? p.kelas);

  /// Kelas yang diampu dosen (kode -> nama tampil), kalau mata kuliah dipilih hanya kelas untuk MK itu.
  Map<String, String> _kelasDiampu(Pengguna p) => {
        for (final m in p.mataKuliahTerkait)
          if (m.kelas != null && (_mkId == null || m.mkId == _mkId)) m.kelas!: m.kelasTampil ?? m.kelas!,
      };

  void _gantiMk(Pengguna p, int? id) {
    setState(() {
      _mkId = id;
      final kelas = _kelasDiampu(p);
      if (!kelas.containsKey(_kelasku)) _kelasku = kelas.length == 1 ? kelas.keys.first : null;
      _ubahKelas = false;
    });
  }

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
    if (_pilihanKelas == 'GABUNGAN' && _kelasUtama(p) == null) {
      return tampilkanPesan(context, 'Pilih kelas utama dulu.', galat: true);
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
            mataKuliah: _mkId, kelas: _kelasUtama(p), kelasTambahan: tambahan);
      } else {
        final b = await api.buatBooking(
            ruangan: widget.ruangan.id, tanggal: widget.tanggal, mulai: widget.mulai, selesai: widget.selesai,
            keperluan: _keperluan.text.trim(), mataKuliah: _mkId,
            kelas: _kelasUtama(p), kelasTambahan: tambahan, antre: antre);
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
          DropdownButtonFormField<int?>(
            initialValue: _mkId,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Mata kuliah (opsional)'),
            items: [
              const DropdownMenuItem(value: null, child: Text('Tidak terkait mata kuliah')),
              for (final e in {for (final m in pilihanMk) m.mkId: m.mataKuliah}.entries)
                DropdownMenuItem(value: e.key, child: Text(e.value, overflow: TextOverflow.ellipsis)),
            ],
            onChanged: (v) => _gantiMk(p, v),
          ),
        ],
        if (p.role == 'DOSEN' || p.kelas != null || p.role == 'ADMIN') ...[
          const SizedBox(height: 10),
          // Mata kuliah sudah menentukan kelasnya (hanya 1 kelas diampu): cukup tampilkan, tidak perlu isi lagi.
          if (_mkId != null && _kelasDiampu(p).length == 1 && !_ubahKelas)
            Card(
              color: Warna.biruMuda,
              child: ListTile(
                dense: true,
                leading: const Icon(Icons.groups_outlined, color: Warna.biru),
                title: Text('Kelas ${_kelasDiampu(p).values.first}'),
                subtitle: const Text('Otomatis dari mata kuliah'),
                trailing: TextButton(onPressed: () => setState(() => _ubahKelas = true), child: const Text('Ubah')),
              ),
            )
          else ...[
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
            const SizedBox(height: 8),
            if (_pilihanKelas != 'LAIN' && p.role == 'DOSEN')
              DropdownButtonFormField<String?>(
                key: ValueKey('kelasku-$_mkId'),
                initialValue: _kelasku,
                isExpanded: true,
                decoration: InputDecoration(labelText: _pilihanKelas == 'GABUNGAN' ? 'Kelas utama' : 'Kelasku'),
                items: [
                  const DropdownMenuItem(value: null, child: Text('Pilih kelas yang diampu')),
                  for (final e in _kelasDiampu(p).entries) DropdownMenuItem(value: e.key, child: Text(e.value)),
                ],
                onChanged: (v) => setState(() => _kelasku = v),
              )
            else if (_pilihanKelas != 'LAIN')
              Text(p.kelasTampil != null ? 'Kelas ${p.kelasTampil}' : 'Tidak ada kelas',
                  style: const TextStyle(color: Warna.redup)),
            if (_pilihanKelas == 'GABUNGAN')
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Wrap(spacing: 6, runSpacing: 4, children: [
                  for (final k in _gabungan) Chip(label: Text(k.nama), onDeleted: () => setState(() => _gabungan.remove(k))),
                  ActionChip(avatar: const Icon(Icons.add, size: 18), label: const Text('Tambah kelas'),
                      onPressed: () => _pilihKelas(banyak: true)),
                ]),
              ),
            if (_pilihanKelas == 'LAIN')
              OutlinedButton.icon(
                onPressed: () => _pilihKelas(banyak: false),
                icon: const Icon(Icons.search),
                label: Text(_kelasLain?.nama ?? 'Pilih kelas...'),
              ),
          ],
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
