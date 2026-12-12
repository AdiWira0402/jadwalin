import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/lainnya.dart';
import '../services/api_client.dart';
import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/umum.dart';
import 'beranda.dart';

/// Daftar slot konsultasi dosen yang akan datang. Mahasiswa bisa mengambil slot (pakai kode akses kalau ada).
class KonsultasiScreen extends StatelessWidget {
  const KonsultasiScreen({super.key});

  Future<void> _ambil(BuildContext context, SlotKonsultasi s, Future<void> Function() muatUlang) async {
    final api = context.read<Sesi>().api;
    final kode = TextEditingController();
    final ya = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text('Ambil slot ${s.jamMulai}–${s.jamSelesai}?'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('${s.dosen}\n${DateFormat('EEEE, d MMM yyyy', 'id').format(s.tanggal)} · ${s.lokasi}'),
          const SizedBox(height: 12),
          TextField(controller: kode, decoration: const InputDecoration(labelText: 'Kode akses (kalau diminta dosen)')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Batal')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Ambil')),
        ],
      ),
    );
    if (ya != true || !context.mounted) return;
    try {
      await api.ambilKonsultasi(s.id, kodeAkses: kode.text);
      if (context.mounted) tampilkanPesan(context, 'Slot konsultasi berhasil diambil.');
    } on ApiException catch (e) {
      if (!context.mounted) return;
      if (e.bisaAntre) {
        await api.ambilKonsultasi(s.id, kodeAkses: kode.text, antre: true);
        if (context.mounted) tampilkanPesan(context, 'Slot penuh, kamu masuk antrean.');
      } else {
        tampilkanPesan(context, e.pesan, galat: true);
      }
    }
    muatUlang();
  }

  @override
  Widget build(BuildContext context) {
    final sesi = context.watch<Sesi>();
    if (sesi.pengguna!.role == 'DOSEN') return const _KonsultasiDosen();
    return Scaffold(
      appBar: AppBar(title: const Text('Konsultasi Dosen'), actions: const [TombolNotif()]),
      body: Pemuat<List<SlotKonsultasi>>(
        muat: sesi.api.slotKonsultasi,
        isi: (context, data, muatUlang) => data.isEmpty
            ? const KeadaanKosong(ikon: Icons.forum_outlined, judul: 'Belum ada slot konsultasi',
                keterangan: 'Slot yang dibuka dosen akan muncul di sini.')
            : RefreshIndicator(
                onRefresh: muatUlang,
                child: ListView.separated(
                  padding: const EdgeInsets.all(14),
                  itemCount: data.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (_, i) {
                    final s = data[i];
                    return Card(
                      child: ListTile(
                        contentPadding: const EdgeInsets.fromLTRB(14, 6, 10, 6),
                        title: Text(s.dosen, style: const TextStyle(fontWeight: FontWeight.w600)),
                        subtitle: Text('${DateFormat('EEE, d MMM', 'id').format(s.tanggal)} · ${s.jamMulai}–${s.jamSelesai}'
                            '\n${s.lokasi}${s.mataKuliah != null ? ' · ${s.mataKuliah}' : ''}'),
                        isThreeLine: true,
                        trailing: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                          Lencana('${s.terisi}/${s.kuota}', warna: s.penuh ? Warna.kuning : Warna.hijau),
                        ]),
                        onTap: sesi.pengguna!.bolehBookingKonsultasi ? () => _ambil(context, s, muatUlang) : null,
                      ),
                    );
                  },
                ),
              ),
      ),
    );
  }
}

/// Untuk dosen: slot konsultasi miliknya, buka slot baru, lihat peserta, hapus slot.
class _KonsultasiDosen extends StatefulWidget {
  const _KonsultasiDosen();

  @override
  State<_KonsultasiDosen> createState() => _KonsultasiDosenState();
}

class _KonsultasiDosenState extends State<_KonsultasiDosen> {
  final _pemuat = GlobalKey<PemuatState<List<SlotKonsultasi>>>();

  Future<void> _buka() async {
    final ok = await Navigator.push<bool>(context, MaterialPageRoute(builder: (_) => const _FormSlot()));
    if (ok == true) _pemuat.currentState?.muatUlang();
  }

