import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/lainnya.dart';
import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/umum.dart';
import 'beranda.dart';
import 'master.dart';

/// Ringkasan untuk admin: angka penting hari ini + grafik booking 7 hari.
class RingkasanAdminScreen extends StatelessWidget {
  const RingkasanAdminScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final sesi = context.watch<Sesi>();
    return Scaffold(
      appBar: AppBar(title: const Text('Ringkasan'), actions: const [TombolNotif()]),
      body: Pemuat<RingkasanAdmin>(
        muat: sesi.api.ringkasanAdmin,
        isi: (context, r, muatUlang) => RefreshIndicator(
          onRefresh: muatUlang,
          child: ListView(padding: const EdgeInsets.all(14), children: [
            Text('Halo, ${sesi.pengguna!.nama}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
            Text(DateFormat('EEEE, d MMMM yyyy', 'id').format(DateTime.now()), style: const TextStyle(color: Warna.redup)),
            const SizedBox(height: 14),
            GridView.count(
              crossAxisCount: 2,
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              mainAxisSpacing: 10,
              crossAxisSpacing: 10,
              childAspectRatio: 1.55,
              children: [
                _Angka('Pengajuan menunggu', r.pengajuanMenunggu, Icons.fact_check_outlined,
                    r.pengajuanMenunggu > 0 ? Warna.kuning : Warna.hijau,
                    onTap: () => _buka(context, const PengajuanScreen())),
                _Angka('Booking hari ini', r.bookingHariIni, Icons.event_note_outlined, Warna.biru,
                    onTap: () => _buka(context, const DetailRingkasanScreen('booking'))),
                _Angka('Ruang terpakai', r.ruanganTerpakai, Icons.meeting_room_outlined, Warna.tetap,
                    keterangan: 'dari ${r.ruanganAktif} ruang',
                    onTap: () => _buka(context, const DetailRingkasanScreen('ruangan'))),
                _Angka('Antrean', r.antrean, Icons.hourglass_top, Warna.antre,
                    onTap: () => _buka(context, const DetailRingkasanScreen('antrean'))),
                _Angka('Permintaan reset', r.permintaanReset, Icons.key_outlined,
                    r.permintaanReset > 0 ? Warna.merah : Warna.redup,
                    onTap: () => _buka(context, const DetailRingkasanScreen('reset'))),
                _Angka('Pengguna aktif', r.pengguna, Icons.people_outline, Warna.konsultasi,
                    onTap: () => _buka(context, const DetailRingkasanScreen('pengguna'))),
              ],
            ),
            const JudulBagian('Booking 7 hari ke depan'),
            Card(child: Padding(padding: const EdgeInsets.fromLTRB(12, 16, 12, 10), child: _Grafik(r.booking7Hari,
                    onTap: (t) => _buka(context, DetailRingkasanScreen('booking', tanggal: t))))),
            const SizedBox(height: 14),
            if (r.permintaanReset > 0)
              Card(
                child: ListTile(
                  leading: const Icon(Icons.key_outlined, color: Warna.merah),
                  title: Text('${r.permintaanReset} permintaan reset password'),
                  subtitle: const Text('Verifikasi identitas dulu, lalu proses di versi web.'),
                  trailing: const Icon(Icons.open_in_new),
                  onTap: () => launchUrl(Uri.parse('${sesi.api.server}/akun/permintaan-reset/'),
                      mode: LaunchMode.externalApplication),
                ),
              ),
            Card(
              child: ListTile(
                leading: const Icon(Icons.storage_outlined, color: Warna.biru),
                title: const Text('Data master'),
                subtitle: const Text('Lihat, cari, tambah, ubah data. Impor lewat Asisten AI.'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const MasterScreen())),
              ),
            ),
          ]),
        ),
      ),
    );
  }
}

void _buka(BuildContext context, Widget layar) =>
    Navigator.push(context, MaterialPageRoute(builder: (_) => layar));

