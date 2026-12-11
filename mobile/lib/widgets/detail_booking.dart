import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/booking.dart';
import '../services/sesi.dart';
import '../tema.dart';
import 'umum.dart';

/// Lembar detail booking dari bawah layar. Mengembalikan true kalau booking dibatalkan.
Future<bool?> tampilkanDetailBooking(BuildContext context, Booking b) => showModalBottomSheet<bool>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (c) => _Detail(b),
    );

class _Detail extends StatelessWidget {
  final Booking b;
  const _Detail(this.b);

  Future<void> _batal(BuildContext context) async {
    final alasan = TextEditingController();
    final yakin = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Batalkan booking?'),
        content: TextField(controller: alasan, decoration: const InputDecoration(labelText: 'Alasan (opsional)')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Tidak')),
          FilledButton(
              style: FilledButton.styleFrom(backgroundColor: Warna.merah),
              onPressed: () => Navigator.pop(c, true),
              child: const Text('Batalkan')),
        ],
      ),
    );
    if (yakin != true || !context.mounted) return;
    final ok = await jalankan(context, () => context.read<Sesi>().api.batalBooking(b.id, alasan: alasan.text),
        berhasil: 'Booking dibatalkan.');
    if (ok && context.mounted) Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) {
    final warna = Warna.untukBooking(b.jenis, b.status);
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(b.judul, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700))),
            Lencana(b.statusTampil, warna: warna),
          ]),
          const SizedBox(height: 14),
          _baris(Icons.event, b.tanggalPanjang),
          _baris(Icons.schedule, b.jam),
          _baris(Icons.meeting_room_outlined, b.ruangan),
          if (b.pemakaiTampil.isNotEmpty) _baris(Icons.groups_outlined, b.pemakaiTampil),
          if (b.mataKuliah != null && b.keperluan != b.mataKuliah) _baris(Icons.notes, b.keperluan),
          _baris(Icons.label_outline, switch (b.jenis) {
            'TETAP' => 'Jadwal tetap (mingguan)',
            'KONSULTASI' => 'Konsultasi',
            _ => 'Booking sekali pakai',
          }),
          if (b.catatan.isNotEmpty) _baris(Icons.info_outline, b.catatan),
          if (b.bisaDibatalkan) ...[
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: OutlinedButton.icon(
                style: OutlinedButton.styleFrom(foregroundColor: Warna.merah),
                onPressed: () => _batal(context),
                icon: const Icon(Icons.cancel_outlined),
                label: const Text('Batalkan booking'),
              ),
            ),
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Text('Hanya pemilik booking (atau admin) yang bisa membatalkan.',
                  style: TextStyle(fontSize: 12, color: Warna.redup)),
            ),
          ],
        ]),
      ),
    );
  }

  Widget _baris(IconData ikon, String teks) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 5),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(ikon, size: 20, color: Warna.redup),
          const SizedBox(width: 12),
          Expanded(child: Text(teks, style: const TextStyle(fontSize: 15))),
        ]),
      );
}
