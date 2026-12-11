import 'package:material_ui/material_ui.dart';

/// Warna dan gaya yang sama dengan versi web (static/css/app.css).
class Warna {
  static const biru = Color(0xFF1F6FEB);
  static const biruMuda = Color(0xFFE8F0FE);
  static const latar = Color(0xFFF5F7FA);
  static const garis = Color(0xFFE5E7EB);
  static const redup = Color(0xFF6B7280);
  static const hijau = Color(0xFF15803D);
  static const merah = Color(0xFFDC2626);
  static const kuning = Color(0xFFA16207);

  // warna blok jadwal
  static const tetap = Color(0xFF2563EB);
  static const insidental = Color(0xFFEA580C);
  static const menunggu = Color(0xFFCA8A04);
  static const konsultasi = Color(0xFF7C3AED);
  static const antre = Color(0xFF64748B);
  static const mati = Color(0xFF9CA3AF);

  /// Warna garis kiri kartu jadwal, sama aturannya dengan web.
  static Color untukBooking(String jenis, String status) {
    if (status == 'DIBATALKAN' || status == 'DITOLAK') return mati;
    if (status == 'MENUNGGU') return menunggu;
    if (status == 'ANTRE') return antre;
    return switch (jenis) { 'TETAP' => tetap, 'KONSULTASI' => konsultasi, _ => insidental };
  }
}

ThemeData temaJadwalin() {
  final skema = ColorScheme.fromSeed(seedColor: Warna.biru, primary: Warna.biru, surface: Colors.white);
  return ThemeData(
    colorScheme: skema,
    scaffoldBackgroundColor: Warna.latar,
    appBarTheme: const AppBarTheme(
        backgroundColor: Colors.white, foregroundColor: Color(0xFF1F2937), elevation: 0, scrolledUnderElevation: 1,
        centerTitle: false, titleTextStyle: TextStyle(fontFamily: 'Roboto', fontSize: 19, fontWeight: FontWeight.w700, color: Color(0xFF1F2937))),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14), side: const BorderSide(color: Warna.garis)),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Warna.garis)),
      enabledBorder:
          OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFCBD5E1))),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
          minimumSize: const Size(0, 48), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12))),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
          minimumSize: const Size(0, 44), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12))),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.white,
      indicatorColor: Warna.biruMuda,
      labelTextStyle: WidgetStateProperty.resolveWith((s) => TextStyle(
          fontSize: 11.5,
          fontWeight: s.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w500,
          color: s.contains(WidgetState.selected) ? Warna.biru : Warna.redup)),
    ),
  );
}
