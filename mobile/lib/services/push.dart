import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import 'api_client.dart';

/// Push notification lewat Firebase Cloud Messaging.
///
/// - Aplikasi ditutup / di latar: Android menampilkan notifikasinya sendiri.
/// - Aplikasi sedang dibuka: kita tampilkan manual dengan flutter_local_notifications.
/// Kalau file google-services.json belum dipasang saat build, Firebase gagal dimulai
/// dan push dimatikan tanpa membuat aplikasi error (notifikasi tetap ada di ikon lonceng).
class PushService {
  static final _lokal = FlutterLocalNotificationsPlugin();
  static const _kanal = AndroidNotificationChannel('jadwalin', 'Jadwalin',
      description: 'Jadwal dipindah, booking disetujui, dan pemberitahuan lain', importance: Importance.high);
  static bool aktif = false;

  /// Dipanggil saat notifikasi diketuk (aplikasi membuka layar notifikasi).
  static void Function()? saatDiketuk;

  static Future<void> mulai() async {
    try {
      await Firebase.initializeApp();
    } catch (_) {
      aktif = false; // belum dikonfigurasi
      return;
    }
    aktif = true;
    await _lokal.initialize(
      settings: const InitializationSettings(android: AndroidInitializationSettings('@mipmap/ic_launcher')),
      onDidReceiveNotificationResponse: (_) => saatDiketuk?.call(),
    );
    await _lokal
        .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
        ?.createNotificationChannel(_kanal);

    FirebaseMessaging.onMessage.listen((pesan) {
      final n = pesan.notification;
      if (n == null) return;
      _lokal.show(
        id: pesan.hashCode,
        title: n.title,
        body: n.body,
        notificationDetails: NotificationDetails(
          android: AndroidNotificationDetails(_kanal.id, _kanal.name,
              channelDescription: _kanal.description, importance: Importance.high, priority: Priority.high),
        ),
      );
    });
    FirebaseMessaging.onMessageOpenedApp.listen((_) => saatDiketuk?.call());
  }

  /// Minta izin notifikasi (Android 13+) lalu kirim token HP ini ke server.
  static Future<String?> daftarkan(ApiClient api) async {
    if (!aktif) return null;
    try {
      await FirebaseMessaging.instance.requestPermission();
      // getToken (token FCM klasik) dipakai karena server mengirim lewat FCM HTTP v1 dengan field "token".
      // ignore: deprecated_member_use
      final token = await FirebaseMessaging.instance.getToken();
      if (token == null) return null;
      await api.daftarPerangkat(token);
      // ignore: deprecated_member_use
      FirebaseMessaging.instance.onTokenRefresh.listen((t) => api.daftarPerangkat(t));
      return token;
    } catch (_) {
      return null;
    }
  }
}
