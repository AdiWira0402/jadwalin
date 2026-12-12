import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../services/api_client.dart';
import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/umum.dart';
import 'asisten.dart';

const _teksImporAI = 'Tolong rapikan data di file terlampir lalu ajukan impor. '
    'Tanyakan dulu kalau ada yang kurang jelas (kelas, role, dll).';

void _bukaImporAI(BuildContext context) => Navigator.push(
    context, MaterialPageRoute(builder: (_) => const AsistenScreen(teksAwal: _teksImporAI)));

/// Data Master untuk admin di HP: ringkasan jumlah per jenis data, lalu "Lihat detail" untuk
/// daftar, cari, tambah, ubah, hapus. Impor data dilakukan lewat Asisten AI (kirim file atau foto).
class MasterScreen extends StatelessWidget {
  const MasterScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final api = context.read<Sesi>().api;
    return Scaffold(
      appBar: AppBar(title: const Text('Data Master')),
      body: Pemuat<List<Map<String, dynamic>>>(
        muat: api.masterEntitas,
        isi: (context, data, muatUlang) => RefreshIndicator(
          onRefresh: muatUlang,
          child: ListView(padding: const EdgeInsets.all(14), children: [
            Card(
              color: Warna.biruMuda,
              child: ListTile(
                leading: const Icon(Icons.auto_awesome, color: Warna.biru),
                title: const Text('Impor data lewat Asisten AI', style: TextStyle(fontWeight: FontWeight.w700)),
                subtitle: const Text('Kirim Excel, CSV, PDF, atau foto tabel. AI merapikan, kamu cek pratinjaunya, lalu setujui.'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => _bukaImporAI(context),
              ),
            ),
            const SizedBox(height: 6),
            for (final e in data)
              Card(
                child: ListTile(
                  title: Text(e['judul'], style: const TextStyle(fontWeight: FontWeight.w600)),
                  subtitle: (e['keterangan'] ?? '').toString().isEmpty ? null : Text(e['keterangan'], maxLines: 2),
                  trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                    Lencana('${e['jumlah']}', warna: Warna.biru),
                    const Icon(Icons.chevron_right),
                  ]),
                  onTap: () async {
                    await Navigator.push(context, MaterialPageRoute(
                        builder: (_) => DaftarMasterScreen(slug: e['slug'], judul: e['judul'])));
                    muatUlang();
                  },
                ),
              ),
          ]),
        ),
      ),
    );
  }
}

/// Daftar satu jenis data (bisa dicari dan digulir), ketuk untuk ubah, tombol + untuk tambah.
class DaftarMasterScreen extends StatefulWidget {
  final String slug;
  final String judul;
  const DaftarMasterScreen({super.key, required this.slug, required this.judul});

  @override
  State<DaftarMasterScreen> createState() => _DaftarMasterScreenState();
}

class _DaftarMasterScreenState extends State<DaftarMasterScreen> {
  final _cari = TextEditingController();
  final List<Map<String, dynamic>> _data = [];
  int _halaman = 0;
  int _total = 0;
  bool _adaLagi = true;
  bool _memuat = false;
  String? _galat;
  // Filter (role, kelas, angkatan, ...) dan urutan; pilihannya dikirim server di halaman pertama.
  final Map<String, String> _saring = {};
  String? _urut;
  List<Map<String, dynamic>> _pilihanFilter = [];
  List<List<dynamic>> _pilihanUrut = [];

  ApiClient get _api => context.read<Sesi>().api;

  @override
  void initState() {
    super.initState();
    _muat(ulang: true);
  }

  Future<void> _muat({bool ulang = false}) async {
    if (_memuat) return;
    if (ulang) {
      _halaman = 0;
      _adaLagi = true;
    }
    if (!_adaLagi) return;
    setState(() {
      _memuat = true;
      _galat = null;
    });
    try {
      final d = await _api.masterDaftar(widget.slug,
          q: _cari.text.trim(), halaman: _halaman + 1, saring: _saring, urut: _urut);
      setState(() {
        if (d['saringan'] is Map && _pilihanFilter.isEmpty && _pilihanUrut.isEmpty) {
          _pilihanFilter = [for (final f in d['saringan']['filter']) Map<String, dynamic>.from(f)];
          _pilihanUrut = [for (final u in d['saringan']['urut']) List<dynamic>.from(u)];
        }
        if (ulang) _data.clear();
        _data.addAll([for (final x in d['data']) Map<String, dynamic>.from(x)]);
        _halaman++;
        _total = d['total'] ?? 0;
        _adaLagi = d['ada_lagi'] == true;
      });
    } on ApiException catch (e) {
      setState(() => _galat = e.pesan);
    } finally {
      if (mounted) setState(() => _memuat = false);
    }
  }

  Future<void> _buka(int? id) async {
    final ok = await Navigator.push<bool>(
        context, MaterialPageRoute(builder: (_) => FormMasterScreen(slug: widget.slug, id: id)));
    if (ok == true) _muat(ulang: true);
  }

