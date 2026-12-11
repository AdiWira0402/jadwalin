import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../models/asisten.dart';
import '../tema.dart';

/// Lingkaran kecil sisa kuota AI (seperti indikator pemakaian token). Ketuk untuk detail.
class CincinKuota extends StatelessWidget {
  final KuotaAI kuota;
  const CincinKuota(this.kuota, {super.key});

  void _detail(BuildContext context) => showModalBottomSheet(
        context: context,
        showDragHandle: true,
        builder: (c) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(22, 0, 22, 22),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Kuota asisten hari ini', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              const SizedBox(height: 14),
              ClipRRect(
                borderRadius: BorderRadius.circular(99),
                child: LinearProgressIndicator(value: kuota.persen, minHeight: 10, backgroundColor: Warna.garis,
                    color: kuota.persen >= .8 ? Warna.merah : Warna.biru),
              ),
              const SizedBox(height: 14),
              _baris('Terpakai', '${kuota.terpakai} dari ${kuota.total} pesan (${(kuota.persen * 100).round()}%)'),
              _baris('Sisa', '${kuota.sisa} pesan'),
              _baris('Token', '${kuota.tokenHariIni} token hari ini'),
              _baris('Reset', 'setiap hari pukul 00.00 WITA'),
              _baris('Model', kuota.model),
              const SizedBox(height: 6),
              const Text('Pesan yang gagal tidak memotong kuota.', style: TextStyle(color: Warna.redup, fontSize: 12.5)),
            ]),
          ),
        ),
      );

  Widget _baris(String a, String b) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(children: [
          SizedBox(width: 84, child: Text(a, style: const TextStyle(color: Warna.redup))),
          Expanded(child: Text(b, style: const TextStyle(fontWeight: FontWeight.w500))),
        ]),
      );

  @override
  Widget build(BuildContext context) => InkWell(
        borderRadius: BorderRadius.circular(99),
        onTap: () => _detail(context),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            SizedBox(
              width: 24,
              height: 24,
              child: CustomPaint(painter: _Cincin(kuota.persen, kuota.persen >= .8 ? Warna.merah : Warna.biru)),
            ),
            const SizedBox(width: 6),
            Text('${kuota.sisa}', style: const TextStyle(fontWeight: FontWeight.w700)),
          ]),
        ),
      );
}

class _Cincin extends CustomPainter {
  final double persen;
  final Color warna;
  _Cincin(this.persen, this.warna);

  @override
  void paint(Canvas canvas, Size size) {
    final kuas = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3.2
      ..strokeCap = StrokeCap.round;
    final kotak = Rect.fromLTWH(2, 2, size.width - 4, size.height - 4);
    canvas.drawArc(kotak, 0, 2 * pi, false, kuas..color = Warna.garis);
    canvas.drawArc(kotak, -pi / 2, 2 * pi * persen, false, kuas..color = warna);
  }

  @override
  bool shouldRepaint(_Cincin lama) => lama.persen != persen || lama.warna != warna;
}