/// Detail satu kartu ringkasan (booking hari ini / per tanggal, ruang terpakai, antrean, reset, pengguna).
class DetailRingkasanScreen extends StatelessWidget {
  final String jenis;
  final DateTime? tanggal;
  const DetailRingkasanScreen(this.jenis, {super.key, this.tanggal});

  @override
  Widget build(BuildContext context) {
    final sesi = context.read<Sesi>();
    return Pemuat<Map<String, dynamic>>(
      muat: () => sesi.api.ringkasanDetail(jenis, tanggal: tanggal),
      isi: (context, d, muatUlang) {
        final item = List<Map<String, dynamic>>.from(d['item'] ?? const []);
        return Scaffold(
          appBar: AppBar(title: Text(d['judul'] ?? 'Detail')),
          body: RefreshIndicator(
            onRefresh: muatUlang,
            child: ListView(padding: const EdgeInsets.all(14), children: [
              if (item.isEmpty)
                const Padding(
                    padding: EdgeInsets.only(top: 40),
                    child: Center(child: Text('Tidak ada data.', style: TextStyle(color: Warna.redup)))),
              if (item.isNotEmpty)
                Card(
                  child: Column(children: [
                    for (var i = 0; i < item.length; i++) ...[
                      if (i > 0) const Divider(height: 1),
                      ListTile(
                        title: Text('${item[i]['judul']}', style: const TextStyle(fontWeight: FontWeight.w600)),
                        subtitle: (item[i]['sub'] ?? '').toString().isEmpty ? null : Text('${item[i]['sub']}'),
                        trailing: Text('${item[i]['ket'] ?? ''}', style: const TextStyle(color: Warna.redup)),
                      ),
                    ],
                  ]),
                ),
              if (jenis == 'pengguna' || jenis == 'reset') ...[
                const SizedBox(height: 10),
                Card(
                  child: ListTile(
                    leading: Icon(jenis == 'pengguna' ? Icons.people_outline : Icons.open_in_new),
                    title: Text(jenis == 'pengguna' ? 'Kelola pengguna' : 'Proses di versi web'),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () => jenis == 'pengguna'
                        ? _buka(context, const DaftarMasterScreen(slug: 'users', judul: 'Users'))
                        : launchUrl(Uri.parse('${sesi.api.server}/akun/permintaan-reset/'),
                            mode: LaunchMode.externalApplication),
                  ),
                ),
              ],
            ]),
          ),
        );
      },
    );
  }
}

class _Angka extends StatelessWidget {
  final String label;
  final int nilai;
  final IconData ikon;
  final Color warna;
  final String? keterangan;
  final VoidCallback? onTap;
  const _Angka(this.label, this.nilai, this.ikon, this.warna, {this.keterangan, this.onTap});

  @override
  Widget build(BuildContext context) => Card(
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
            Row(children: [
              Icon(ikon, size: 20, color: warna),
              const SizedBox(width: 6),
              Expanded(child: Text(label, style: const TextStyle(fontSize: 12.5, color: Warna.redup), maxLines: 2)),
            ]),
            Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
              Text('$nilai', style: TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: warna)),
              if (keterangan != null) ...[
                const SizedBox(width: 6),
                Padding(padding: const EdgeInsets.only(bottom: 5), child: Text(keterangan!, style: const TextStyle(fontSize: 11.5, color: Warna.redup))),
              ],
            ]),
          ]),
          ),
        ),
      );
}

/// Grafik batang sederhana tanpa library tambahan.
class _Grafik extends StatelessWidget {
  final List<MapEntry<DateTime, int>> data;
  final void Function(DateTime tanggal)? onTap;
  const _Grafik(this.data, {this.onTap});