  Future<void> _bukaFilter() async {
    final saring = Map<String, String>.from(_saring);
    String? urut = _urut;
    final terapkan = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (c) => StatefulBuilder(
        builder: (c, setLembar) => SafeArea(
          child: SingleChildScrollView(
            padding: EdgeInsets.fromLTRB(16, 16, 16, 16 + MediaQuery.of(c).viewInsets.bottom),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              const Text('Filter & urutkan', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 17)),
              const SizedBox(height: 12),
              if (_pilihanUrut.isNotEmpty) ...[
                DropdownButtonFormField<String?>(
                  initialValue: urut,
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Urutkan', prefixIcon: Icon(Icons.sort)),
                  items: [
                    const DropdownMenuItem(value: null, child: Text('Bawaan')),
                    for (final u in _pilihanUrut) DropdownMenuItem(value: '${u[0]}', child: Text('${u[1]}')),
                  ],
                  onChanged: (v) => setLembar(() => urut = v),
                ),
                const SizedBox(height: 12),
              ],
              for (final f in _pilihanFilter) ...[
                DropdownButtonFormField<String?>(
                  initialValue: saring[f['param']],
                  isExpanded: true,
                  decoration: InputDecoration(labelText: '${f['label']}'),
                  items: [
                    const DropdownMenuItem(value: null, child: Text('Semua')),
                    for (final p in f['pilihan'])
                      DropdownMenuItem(value: '${p[0]}', child: Text('${p[1]}', overflow: TextOverflow.ellipsis)),
                  ],
                  onChanged: (v) => setLembar(() => v == null ? saring.remove(f['param']) : saring[f['param']] = v),
                ),
                const SizedBox(height: 12),
              ],
              Row(children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => setLembar(() {
                      saring.clear();
                      urut = null;
                    }),
                    child: const Text('Reset'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(child: FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Terapkan'))),
              ]),
            ]),
          ),
        ),
      ),
    );
    if (terapkan != true) return;
    setState(() {
      _saring
        ..clear()
        ..addAll(saring);
      _urut = urut;
    });
    _muat(ulang: true);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(widget.judul), actions: [
          if (_pilihanFilter.isNotEmpty || _pilihanUrut.isNotEmpty)
            IconButton(
              tooltip: 'Filter & urutkan',
              icon: Badge(
                isLabelVisible: _saring.isNotEmpty || _urut != null,
                label: Text('${_saring.length + (_urut != null ? 1 : 0)}'),
                child: const Icon(Icons.filter_list),
              ),
              onPressed: _bukaFilter,
            ),
          IconButton(tooltip: 'Impor lewat AI', icon: const Icon(Icons.upload_file), onPressed: () => _bukaImporAI(context)),
        ]),
        floatingActionButton: FloatingActionButton(onPressed: () => _buka(null), child: const Icon(Icons.add)),
        body: Column(children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 10, 14, 4),
            child: TextField(
              controller: _cari,
              textInputAction: TextInputAction.search,
              decoration: InputDecoration(
                prefixIcon: const Icon(Icons.search),
                hintText: 'Cari ${widget.judul.toLowerCase()}...',
                suffixIcon: IconButton(icon: const Icon(Icons.close), onPressed: () {
                  _cari.clear();
                  _muat(ulang: true);
                }),
              ),
              onSubmitted: (_) => _muat(ulang: true),
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
            child: Align(alignment: Alignment.centerLeft,
                child: Text('$_total data', style: const TextStyle(color: Warna.redup, fontSize: 12.5))),
          ),
          Expanded(
            child: _galat != null && _data.isEmpty
                ? KeadaanKosong(ikon: Icons.cloud_off, judul: 'Gagal memuat', keterangan: _galat!, cobaLagi: () => _muat(ulang: true))
                : RefreshIndicator(
                    onRefresh: () => _muat(ulang: true),
                    child: NotificationListener<ScrollNotification>(
                      onNotification: (n) {
                        if (n.metrics.pixels > n.metrics.maxScrollExtent - 200) _muat();
                        return false;
                      },
                      child: ListView.builder(
                        padding: const EdgeInsets.fromLTRB(14, 0, 14, 90),
                        itemCount: _data.length + (_memuat ? 1 : 0),
                        itemBuilder: (context, i) {
                          if (i >= _data.length) {
                            return const Padding(padding: EdgeInsets.all(20), child: Center(child: CircularProgressIndicator()));
                          }
                          final x = _data[i];
                          return Card(
                            child: ListTile(
                              title: Text('${x['judul']}', style: const TextStyle(fontWeight: FontWeight.w600)),
                              subtitle: (x['keterangan'] ?? '').toString().isEmpty
                                  ? null
                                  : Text(x['keterangan'], maxLines: 2, overflow: TextOverflow.ellipsis),
                              trailing: const Icon(Icons.chevron_right),
                              onTap: () => _buka(x['id']),
                            ),
                          );
                        },
                      ),
                    ),
                  ),
          ),
        ]),
      );
}

/// Form tambah/ubah. Field-nya dikirim server (sama dengan form versi web), jadi otomatis ikut berubah.
class FormMasterScreen extends StatefulWidget {
  final String slug;
  final int? id;
  const FormMasterScreen({super.key, required this.slug, this.id});