  Future<void> _peserta(SlotKonsultasi s) async {
    final api = context.read<Sesi>().api;
    final hapus = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (c) => SafeArea(
        child: SizedBox(
          height: MediaQuery.of(c).size.height * 0.6,
          child: Column(children: [
            ListTile(
              title: Text('${DateFormat('EEEE, d MMM', 'id').format(s.tanggal)} · ${s.jamMulai}–${s.jamSelesai}',
                  style: const TextStyle(fontWeight: FontWeight.w700)),
              subtitle: Text('${s.lokasi}${s.mataKuliah != null ? ' · ${s.mataKuliah}' : ''} · ${s.terisi}/${s.kuota} peserta'),
              trailing: IconButton(
                tooltip: 'Hapus slot',
                icon: const Icon(Icons.delete_outline, color: Warna.merah),
                onPressed: () => Navigator.pop(c, true),
              ),
            ),
            const Divider(height: 1),
            Expanded(
              child: FutureBuilder<List<Map<String, dynamic>>>(
                future: api.pesertaSlot(s.id),
                builder: (c, snap) {
                  if (!snap.hasData) {
                    return Center(child: snap.hasError ? Text('${snap.error}') : const CircularProgressIndicator());
                  }
                  if (snap.data!.isEmpty) {
                    return const Center(child: Text('Belum ada peserta.', style: TextStyle(color: Warna.redup)));
                  }
                  return ListView(children: [
                    for (final p in snap.data!)
                      ListTile(
                        leading: const Icon(Icons.person_outline),
                        title: Text('${p['nama']}'),
                        subtitle: Text([p['nomor_induk'], p['kelas'], p['keperluan']]
                            .where((x) => x != null && '$x'.isNotEmpty).join(' · ')),
                        trailing: Lencana('${p['status_tampil']}',
                            warna: p['status'] == 'ANTRE' ? Warna.antre : Warna.hijau),
                      ),
                  ]);
                },
              ),
            ),
          ]),
        ),
      ),
    );
    if (hapus != true || !mounted) return;
    final ya = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Hapus slot ini?'),
        content: const Text('Peserta yang sudah mengambil slot ini ikut dibatalkan.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Batal')),
          FilledButton(style: FilledButton.styleFrom(backgroundColor: Warna.merah),
              onPressed: () => Navigator.pop(c, true), child: const Text('Hapus')),
        ],
      ),
    );
    if (ya != true || !mounted) return;
    if (await jalankan(context, () => api.hapusSlot(s.id), berhasil: 'Slot konsultasi dihapus.')) {
      _pemuat.currentState?.muatUlang();
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = context.read<Sesi>().api;
    return Scaffold(
      appBar: AppBar(title: const Text('Konsultasi Saya'), actions: const [TombolNotif()]),
      floatingActionButton: FloatingActionButton.extended(
          onPressed: _buka, icon: const Icon(Icons.add), label: const Text('Buka slot')),
      body: Pemuat<List<SlotKonsultasi>>(
        key: _pemuat,
        muat: api.slotSaya,
        isi: (context, data, muatUlang) => data.isEmpty
            ? const KeadaanKosong(ikon: Icons.forum_outlined, judul: 'Belum ada slot konsultasi',
                keterangan: 'Tekan "Buka slot" untuk membuka jam konsultasi bagi mahasiswa.')
            : RefreshIndicator(
                onRefresh: muatUlang,
                child: ListView.separated(
                  padding: const EdgeInsets.fromLTRB(14, 14, 14, 90),
                  itemCount: data.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (_, i) {
                    final s = data[i];
                    return Card(
                      child: ListTile(
                        title: Text('${DateFormat('EEE, d MMM', 'id').format(s.tanggal)} · ${s.jamMulai}–${s.jamSelesai}',
                            style: const TextStyle(fontWeight: FontWeight.w600)),
                        subtitle: Text('${s.lokasi}${s.mataKuliah != null ? ' · ${s.mataKuliah}' : ''}'),
                        trailing: Lencana('${s.terisi}/${s.kuota}', warna: s.penuh ? Warna.kuning : Warna.hijau),
                        onTap: () => _peserta(s),
                      ),
                    );
                  },
                ),
              ),
      ),
    );
  }
}

