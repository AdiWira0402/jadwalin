/// Pengaturan aplikasi yang ditentukan saat build.
///
/// Alamat server bisa diganti saat build tanpa mengubah kode:
///   flutter build apk --dart-define=SERVER_URL=https://jadwalin-production-ed122807.up.railway.app
class Config {
  static const String serverDefault =
      String.fromEnvironment('SERVER_URL', defaultValue: 'https://jadwalin-production-ed122807.up.railway.app');

  /// Batas waktu request. Server gratis bisa "tertidur" dan butuh ~1 menit untuk bangun.
  static const Duration batasWaktu = Duration(seconds: 70);

  static const String namaApp = 'Jadwalin';
}