  @override
  State<FormMasterScreen> createState() => _FormMasterScreenState();
}

class _FormMasterScreenState extends State<FormMasterScreen> {
  late final Future<Map<String, dynamic>> _form = context.read<Sesi>().api.masterForm(widget.slug, widget.id);
  final Map<String, dynamic> _nilai = {};
  final Map<String, TextEditingController> _ketik = {};
  Map<String, dynamic> _galat = {};
  bool _menyimpan = false;

  @override
  void dispose() {
    for (final c in _ketik.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _simpan() async {
    setState(() {
      _menyimpan = true;
      _galat = {};
    });
    final data = {..._nilai, for (final e in _ketik.entries) e.key: e.value.text};
    try {
      final pesan = await context.read<Sesi>().api.masterSimpan(widget.slug, widget.id, data);
      if (!mounted) return;
      tampilkanPesan(context, pesan);
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _galat = e.data?['galat'] is Map ? Map<String, dynamic>.from(e.data!['galat']) : {});
      tampilkanPesan(context, e.pesan, galat: true);
    } finally {
      if (mounted) setState(() => _menyimpan = false);
    }
  }

  Future<void> _hapus(String nama) async {
    final ya = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text('Hapus $nama?'),
        content: const Text('Data yang masih dipakai akan dinonaktifkan atau ditolak.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Batal')),
          FilledButton(style: FilledButton.styleFrom(backgroundColor: Warna.merah),
              onPressed: () => Navigator.pop(c, true), child: const Text('Hapus')),
        ],
      ),
    );
    if (ya != true || !mounted) return;
    final api = context.read<Sesi>().api;
    String pesan = '';
    final ok = await jalankan(context, () async => pesan = await api.masterHapus(widget.slug, widget.id!));
    if (!ok || !mounted) return;
    tampilkanPesan(context, pesan);
    Navigator.pop(context, true);
  }

  Widget _field(Map<String, dynamic> f) {
    final nama = f['nama'] as String;
    final label = '${f['label']}${f['wajib'] == true ? ' *' : ''}';
    final galat = (_galat[nama] as List?)?.join(' ');
    final bantuan = (f['bantuan'] ?? '').toString();
    switch (f['tipe']) {
      case 'bool':
        _nilai.putIfAbsent(nama, () => f['nilai'] == true);
        return SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(f['label']),
          subtitle: galat != null ? Text(galat, style: const TextStyle(color: Warna.merah)) : null,
          value: _nilai[nama] == true,
          onChanged: (v) => setState(() => _nilai[nama] = v),
        );
      case 'pilih':
        _nilai.putIfAbsent(nama, () => '${f['nilai']}');
        final pilihan = [for (final p in f['pilihan']) (p[0].toString(), p[1].toString())];
        final ada = pilihan.any((p) => p.$1 == _nilai[nama]);
        return DropdownButtonFormField<String>(
          initialValue: ada ? _nilai[nama] : null,
          isExpanded: true,
          decoration: InputDecoration(labelText: label, errorText: galat, helperText: bantuan.isEmpty ? null : bantuan),
          items: [for (final p in pilihan) DropdownMenuItem(value: p.$1, child: Text(p.$2, overflow: TextOverflow.ellipsis))],
          onChanged: (v) => setState(() => _nilai[nama] = v ?? ''),
        );
      default:
        final c = _ketik.putIfAbsent(nama, () => TextEditingController(text: '${f['nilai']}'));
        return TextField(
          controller: c,
          obscureText: f['tipe'] == 'password',
          maxLines: f['tipe'] == 'panjang' ? 3 : 1,
          keyboardType: f['tipe'] == 'angka' ? TextInputType.number : TextInputType.text,
          decoration: InputDecoration(
            labelText: label,
            errorText: galat,
            helperText: bantuan.isEmpty ? null : bantuan,
            helperMaxLines: 3,
            hintText: switch (f['tipe']) { 'tanggal' => 'YYYY-MM-DD', 'jam' => 'HH:MM', _ => null },
          ),
        );
    }
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, dynamic>>(
        future: _form,
        builder: (context, snap) {
          final d = snap.data;
          return Scaffold(
            appBar: AppBar(title: Text(d?['judul'] ?? 'Memuat...'), actions: [
              if (widget.id != null && d != null)
                IconButton(tooltip: 'Hapus', icon: const Icon(Icons.delete_outline), onPressed: () => _hapus('${d['nama']}')),
            ]),
            body: snap.hasError
                ? KeadaanKosong(ikon: Icons.cloud_off, judul: 'Gagal memuat', keterangan: '${snap.error}')
                : d == null
                    ? const Center(child: CircularProgressIndicator())
                    : ListView(padding: const EdgeInsets.all(16), children: [
                        for (final f in d['field']) ...[_field(Map<String, dynamic>.from(f)), const SizedBox(height: 12)],
                        const SizedBox(height: 8),
                        FilledButton(
                          onPressed: _menyimpan ? null : _simpan,
                          child: _menyimpan
                              ? const SizedBox(width: 22, height: 22,
                                  child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white))
                              : const Text('Simpan'),
                        ),
                      ]),
          );
        },
      );
}
