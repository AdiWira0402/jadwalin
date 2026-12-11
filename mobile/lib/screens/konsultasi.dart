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
