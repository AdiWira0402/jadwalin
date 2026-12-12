import 'dart:async';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/asisten.dart';
import '../services/api_client.dart';
import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/cincin_kuota.dart';
import '../widgets/teks_ai.dart';
import '../widgets/umum.dart';
import 'beranda.dart';

/// Chat dengan asisten AI. AI bekerja di server (latar), aplikasi mengecek status tiap 2 detik.
class AsistenScreen extends StatefulWidget {
  /// Teks awal di kotak ketik (misalnya dari menu "Impor lewat AI" di Data Master).
  final String? teksAwal;
  const AsistenScreen({super.key, this.teksAwal});

  @override
  State<AsistenScreen> createState() => _AsistenScreenState();
}

class _AsistenScreenState extends State<AsistenScreen> {
  final _ketik = TextEditingController();
  final _gulir = ScrollController();
  List<PesanAI> _pesan = [];
  List<String> _contoh = [];
  bool _aktif = true;
  String _mode = 'TANYA';
  KuotaAI? _kuota;
  bool _memuat = true;
  String? _galatMuat;

  bool _proses = false; // AI sedang bekerja
  DateTime? _mulai;
  Timer? _timerDetik;
  Timer? _timerCek;
  final List<File> _berkas = [];   // boleh beberapa file sekaligus (maks 5)
  bool _mengirim = false;

  ApiClient get _api => context.read<Sesi>().api;

  @override
  void initState() {
    super.initState();
    if (widget.teksAwal != null) _ketik.text = widget.teksAwal!;
    _muat();
  }

  @override
  void dispose() {
    _timerDetik?.cancel();
    _timerCek?.cancel();
    super.dispose();
  }

