"""
Pengaturan Django untuk Jadwalin.

Semua nilai rahasia dan yang berbeda antar komputer (secret key, database,
mode debug) dibaca dari file .env, bukan ditulis di kode. Lihat .env.example.
"""
from pathlib import Path
import os

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(nama, default=False):
    return os.getenv(nama, str(default)).strip().lower() in ("1", "true", "ya", "yes", "on")


def env_list(nama, default=""):
    return [x.strip() for x in os.getenv(nama, default).split(",") if x.strip()]


DEBUG = env_bool("DEBUG", False)
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-tidak-aman-ganti-di-env"
    else:
        raise RuntimeError("SECRET_KEY wajib diisi di file .env saat DEBUG=False")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")
# Di Render, alamat https://<nama>.onrender.com otomatis diizinkan (variabel ini diisi oleh Render).
RENDER_HOST = os.getenv("RENDER_EXTERNAL_HOSTNAME", "")
if RENDER_HOST:
    ALLOWED_HOSTS.append(RENDER_HOST)
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_HOST}")
# Di Railway, alamat https://<nama>.up.railway.app juga otomatis diizinkan.
RAILWAY_HOST = os.getenv("RAILWAY_PUBLIC_DOMAIN", "")
DI_RAILWAY = bool(os.getenv("RAILWAY_ENVIRONMENT_NAME"))
if RAILWAY_HOST:
    ALLOWED_HOSTS.append(RAILWAY_HOST)
    CSRF_TRUSTED_ORIGINS.append(f"https://{RAILWAY_HOST}")
if DI_RAILWAY:
    # Pemeriksa kesehatan Railway memanggil /sehat/ dengan host ini.
    ALLOWED_HOSTS.append("healthcheck.railway.app")

# Versi aplikasi. Hanya ditampilkan di Profil > Tentang aplikasi.
APP_NAME = "Jadwalin"
APP_VERSION = "3.2.0"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "rest_framework",
    "rest_framework.authtoken",
    "axes",
    "apps.core",
    "apps.akun",
    "apps.akademik",
    "apps.booking",
    "apps.master",
    "apps.api",
    "apps.asisten",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.akun.middleware.PeranMiddleware",
    "apps.akun.middleware.WajibGantiPasswordMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.aplikasi",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------------------
# Database. Contoh DATABASE_URL:
#   MySQL Laragon : mysql://root:@127.0.0.1:3306/jadwalin
#   PostgreSQL    : postgres://user:pass@host:5432/jadwalin
#   SQLite (cepat): sqlite:///db.sqlite3
# ---------------------------------------------------------------------------
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}")
DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=60, conn_health_checks=True)}
if DATABASES["default"]["ENGINE"] == "django.db.backends.mysql":
    import pymysql

    pymysql.version_info = (2, 2, 1, "final", 0)
    pymysql.install_as_MySQLdb()
    DATABASES["default"].setdefault("OPTIONS", {})
    DATABASES["default"]["OPTIONS"].update(
        {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"}
    )

AUTH_USER_MODEL = "akun.User"
LOGIN_URL = "akun:login"
LOGIN_REDIRECT_URL = "core:beranda"
LOGOUT_REDIRECT_URL = "akun:login"

# Argon2 = algoritma hash password yang direkomendasikan OWASP.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
# Aturan password: minimal 6 karakter (permintaan prodi supaya mudah diingat).
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 6}},
]

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "apps.akun.backends.UsernameAtauNomorInduk",   # username ATAU NIM/NIP
]

# Kunci login sementara setelah 5x salah (per username + IP), selama 15 menit.
AXES_FAILURE_LIMIT = int(os.getenv("AXES_FAILURE_LIMIT", "5"))
AXES_COOLOFF_TIME = 0.25  # jam
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "akun/terkunci.html"
AXES_ENABLED = env_bool("AXES_ENABLED", True)
# Di hosting (Render), semua request lewat proxy. IP asli pengguna ada di header X-Forwarded-For,
# kalau tidak dipakai semua orang dianggap satu IP dan bisa saling terkunci.
if env_bool("DI_BELAKANG_PROXY", bool(RENDER_HOST) or DI_RAILWAY):
    AXES_IPWARE_PROXY_COUNT = 1
    AXES_IPWARE_META_PRECEDENCE_ORDER = ["HTTP_X_FORWARDED_FOR", "REMOTE_ADDR"]

LANGUAGE_CODE = "id"
TIME_ZONE = os.getenv("TIME_ZONE", "Asia/Makassar")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Batas ukuran upload CSV / ZIP (5 MB).
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# ---------------------------------------------------------------------------
# Keamanan sesi & cookie
# ---------------------------------------------------------------------------
SESSION_COOKIE_AGE = 60 * 60 * 12          # login berlaku 12 jam
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
CSRF_FAILURE_VIEW = "apps.core.errors.csrf_gagal"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    # Pemeriksa kesehatan hosting memanggil lewat http biasa, jangan dialihkan ke https.
    SECURE_REDIRECT_EXEMPT = [r"^sehat/$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# ---------------------------------------------------------------------------
# API (Django REST Framework) untuk aplikasi mobile native di masa depan
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "20/min", "user": "120/min"},
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "jadwalin.audit": {"handlers": ["console"], "level": "INFO"},
        "django.security": {"handlers": ["console"], "level": "WARNING"},
        # Error 500 ditulis ke log hosting (Railway/Render > Logs) supaya bisa dilacak.
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}

# Aturan bisnis yang bisa diatur tanpa ubah kode
JAM_BUKA = os.getenv("JAM_BUKA", "07:00")
JAM_TUTUP = os.getenv("JAM_TUTUP", "23:20")
BATAS_JAM_INSIDENTAL = 4

# ---------------------------------------------------------------------------
# Asisten AI.
#   Gemini (gratis, bawaan) : AI_PENYEDIA=gemini   AI_MODEL=gemini-3.5-flash-lite   (AI_BASE_URL tidak dipakai)
#   DeepSeek                : AI_PENYEDIA=openai   AI_BASE_URL=https://api.deepseek.com   AI_MODEL=deepseek-flash
#   Qwen                    : AI_PENYEDIA=openai   AI_BASE_URL=https://dashscope-intl.aliyuncs.com/compatible-mode/v1  AI_MODEL=qwen-plus
# AI_API_KEY kosong = fitur asisten nonaktif (aplikasi lain tetap jalan).
# ---------------------------------------------------------------------------
AI_PENYEDIA = os.getenv("AI_PENYEDIA", "gemini").strip().lower()
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
AI_MODEL = os.getenv("AI_MODEL", "gemini-3.5-flash-lite")
# Dipakai berurutan kalau model utama sedang sibuk (error 503 "high demand").
AI_MODEL_CADANGAN = env_list("AI_MODEL_CADANGAN", "gemini-3.5-flash,gemini-3.6-flash")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_KUOTA_HARIAN = int(os.getenv("AI_KUOTA_HARIAN", "30"))

# Push notification Firebase: isi JSON service account (satu baris). Kosong = push dimatikan.
FCM_KREDENSIAL = os.getenv("FCM_KREDENSIAL", "")
# Link unduh APK terbaru (GitHub Releases). Tampil di halaman /unduh/ dan dipakai cek update aplikasi.
APK_URL = os.getenv("APK_URL", "")
APK_VERSI = os.getenv("APK_VERSI", "1.0.0")
# Kalau diisi (pemilik/nama-repo), versi & link APK diambil otomatis dari GitHub Releases.
APK_REPO = os.getenv("APK_REPO", "")
