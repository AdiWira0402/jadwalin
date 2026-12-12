// Tes tampilan: membuka setiap layar utama dengan data contoh dari server Django (test/data/contoh.json),
// memastikan tidak ada error, lalu menyimpan screenshot ke test/screenshot/.
// Jalankan: flutter test --update-goldens test/tampilan_test.dart
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:jadwalin/models/pengguna.dart';
import 'package:jadwalin/screens/beranda.dart';
import 'package:jadwalin/screens/login.dart';
import 'package:jadwalin/services/api_client.dart';
import 'package:jadwalin/services/sesi.dart';
import 'package:jadwalin/tema.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

late Map<String, dynamic> contoh;

Future<void> muatFont() async {
  final dir = '${Platform.environment['FLUTTER_ROOT'] ?? '${Platform.environment['HOME']}/flutter'}/bin/cache/artifacts/material_fonts';
  Future<void> muat(String keluarga, List<String> file) async {
    final l = FontLoader(keluarga);
    for (final f in file) {
      l.addFont(Future.value(ByteData.sublistView(File('$dir/$f').readAsBytesSync())));
    }
    await l.load();
  }

  await muat('Roboto', ['Roboto-Regular.ttf', 'Roboto-Medium.ttf', 'Roboto-Bold.ttf', 'Roboto-Black.ttf']);
  await muat('MaterialIcons', ['MaterialIcons-Regular.otf']);
}

/// Server palsu: menjawab dengan JSON asli yang direkam dari Django.
ApiClient apiPalsu(String user) {
  final data = contoh[user] as Map<String, dynamic>;
  return ApiClient(
    server: 'https://contoh.test',
    token: 'x',
    klien: MockClient((req) async {
      final path = req.url.path.replaceFirst('/api/v1/', '');
      final isi = data[path];
      if (isi == null) return http.Response('{"detail":"tidak ada"}', 404);
      return http.Response.bytes(utf8.encode(jsonEncode(isi)), 200, headers: {'content-type': 'application/json'});
    }),
  );
}

Future<void> tampilkan(WidgetTester tester, Widget layar, {String? user}) async {
  tester.view.physicalSize = const Size(1080, 2280);
  tester.view.devicePixelRatio = 2.75;
  final sesi = Sesi();
  if (user != null) {
    sesi.api = apiPalsu(user);
    sesi.pengguna = Pengguna.fromJson(contoh[user]['saya/']);
  } else {
    sesi.api = ApiClient(server: 'https://contoh.test');
  }
  sesi.siap = true;
  await tester.pumpWidget(ChangeNotifierProvider.value(
    value: sesi,
    child: MaterialApp(debugShowCheckedModeBanner: false, theme: temaJadwalin().copyWith(), home: layar),
  ));
  for (var i = 0; i < 6; i++) {
    await tester.pump(const Duration(milliseconds: 300));
  }
}

Future<void> ketukTab(WidgetTester tester, String label) async {
  await tester.tap(find.text(label).last);
  for (var i = 0; i < 6; i++) {
    await tester.pump(const Duration(milliseconds: 300));
  }
}

void main() {
  setUpAll(() async {
    contoh = jsonDecode(File('test/data/contoh.json').readAsStringSync());
    await initializeDateFormatting('id');
    await muatFont();
  });

  testWidgets('login', (tester) async {
    await tester.runAsync(() => tampilkan(tester, const LoginScreen()));
    await tester.pump();
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/01-login.png'));
  });

  testWidgets('dosen: jadwal, cari ruang, asisten', (tester) async {
    await tester.runAsync(() async {
      await tampilkan(tester, const BerandaScreen(), user: 'ayu.anggreni');
      await Future.delayed(const Duration(milliseconds: 300));
    });
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Jadwal Saya'), findsOneWidget);
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/02-dosen-jadwal.png'));
    await tester.runAsync(() async {
      await ketukTab(tester, 'Cari Ruang');
    });
    await tester.runAsync(() async {
      await tester.tap(find.widgetWithText(FilledButton, 'Cari'));
      await Future.delayed(const Duration(milliseconds: 400));
    });
    await tester.pump(const Duration(seconds: 1));
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/03-dosen-cari-ruang.png'));
    await tester.runAsync(() async {
      await tester.tap(find.text('Filter lainnya'));
    });
    for (var i = 0; i < 8; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/03b-cari-ruang-filter.png'));
  });

  testWidgets('korti: asisten AI', (tester) async {
    await tester.runAsync(() async {
      await tampilkan(tester, const BerandaScreen(), user: '24511101');
      await ketukTab(tester, 'Asisten');
      await Future.delayed(const Duration(milliseconds: 500));
    });
    for (var i = 0; i < 5; i++) {
      await tester.pump(const Duration(milliseconds: 300));
    }
    expect(find.text('Asisten AI'), findsOneWidget);
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/04-korti-asisten.png'));
  });

  testWidgets('admin: ringkasan dan pengajuan', (tester) async {
    await tester.runAsync(() async {
      await tampilkan(tester, const BerandaScreen(), user: 'admin');
      await Future.delayed(const Duration(milliseconds: 400));
    });
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Ringkasan'), findsWidgets);
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/05-admin-ringkasan.png'));
    await tester.runAsync(() async {
      await tester.tap(find.text('Booking hari ini'));
      for (var i = 0; i < 6; i++) {
        await tester.pump(const Duration(milliseconds: 300));
      }
      await Future.delayed(const Duration(milliseconds: 400));
    });
    await tester.pump(const Duration(seconds: 1));
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/05b-admin-detail-booking.png'));
    await tester.pageBack();
    await tester.pump(const Duration(seconds: 1));
    await tester.runAsync(() async {
      await ketukTab(tester, 'Pengajuan');
      await Future.delayed(const Duration(milliseconds: 400));
    });
    await tester.pump(const Duration(seconds: 1));
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/06-admin-pengajuan.png'));
  });

  testWidgets('profil', (tester) async {
    await tester.runAsync(() async {
      await tampilkan(tester, const BerandaScreen(), user: '24511101');
      await ketukTab(tester, 'Profil');
    });
    await tester.pump(const Duration(seconds: 1));
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshot/07-profil.png'));
  });
}