  Future<void> _muat() async {
    try {
      final r = await _api.riwayatAsisten();
      final s = await _api.statusAsisten();
      if (!mounted) return;
      setState(() {
        _pesan = r.pesan;
        _aktif = r.aktif;
        _mode = r.mode;
        _contoh = r.contoh;
        _kuota = s.kuota;
        _memuat = false;
        _galatMuat = null;
      });
      if (s.proses) _mulaiMenunggu(s.mulai);
      _keBawah();
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _memuat = false;
          _galatMuat = e.pesan;
        });
      }
    }
  }

  void _keBawah() => WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_gulir.hasClients) _gulir.jumpTo(_gulir.position.maxScrollExtent);
      });

  /// Tampilkan "Asisten sedang bekerja... N detik" dan cek status server tiap 2 detik.
  void _mulaiMenunggu(DateTime? mulai) {
    setState(() {
      _proses = true;
      _mulai = mulai ?? DateTime.now();
    });
    _timerDetik?.cancel();
    _timerDetik = Timer.periodic(const Duration(seconds: 1), (_) => setState(() {}));
    _timerCek?.cancel();
    _timerCek = Timer.periodic(const Duration(seconds: 2), (_) async {
      try {
        final s = await _api.statusAsisten();
        if (!s.proses) {
          _timerCek?.cancel();
          _timerDetik?.cancel();
          setState(() => _proses = false);
          await _muat();
          if (s.galat.isNotEmpty && mounted) tampilkanPesan(context, s.galat, galat: true);
          if (mounted) context.read<Sesi>().segarkan(); // notifikasi baru (misalnya jadwal dipindah)
        }
      } on ApiException {
        // koneksi putus sebentar: coba lagi di putaran berikutnya
      }
    });
  }

  Future<void> _kirim([String? teks]) async {
    final isi = (teks ?? _ketik.text).trim();
    if ((isi.isEmpty && _berkas.isEmpty) || _proses || _mengirim) return;
    setState(() => _mengirim = true);
    try {
      await _api.kirimAsisten(isi, berkas: _berkas);
      _ketik.clear();
      setState(() {
        _berkas.clear();
        // tampilkan pesan user langsung, tanpa menunggu server
        _pesan = [..._pesan, PesanAI(id: -1, dariUser: true, isi: isi.isEmpty ? '(file)' : isi, lampiran: '',
            waktu: DateTime.now(), status: 'PROSES', galat: '', rencana: [])];
      });
      _mulaiMenunggu(DateTime.now());
      _keBawah();
    } on ApiException catch (e) {
      if (mounted) tampilkanPesan(context, e.pesan, galat: true);
    } finally {
      if (mounted) setState(() => _mengirim = false);
    }
  }

  Future<void> _pilihBerkas() async {
    final admin = context.read<Sesi>().pengguna?.role == 'ADMIN';
    final hasil = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['xlsx', 'csv', 'zip', 'pdf', 'docx', 'txt', if (admin) ...['jpg', 'jpeg', 'png', 'webp']]);
    final baru = <File>[];
    for (final h in hasil) {
      if (h.path == null) continue;
      final f = File(h.path!);
      if (await f.length() > 5 * 1024 * 1024) {
        if (mounted) tampilkanPesan(context, '${h.name}: file maksimal 5 MB.', galat: true);
        continue;
      }
      baru.add(f);
    }
    if (baru.isEmpty) return;
    setState(() {
      _berkas.addAll(baru);
      if (_berkas.length > 5) _berkas.removeRange(0, _berkas.length - 5);
    });
  }

  Future<void> _rencana(RencanaAI r, bool setujui) async {
    final ok = await jalankan(context, () => _api.prosesRencana(r.id, setujui),
        berhasil: setujui ? 'Rencana dijalankan.' : 'Rencana dibatalkan.');
    if (ok) _muat();
  }

  Future<void> _menu(String pilihan) async {
    if (pilihan == 'mode') {
      final baru = _mode == 'TANYA' ? 'LANGSUNG' : 'TANYA';
      if (await jalankan(context, () => _api.gantiModeAi(baru),
          berhasil: baru == 'TANYA' ? 'Mode: tanya dulu sebelum mengubah data.' : 'Mode: langsung jalankan.')) {
        setState(() => _mode = baru);
      }
    } else if (pilihan == 'hapus') {
      final ya = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('Hapus riwayat chat?'),
          content: const Text('Rencana yang sudah dijalankan tidak ikut terhapus.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Batal')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Hapus')),
          ],
        ),
      );
      if (ya == true && mounted && await jalankan(context, _api.hapusRiwayatAsisten)) _muat();
    }
  }

  @override
  Widget build(BuildContext context) {
    final pengguna = context.watch<Sesi>().pengguna!;
    return Scaffold(
      appBar: AppBar(
        titleSpacing: 16,
        title: const Row(children: [
          Icon(Icons.auto_awesome, color: Warna.biru, size: 22),
          SizedBox(width: 8),
          Flexible(child: Text('Asisten AI', overflow: TextOverflow.ellipsis)),
        ]),
        actions: [
          if (_kuota != null) CincinKuota(_kuota!),
          const TombolNotif(),
          PopupMenuButton<String>(
            onSelected: _menu,
            itemBuilder: (_) => [
              // Semua item memakai susunan yang sama (ikon - teks - penanda) supaya sejajar.
              PopupMenuItem(
                value: 'mode',
                child: Row(children: [
                  const Icon(Icons.bolt_outlined, size: 20),
                  const SizedBox(width: 12),
                  const Expanded(child: Text('Langsung jalankan')),
                  Icon(_mode == 'LANGSUNG' ? Icons.check_box : Icons.check_box_outline_blank,
                      size: 20, color: _mode == 'LANGSUNG' ? Warna.biru : Warna.redup),
                ]),
              ),
              const PopupMenuItem(
                value: 'hapus',
                child: Row(children: [
                  Icon(Icons.delete_outline, size: 20),
                  SizedBox(width: 12),
                  Expanded(child: Text('Hapus riwayat')),
                  SizedBox(width: 20),
                ]),
              ),
            ],
          ),
        ],
      ),
      body: _memuat
          ? const Center(child: CircularProgressIndicator())
          : _galatMuat != null
              ? KeadaanKosong(ikon: Icons.cloud_off, judul: 'Gagal memuat', keterangan: _galatMuat, cobaLagi: _muat)
              : Column(children: [
                  Expanded(child: _pesan.isEmpty && !_proses ? _sambutan(pengguna.nama) : _daftarPesan()),
                  _kotakKetik(),
                ]),
    );
  }

  Widget _sambutan(String nama) => ListView(padding: const EdgeInsets.all(20), children: [
        const SizedBox(height: 20),
        const Icon(Icons.auto_awesome, size: 44, color: Warna.biru),
        const SizedBox(height: 12),
        Text('Halo, ${nama.split(' ').first}!', textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        Text(
            _aktif
                ? 'Tanya jadwal, cari ruang kosong, atau minta pindahkan kuliah. Perubahan data selalu ${_mode == 'TANYA' ? 'menunggu tombol Setujui darimu' : 'langsung dijalankan kalau hanya ada satu pilihan'}.'
                : 'Asisten AI belum diaktifkan oleh admin.',
            textAlign: TextAlign.center,
            style: const TextStyle(color: Warna.redup)),
        const SizedBox(height: 20),
        if (_aktif)
          Wrap(spacing: 8, runSpacing: 8, alignment: WrapAlignment.center, children: [
            for (final c in _contoh)
              ActionChip(
                label: Text(c, style: const TextStyle(fontSize: 13)),
                onPressed: () => setState(() => _ketik.text = c),
                backgroundColor: Colors.white,
                side: const BorderSide(color: Warna.garis),
              ),
          ]),
      ]);

  Widget _daftarPesan() => ListView(controller: _gulir, padding: const EdgeInsets.fromLTRB(12, 12, 12, 8), children: [
        for (final p in _pesan) ...[
          _gelembung(p),
          for (final r in p.rencana) _kartuRencana(r),
        ],
        if (_proses) _berpikir(),
      ]);

  Widget _gelembung(PesanAI p) {
    final user = p.dariUser;
    return Align(
      alignment: user ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * .82),
        margin: const EdgeInsets.only(bottom: 8),
        padding: const EdgeInsets.fromLTRB(14, 10, 14, 8),
        decoration: BoxDecoration(
          color: user ? Warna.biru : Colors.white,
          border: user ? null : Border.all(color: Warna.garis),
          borderRadius: BorderRadius.only(
            topLeft: const Radius.circular(16),
            topRight: const Radius.circular(16),
            bottomLeft: Radius.circular(user ? 16 : 4),
            bottomRight: Radius.circular(user ? 4 : 16),
          ),
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (p.lampiran.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                Icon(Icons.attach_file, size: 15, color: user ? Colors.white70 : Warna.redup),
                Flexible(child: Text(p.lampiran, style: TextStyle(fontSize: 12.5, color: user ? Colors.white70 : Warna.redup))),
              ]),
            ),
          user ? Text(p.isi, style: const TextStyle(color: Colors.white, height: 1.4)) : TeksAI(p.isi),
          const SizedBox(height: 3),
          Text(DateFormat('HH.mm').format(p.waktu),
              style: TextStyle(fontSize: 11, color: user ? Colors.white70 : Warna.redup)),
          if (p.gagal) ...[
            const SizedBox(height: 4),
            Text('Gagal: ${p.galat}', style: const TextStyle(color: Color(0xFFFFE4E4), fontSize: 12.5)),
            GestureDetector(
              onTap: () => _kirim(p.isi),
              child: const Text('Kirim ulang', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w700,
                  decoration: TextDecoration.underline, decorationColor: Colors.white)),
            ),
          ],
        ]),
      ),
    );
  }

  Widget _kartuRencana(RencanaAI r) {
    final warna = switch (r.status) {
      'DIJALANKAN' => Warna.hijau,
      'MENUNGGU' => Warna.kuning,
      'GAGAL' => Warna.merah,
      _ => Warna.redup,
    };
    return Card(
      margin: const EdgeInsets.only(bottom: 10, right: 30),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14), side: BorderSide(color: warna.withValues(alpha: .5))),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(r.judul, style: const TextStyle(fontWeight: FontWeight.w700))),
            Lencana(r.statusTampil, warna: warna),
          ]),
          const SizedBox(height: 6),
          for (final b in r.rincian)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                const Text('•  ', style: TextStyle(color: Warna.redup)),
                Expanded(child: Text(b, style: const TextStyle(fontSize: 13.5))),
              ]),
            ),
          if (r.peringatan.isNotEmpty)
            Container(
              margin: const EdgeInsets.only(top: 8),
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(color: const Color(0xFFFEF9C3), borderRadius: BorderRadius.circular(8)),
              child: Row(children: [
                const Icon(Icons.warning_amber, size: 18, color: Warna.kuning),
                const SizedBox(width: 6),
                Expanded(child: Text(r.peringatan, style: const TextStyle(fontSize: 13, color: Warna.kuning))),
              ]),
            ),
          if (r.hasil.isNotEmpty)
            Padding(padding: const EdgeInsets.only(top: 6), child: Text(r.hasil, style: const TextStyle(color: Warna.redup, fontSize: 13))),
          if (r.menunggu) ...[
            const SizedBox(height: 10),
            Row(children: [
              Expanded(child: FilledButton.icon(onPressed: () => _rencana(r, true), icon: const Icon(Icons.check), label: const Text('Setujui'))),
              const SizedBox(width: 8),
              Expanded(child: OutlinedButton(onPressed: () => _rencana(r, false), child: const Text('Batal'))),
            ]),
          ],
        ]),
      ),
    );
  }

  Widget _berpikir() {
    final detik = _mulai == null ? 0 : DateTime.now().difference(_mulai!).inSeconds.clamp(0, 9999);
    return Align(
      alignment: Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.only(bottom: 8),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(color: Colors.white, border: Border.all(color: Warna.garis), borderRadius: BorderRadius.circular(16)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(mainAxisSize: MainAxisSize.min, children: [
            const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)),
            const SizedBox(width: 10),
            Text('Asisten sedang bekerja... $detik detik'),
          ]),
          const SizedBox(height: 4),
          const Text('Boleh pindah menu dulu, jawabannya tetap tersimpan.', style: TextStyle(fontSize: 12, color: Warna.redup)),
        ]),
      ),
    );
  }

  Widget _kotakKetik() {
    final mati = !_aktif || _proses || (_kuota?.sisa ?? 1) <= 0;
    return SafeArea(
      top: false,
      child: Container(
        margin: const EdgeInsets.fromLTRB(10, 4, 10, 10),
        padding: const EdgeInsets.fromLTRB(8, 6, 8, 6),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: const Color(0xFFCBD5E1)),
          boxShadow: const [BoxShadow(color: Color(0x14000000), blurRadius: 8, offset: Offset(0, 2))],
        ),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          for (final berkas in _berkas)
            Container(
              margin: const EdgeInsets.fromLTRB(2, 2, 2, 4),
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(color: Warna.latar, borderRadius: BorderRadius.circular(12), border: Border.all(color: Warna.garis)),
              child: Row(children: [
                Container(
                  padding: const EdgeInsets.all(7),
                  decoration: BoxDecoration(color: Warna.biruMuda, borderRadius: BorderRadius.circular(8)),
                  child: const Icon(Icons.description_outlined, color: Warna.biru, size: 20),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(berkas.path.split(Platform.pathSeparator).last,
                      overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13.5)),
                ),
                IconButton(onPressed: () => setState(() => _berkas.remove(berkas)), icon: const Icon(Icons.close, size: 20)),
              ]),
            ),
          TextField(
            controller: _ketik,
            enabled: !mati,
            minLines: 1,
            maxLines: 5,
            maxLength: 2000,
            textCapitalization: TextCapitalization.sentences,
            decoration: InputDecoration(
              hintText: _proses ? 'Tunggu jawaban asisten...' : 'Tulis permintaanmu...',
              border: InputBorder.none,
              enabledBorder: InputBorder.none,
              disabledBorder: InputBorder.none,
              filled: false,
              counterText: '',
              isDense: true,
              contentPadding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
            ),
          ),
          Row(children: [
            IconButton.outlined(
              onPressed: mati ? null : _pilihBerkas,
              icon: const Icon(Icons.attach_file, size: 20),
              tooltip: 'Lampirkan file (Excel, CSV, PDF, Word, teks)',
            ),
            const Spacer(),
            IconButton.filled(
              onPressed: mati || _mengirim ? null : () => _kirim(),
              icon: _mengirim
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Icon(Icons.send_rounded, size: 20),
              tooltip: 'Kirim',
            ),
          ]),
        ]),
      ),
    );
  }
}
