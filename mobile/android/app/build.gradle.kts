import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Push notification: plugin Firebase hanya dipasang kalau file konfigurasinya ada,
// jadi APK tetap bisa dibuat walaupun Firebase belum disiapkan.
if (file("google-services.json").exists()) {
    apply(plugin = "com.google.gms.google-services")
}

// Kunci tanda tangan APK (keystore). Harus SAMA di setiap build, kalau tidak HP menolak update.
// Dibaca dari android/key.properties (lokal) atau variabel lingkungan (GitHub Actions).
val kunci = Properties().apply {
    val f = rootProject.file("key.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}
fun nilaiKunci(nama: String, env: String): String? = kunci.getProperty(nama) ?: System.getenv(env)

android {
    namespace = "id.jadwalin.jadwalin"
    compileSdk = 37   // dibutuhkan flutter_local_notifications & androidx.core terbaru
    ndkVersion = flutter.ndkVersion

    compileOptions {
        // dibutuhkan flutter_local_notifications
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "id.jadwalin.jadwalin"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        create("release") {
            val jalur = nilaiKunci("storeFile", "KEYSTORE_PATH")
            if (jalur != null) {
                storeFile = file(jalur)
                storePassword = nilaiKunci("storePassword", "KEYSTORE_PASSWORD")
                keyAlias = nilaiKunci("keyAlias", "KEY_ALIAS")
                keyPassword = nilaiKunci("keyPassword", "KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            // Pakai keystore rilis kalau tersedia; kalau tidak (uji coba lokal) pakai kunci debug.
            signingConfig = if (nilaiKunci("storeFile", "KEYSTORE_PATH") != null)
                signingConfigs.getByName("release") else signingConfigs.getByName("debug")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
