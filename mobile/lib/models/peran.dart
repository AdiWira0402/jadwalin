import 'package:material_ui/material_ui.dart';

/// Satu tab di menu bawah.
enum MenuTab {
  ringkasan('Ringkasan', Icons.space_dashboard_outlined, Icons.space_dashboard),
  pengajuan('Pengajuan', Icons.fact_check_outlined, Icons.fact_check),
  jadwal('Jadwal', Icons.calendar_month_outlined, Icons.calendar_month),
  cariRuang('Cari Ruang', Icons.search, Icons.search),
  konsultasi('Konsultasi', Icons.forum_outlined, Icons.forum),
  asisten('Asisten', Icons.auto_awesome_outlined, Icons.auto_awesome),
  riwayat('Riwayat', Icons.history, Icons.history),
  profil('Profil', Icons.person_outline, Icons.person);

  final String label;
  final IconData ikon;
  final IconData ikonAktif;
  const MenuTab(this.label, this.ikon, this.ikonAktif);
}

/// Polymorphism (sama seperti class role di Django):
/// setiap role menentukan sendiri menu apa saja yang ia punya, tanpa if-else di layar.
abstract class Peran {
  List<MenuTab> get menu;

  factory Peran.dari(String role) => switch (role) {
        'ADMIN' => PeranAdmin(),
        'DOSEN' => PeranDosen(),
        'KORTI' => PeranKorti(),
        'ORGANISASI' => PeranOrganisasi(),
        _ => PeranMahasiswa(),
      };
}

class PeranAdmin implements Peran {
  @override
  List<MenuTab> get menu => [MenuTab.ringkasan, MenuTab.pengajuan, MenuTab.asisten, MenuTab.cariRuang, MenuTab.profil];
}

class PeranDosen implements Peran {
  @override
  List<MenuTab> get menu => [MenuTab.jadwal, MenuTab.cariRuang, MenuTab.asisten, MenuTab.konsultasi, MenuTab.profil];
}

class PeranMahasiswa implements Peran {
  @override
  List<MenuTab> get menu => [MenuTab.jadwal, MenuTab.konsultasi, MenuTab.asisten, MenuTab.riwayat, MenuTab.profil];
}

/// Korti = mahasiswa yang juga boleh booking ruangan untuk kelasnya (seperti class Korti(Mahasiswa) di Django).
class PeranKorti extends PeranMahasiswa {
  @override
  List<MenuTab> get menu => [MenuTab.jadwal, MenuTab.cariRuang, MenuTab.asisten, MenuTab.konsultasi, MenuTab.profil];
}

class PeranOrganisasi implements Peran {
  @override
  List<MenuTab> get menu => [MenuTab.jadwal, MenuTab.cariRuang, MenuTab.asisten, MenuTab.riwayat, MenuTab.profil];
}
