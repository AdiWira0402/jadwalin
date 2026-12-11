import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/pengguna.dart';
import '../models/ruangan.dart';
import '../services/api_client.dart';
import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/umum.dart';
import 'beranda.dart';

String _jam(TimeOfDay t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

/// Cari ruang kosong pada tanggal dan jam tertentu, lalu booking.
class CariRuangScreen extends StatefulWidget {
  const CariRuangScreen({super.key});

  @override
  State<CariRuangScreen> createState() => _CariRuangScreenState();
}

class _CariRuangScreenState extends State<CariRuangScreen> {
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
    final pengguna = context.watch<Sesi>().pengguna!;
    return Scaffold(
      appBar: AppBar(title: const Text('Cari Ruang Kosong'), actions: const [TombolNotif()]),
      body: ListView(padding: const EdgeInsets.all(14), children: [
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
      ]),
    );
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
  bool _memuat = false;

  Future<void> _simpan({bool antre = false}) async {
    if (_keperluan.text.trim().length < 3) {
      return tampilkanPesan(context, 'Keperluan wajib diisi (minimal 3 huruf).', galat: true);
    }
    final api = context.read<Sesi>().api;
    setState(() => _memuat = true);
    try {
      String pesan;
      if (_tetap) {
        pesan = await api.buatJadwalTetap(
            ruangan: widget.ruangan.id, mulaiTanggal: widget.tanggal, mulai: widget.mulai, selesai: widget.selesai,
            keperluan: _keperluan.text.trim(), jumlahMinggu: int.tryParse(_minggu.text),
            mataKuliah: _mk?.mkId, kelas: _mk?.kelas);
      } else {
        final b = await api.buatBooking(
            ruangan: widget.ruangan.id, tanggal: widget.tanggal, mulai: widget.mulai, selesai: widget.selesai,
            keperluan: _keperluan.text.trim(), mataKuliah: _mk?.mkId, kelas: _mk?.kelas, antre: antre);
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
