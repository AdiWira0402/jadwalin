import 'package:material_ui/material_ui.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/push.dart';
import '../models/pengguna.dart';
import '../services/sesi.dart';
import '../tema.dart';
import 'beranda.dart';
import 'ganti_password.dart';
import 'riwayat.dart';

class ProfilScreen extends StatelessWidget {
  const ProfilScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final sesi = context.watch<Sesi>();
    final p = sesi.pengguna!;
    return Scaffold(
      appBar: AppBar(title: const Text('Profil'), actions: const [TombolNotif()]),
      body: RefreshIndicator(
        onRefresh: sesi.segarkan,
        child: ListView(padding: const EdgeInsets.all(14), children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(children: [
                CircleAvatar(
                  radius: 28,
                  backgroundColor: Warna.biruMuda,
                  child: Text(p.inisial, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: Warna.biru)),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(p.nama, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                    Text(p.kelasTampil != null ? '${p.namaRole} · ${p.kelasTampil}' : p.namaRole,
                        style: const TextStyle(color: Warna.redup)),
                  ]),
                ),
              ]),
            ),
          ),
          if (p.wajibGantiPassword)
            Card(
              color: const Color(0xFFFEF9C3),
              margin: const EdgeInsets.only(top: 10),
              child: ListTile(
                leading: const Icon(Icons.warning_amber, color: Warna.kuning),
                title: const Text('Password masih password awal'),
                subtitle: const Text('Ketuk untuk menggantinya sekarang.'),
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const GantiPasswordScreen())),
              ),
            ),
          const SizedBox(height: 10),
          Card(
            child: Column(children: [
              for (final i in p.info)
                ListTile(dense: true, title: Text(i.key, style: const TextStyle(color: Warna.redup)),
                    trailing: Text(i.value, style: const TextStyle(fontWeight: FontWeight.w600))),
            ]),
          ),
          if (p.mataKuliahTerkait.isNotEmpty) ...[
            const SizedBox(height: 10),
            Card(
              child: ExpansionTile(
                shape: const Border(),
                title: Text(p.role == 'DOSEN' ? 'Mata kuliah yang diampu' : 'Mata kuliah kelasku'),
                children: [
                  // Satu baris per mata kuliah; kelas (atau dosen) yang terkait ditampilkan di bawahnya.
                  for (final e in _perMataKuliah(p.mataKuliahTerkait).entries)
                    ListTile(
                      dense: true,
                      title: Text(e.key, style: const TextStyle(fontWeight: FontWeight.w600)),
                      subtitle: Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Wrap(spacing: 4, runSpacing: 4, children: [
                          for (final k in e.value)
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                              decoration: BoxDecoration(color: Warna.biruMuda, borderRadius: BorderRadius.circular(20)),
                              child: Text(k, style: const TextStyle(fontSize: 12, color: Warna.biru)),
                            ),
                        ]),
                      ),
                      trailing: Text('${e.value.length} ${p.role == 'DOSEN' ? 'kelas' : 'dosen'}',
                          style: const TextStyle(color: Warna.redup, fontSize: 12)),
                    ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 10),
          Card(
            child: Column(children: [
              ListTile(
                leading: const Icon(Icons.history),
                title: const Text('Riwayat booking'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.push(
                    context, MaterialPageRoute(builder: (_) => const RiwayatScreen(denganAppBarKembali: true))),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.lock_outline),
                title: const Text('Ganti password'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const GantiPasswordScreen())),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.open_in_browser),
                title: const Text('Buka versi web'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => launchUrl(Uri.parse('${sesi.api.server}/'), mode: LaunchMode.externalApplication),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.notifications_active_outlined),
                title: const Text('Push notification'),
                trailing: Text(PushService.aktif && sesi.tokenPerangkat != null ? 'Aktif' : 'Tidak aktif',
                    style: const TextStyle(color: Warna.redup)),
              ),
            ]),
          ),
          const SizedBox(height: 10),
          FutureBuilder<PackageInfo>(
            future: PackageInfo.fromPlatform(),
            builder: (_, s) => Card(
              child: ListTile(
                leading: const Icon(Icons.info_outline),
                title: const Text('Tentang aplikasi'),
                subtitle: Text('Jadwalin ${s.data?.version ?? ''} · server ${Uri.parse(sesi.api.server).host}'),
              ),
            ),
          ),
          const SizedBox(height: 16),
          OutlinedButton.icon(
            style: OutlinedButton.styleFrom(foregroundColor: Warna.merah),
            onPressed: () async {
              final ya = await showDialog<bool>(
                context: context,
                builder: (c) => AlertDialog(
                  title: const Text('Keluar dari Jadwalin?'),
                  actions: [
                    TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Batal')),
                    FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Keluar')),
                  ],
                ),
              );
              if (ya == true) sesi.keluar();
            },
            icon: const Icon(Icons.logout),
            label: const Text('Keluar'),
          ),
        ]),
      ),
    );
  }
}

/// Kelompokkan daftar (mata kuliah, kelas/dosen) menjadi {mata kuliah: [kelas/dosen, ...]}.
Map<String, List<String>> _perMataKuliah(List<MataKuliahTerkait> daftar) {
  final hasil = <String, List<String>>{};
  for (final m in daftar) {
    final isi = hasil.putIfAbsent(m.mataKuliah, () => []);
    final label = m.kelasTampil ?? m.dosen;
    if (label != null && label.isNotEmpty && !isi.contains(label)) isi.add(label);
  }
  return hasil;
}