class _FormSlot extends StatefulWidget {
  const _FormSlot();

  @override
  State<_FormSlot> createState() => _FormSlotState();
}

class _FormSlotState extends State<_FormSlot> {
  DateTime _tanggal = DateTime.now().add(const Duration(days: 1));
  TimeOfDay _mulai = const TimeOfDay(hour: 10, minute: 0);
  TimeOfDay _selesai = const TimeOfDay(hour: 11, minute: 0);
  int? _mk;
  final _kuota = TextEditingController(text: '5');
  final _lokasi = TextEditingController(text: 'Ruang dosen');
  final _kode = TextEditingController();
  bool _menyimpan = false;

  String _jam(TimeOfDay t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

  Future<void> _pilihJam(bool mulai) async {
    final t = await showTimePicker(context: context, initialTime: mulai ? _mulai : _selesai,
        builder: (c, w) => MediaQuery(data: MediaQuery.of(c).copyWith(alwaysUse24HourFormat: true), child: w!));
    if (t != null) setState(() => mulai ? _mulai = t : _selesai = t);
  }

  Future<void> _simpan() async {
    setState(() => _menyimpan = true);
    final api = context.read<Sesi>().api;
    try {
      final pesan = await api.bukaSlot({
        'tanggal': ApiClient.tgl(_tanggal), 'jam_mulai': _jam(_mulai), 'jam_selesai': _jam(_selesai),
        'kuota': _kuota.text.trim(), 'lokasi': _lokasi.text.trim(), 'kode_akses': _kode.text.trim(),
        if (_mk != null) 'mata_kuliah': _mk,
      });
      if (!mounted) return;
      tampilkanPesan(context, pesan);
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (mounted) tampilkanPesan(context, e.pesan, galat: true);
    } finally {
      if (mounted) setState(() => _menyimpan = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = context.watch<Sesi>().pengguna!;
    final mk = <int, String>{for (final m in p.mataKuliahTerkait) m.mkId: m.mataKuliah};
    return Scaffold(
      appBar: AppBar(title: const Text('Buka slot konsultasi')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        ListTile(
          contentPadding: EdgeInsets.zero,
          leading: const Icon(Icons.event),
          title: Text(DateFormat('EEEE, d MMM yyyy', 'id').format(_tanggal)),
          trailing: const Icon(Icons.edit_calendar),
          onTap: () async {
            final t = await showDatePicker(context: context, initialDate: _tanggal, firstDate: DateTime.now(),
                lastDate: DateTime.now().add(const Duration(days: 180)));
            if (t != null) setState(() => _tanggal = t);
          },
        ),
        Row(children: [
          Expanded(child: OutlinedButton.icon(onPressed: () => _pilihJam(true), icon: const Icon(Icons.schedule),
              label: Text('Mulai ${_jam(_mulai)}'))),
          const SizedBox(width: 10),
          Expanded(child: OutlinedButton.icon(onPressed: () => _pilihJam(false), icon: const Icon(Icons.schedule),
              label: Text('Selesai ${_jam(_selesai)}'))),
        ]),
        const SizedBox(height: 14),
        DropdownButtonFormField<int?>(
          initialValue: _mk,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Mata kuliah (opsional)'),
          items: [
            const DropdownMenuItem(value: null, child: Text('Semua kelas yang saya ampu')),
            for (final e in mk.entries) DropdownMenuItem(value: e.key, child: Text(e.value, overflow: TextOverflow.ellipsis)),
          ],
          onChanged: (v) => setState(() => _mk = v),
        ),
        const SizedBox(height: 12),
        TextField(controller: _kuota, keyboardType: TextInputType.number,
            decoration: const InputDecoration(labelText: 'Kuota peserta (1–50)')),
        const SizedBox(height: 12),
        TextField(controller: _lokasi, decoration: const InputDecoration(labelText: 'Lokasi')),
        const SizedBox(height: 12),
        TextField(controller: _kode, decoration: const InputDecoration(labelText: 'Kode akses (opsional)',
            helperText: 'Untuk mahasiswa di luar kelas yang kamu ampu')),
        const SizedBox(height: 20),
        FilledButton(onPressed: _menyimpan ? null : _simpan, child: const Text('Buka slot')),
      ]),
    );
  }
}
