import 'package:material_ui/material_ui.dart';

/// Markdown ringan untuk jawaban AI (sama dengan filter md_ringan di web):
/// **tebal**, *miring*, baris "- " jadi poin, "# " jadi judul.
class TeksAI extends StatelessWidget {
  final String teks;
  final Color warna;
  const TeksAI(this.teks, {super.key, this.warna = const Color(0xFF1F2937)});

  @override
  Widget build(BuildContext context) {
    final baris = teks.split('\n');
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      for (final b in baris) _baris(b.trimRight()),
    ]);
  }

  Widget _baris(String b) {
    if (b.trim().isEmpty) return const SizedBox(height: 6);
    if (b.startsWith('#')) {
      return Padding(
        padding: const EdgeInsets.only(top: 4, bottom: 2),
        child: Text.rich(_inline(b.replaceFirst(RegExp(r'^#+\s*'), '')),
            style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15.5, color: warna)),
      );
    }
    final poin = RegExp(r'^\s*[-*•]\s+').firstMatch(b);
    if (poin != null) {
      return Padding(
        padding: const EdgeInsets.only(left: 4, top: 1, bottom: 1),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('•  ', style: TextStyle(color: warna, height: 1.45)),
          Expanded(child: Text.rich(_inline(b.substring(poin.end)), style: TextStyle(color: warna, height: 1.45))),
        ]),
      );
    }
    return Text.rich(_inline(b), style: TextStyle(color: warna, height: 1.45));
  }

  TextSpan _inline(String s) {
    final bagian = <TextSpan>[];
    final pola = RegExp(r'\*\*(.+?)\*\*|\*(.+?)\*');
    var posisi = 0;
    for (final m in pola.allMatches(s)) {
      if (m.start > posisi) bagian.add(TextSpan(text: s.substring(posisi, m.start)));
      bagian.add(m.group(1) != null
          ? TextSpan(text: m.group(1), style: const TextStyle(fontWeight: FontWeight.w700))
          : TextSpan(text: m.group(2), style: const TextStyle(fontStyle: FontStyle.italic)));
      posisi = m.end;
    }
    if (posisi < s.length) bagian.add(TextSpan(text: s.substring(posisi)));
    return TextSpan(children: bagian);
  }
}