  @override
  Widget build(BuildContext context) {
    final maks = data.fold<int>(1, (m, e) => e.value > m ? e.value : m);
    return SizedBox(
      height: 150,
      child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
        for (final e in data)
          Expanded(
            child: InkWell(
              onTap: onTap == null ? null : () => onTap!(e.key),
              child: Column(mainAxisAlignment: MainAxisAlignment.end, children: [
              Text('${e.value}', style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600)),
              const SizedBox(height: 3),
              Container(
                height: 100 * e.value / maks + 2,
                margin: const EdgeInsets.symmetric(horizontal: 6),
                decoration: BoxDecoration(color: Warna.biru, borderRadius: BorderRadius.circular(5)),
              ),
              const SizedBox(height: 6),
              Text(DateFormat('EEE', 'id').format(e.key), style: const TextStyle(fontSize: 11, color: Warna.redup)),
            ]),
            ),
          ),
      ]),
    );
  }
}

/// Daftar pengajuan jadwal tetap (dari korti) yang menunggu persetujuan admin.
class PengajuanScreen extends StatelessWidget {
  const PengajuanScreen({super.key});

  Future<void> _proses(BuildContext context, Pengajuan p, bool setujui, Future<void> Function() muatUlang) async {
    final api = context.read<Sesi>().api;
    var alasan = '';
    if (!setujui) {
      final ctrl = TextEditingController();
      final ya = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('Tolak pengajuan'),
          content: TextField(controller: ctrl, decoration: const InputDecoration(labelText: 'Alasan penolakan (wajib)')),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Batal')),
            FilledButton(style: FilledButton.styleFrom(backgroundColor: Warna.merah),
                onPressed: () => Navigator.pop(c, true), child: const Text('Tolak')),
          ],
        ),
      );
      if (ya != true) return;
      alasan = ctrl.text;
    }
    if (!context.mounted) return;
    final ok = await jalankan(context, () => api.prosesPengajuan(p.id, setujui, alasan: alasan),
        berhasil: setujui ? 'Pengajuan disetujui. Pemohon mendapat notifikasi.' : 'Pengajuan ditolak.');
    if (ok) muatUlang();
  }

  @override
  Widget build(BuildContext context) {
    final api = context.read<Sesi>().api;
    return Scaffold(
      appBar: AppBar(title: const Text('Pengajuan Jadwal Tetap'), actions: const [TombolNotif()]),
      body: Pemuat<List<Pengajuan>>(
        muat: api.pengajuan,
        isi: (context, data, muatUlang) => data.isEmpty
            ? RefreshIndicator(
                onRefresh: muatUlang,
                child: ListView(children: const [
                  SizedBox(height: 80),
                  KeadaanKosong(ikon: Icons.task_alt, judul: 'Semua pengajuan sudah diproses'),
                ]),
              )
            : RefreshIndicator(
                onRefresh: muatUlang,
                child: ListView.separated(
                  padding: const EdgeInsets.all(14),
                  itemCount: data.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 10),
                  itemBuilder: (_, i) {
                    final p = data[i];
                    return Card(
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(p.keperluan, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                          const SizedBox(height: 4),
                          Text('${p.pemohon} (${p.pemohonRole})${p.kelas.isNotEmpty ? ' · ${p.kelas}' : ''}',
                              style: const TextStyle(color: Warna.redup)),
                          const SizedBox(height: 8),
                          Text('Setiap ${p.hari} ${p.jamMulai}–${p.jamSelesai} di ${p.ruangan}'),
                          Text('${p.jumlahPertemuan} pertemuan${p.mulai != null ? ', mulai ${DateFormat('d MMM yyyy', 'id').format(p.mulai!)}' : ''}',
                              style: const TextStyle(color: Warna.redup, fontSize: 13)),
                          const SizedBox(height: 12),
                          Row(children: [
                            Expanded(
                              child: FilledButton.icon(
                                  onPressed: () => _proses(context, p, true, muatUlang),
                                  icon: const Icon(Icons.check),
                                  label: const Text('Setujui')),
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: OutlinedButton(
                                  style: OutlinedButton.styleFrom(foregroundColor: Warna.merah),
                                  onPressed: () => _proses(context, p, false, muatUlang),
                                  child: const Text('Tolak')),
                            ),
                          ]),
                        ]),
                      ),
                    );
                  },
                ),
              ),
      ),
    );
  }
}
