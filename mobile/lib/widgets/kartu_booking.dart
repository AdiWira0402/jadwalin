import 'package:material_ui/material_ui.dart';

import '../models/booking.dart';
import '../tema.dart';
import 'umum.dart';

/// Kartu satu jadwal/booking dengan garis warna di kiri (warna sama seperti web).
class KartuBooking extends StatelessWidget {
  final Booking b;
  final bool tampilTanggal;
  final VoidCallback? onTap;

  const KartuBooking(this.b, {super.key, this.tampilTanggal = false, this.onTap});

  @override
  Widget build(BuildContext context) {
    final warna = Warna.untukBooking(b.jenis, b.status);
    final mati = b.status == 'DIBATALKAN' || b.status == 'DITOLAK';
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: IntrinsicHeight(
          child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Container(width: 5, color: warna),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Text(b.jam, style: TextStyle(fontWeight: FontWeight.w700, color: warna)),
                    if (tampilTanggal) ...[
                      const Text('  ·  ', style: TextStyle(color: Warna.redup)),
                      Flexible(child: Text(b.tanggalPanjang, style: const TextStyle(color: Warna.redup, fontSize: 13))),
                    ],
                    const Spacer(),
                    if (b.status != 'AKTIF') Lencana(b.statusTampil, warna: warna),
                  ]),
                  const SizedBox(height: 3),
                  Text(b.judul,
                      style: TextStyle(
                          fontSize: 15.5, fontWeight: FontWeight.w600, decoration: mati ? TextDecoration.lineThrough : null)),
                  const SizedBox(height: 4),
                  Wrap(spacing: 12, runSpacing: 2, children: [
                    _info(Icons.meeting_room_outlined, b.ruangan),
                    if (b.pemakaiTampil.isNotEmpty) _info(Icons.groups_outlined, b.pemakaiTampil),
                    if (b.posisiAntrean != null) _info(Icons.hourglass_top, 'Antrean ke-${b.posisiAntrean}'),
                  ]),
                ]),
              ),
            ),
          ]),
        ),
      ),
    );
  }

  Widget _info(IconData ikon, String teks) => Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(ikon, size: 15, color: Warna.redup),
        const SizedBox(width: 4),
        Flexible(child: Text(teks, style: const TextStyle(fontSize: 13, color: Warna.redup))),
      ]);
}
