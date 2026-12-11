import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/lainnya.dart';
import '../services/sesi.dart';
import '../tema.dart';
import '../widgets/umum.dart';

class NotifikasiScreen extends StatefulWidget {
  const NotifikasiScreen({super.key});

  @override
  State<NotifikasiScreen> createState() => _NotifikasiScreenState();
}

class _NotifikasiScreenState extends State<NotifikasiScreen> {
  Future<List<Notifikasi>> _muat() async {
    final sesi = context.read<Sesi>();
    final data = await sesi.api.notifikasi();
    // Membuka layar ini = semua dianggap sudah dibaca (sama seperti web).
    if (data.any((n) => !n.dibaca)) {
      await sesi.api.tandaiNotifikasiDibaca();
      sesi.segarkan();
    }
    return data;
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Notifikasi')),
        body: Pemuat<List<Notifikasi>>(
          muat: _muat,
          isi: (context, data, muatUlang) => data.isEmpty
              ? const KeadaanKosong(ikon: Icons.notifications_none, judul: 'Belum ada notifikasi',
                  keterangan: 'Pemberitahuan jadwal dipindah atau pengajuan disetujui akan muncul di sini.')
              : RefreshIndicator(
                  onRefresh: muatUlang,
                  child: ListView.separated(
                    padding: const EdgeInsets.all(14),
                    itemCount: data.length,
                    separatorBuilder: (_, _) => const SizedBox(height: 8),
                    itemBuilder: (_, i) {
                      final n = data[i];
                      return Card(
                        color: n.dibaca ? Colors.white : Warna.biruMuda,
                        child: ListTile(
                          leading: const Icon(Icons.notifications_active_outlined, color: Warna.biru),
                          title: Text(n.judul, style: const TextStyle(fontWeight: FontWeight.w600)),
                          subtitle: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            if (n.isi.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 2), child: Text(n.isi)),
                            const SizedBox(height: 4),
                            Text(DateFormat('d MMM yyyy, HH.mm', 'id').format(n.waktu),
                                style: const TextStyle(fontSize: 12, color: Warna.redup)),
                          ]),
                        ),
                      );
                    },
                  ),
                ),
        ),
      );
}
