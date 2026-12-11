"""
Push notification lewat Firebase Cloud Messaging (FCM) HTTP v1.

Alur:
1. Aplikasi Flutter meminta token FCM dari Firebase, lalu mengirimnya ke POST /api/v1/perangkat/.
2. Setiap kali Notifikasi.kirim() dipanggil, modul ini mengirim push ke semua HP milik user tujuan.
3. Token yang sudah tidak berlaku (aplikasi dihapus) otomatis dibuang.

Kredensial: isi FCM_KREDENSIAL di .env / Render dengan isi file JSON "service account" dari Firebase
(Project settings > Service accounts > Generate new private key). Kalau kosong, push dilewati
dan notifikasi tetap tersimpan di lonceng aplikasi.
"""
import json
import logging
import threading

from django.conf import settings
from django.db import close_old_connections, connection, transaction

log = logging.getLogger("jadwalin.audit")
URL = "https://fcm.googleapis.com/v1/projects/{proyek}/messages:send"
SCOPE = ["https://www.googleapis.com/auth/firebase.messaging"]
_kredensial = None
_kunci = threading.Lock()


def aktif():
    return bool(getattr(settings, "FCM_KREDENSIAL", ""))


def _ambil_kredensial():
    """Buat (sekali) objek kredensial Google dari JSON service account."""
    global _kredensial
    with _kunci:
        if _kredensial is None:
            from google.oauth2 import service_account

            info = json.loads(settings.FCM_KREDENSIAL)
            _kredensial = service_account.Credentials.from_service_account_info(info, scopes=SCOPE)
        if not _kredensial.valid:
            import google.auth.transport.requests

            _kredensial.refresh(google.auth.transport.requests.Request())   # token OAuth berlaku 1 jam
        return _kredensial


def kirim_ke_token(token, judul, isi, tautan=""):
    """Kirim satu push. Mengembalikan False kalau token sudah tidak berlaku."""
    import requests

    kred = _ambil_kredensial()
    pesan = {"message": {
        "token": token,
        "notification": {"title": judul, "body": isi},
        "data": {"tautan": tautan or ""},
        "android": {"priority": "high", "notification": {"channel_id": "jadwalin", "sound": "default"}},
    }}
    r = requests.post(URL.format(proyek=kred.project_id), json=pesan, timeout=10,
                      headers={"Authorization": f"Bearer {kred.token}"})
    if r.status_code in (400, 404) and ("UNREGISTERED" in r.text or "INVALID_ARGUMENT" in r.text):
        return False
    if r.status_code >= 300:
        log.warning("FCM gagal %s: %s", r.status_code, r.text[:200])
    return True


def kirim(user_ids, judul, isi="", tautan=""):
    from .models import Perangkat

    if not aktif():
        return 0
    terkirim = 0
    for p in Perangkat.objects.filter(user_id__in=user_ids):
        try:
            if kirim_ke_token(p.token, judul, isi, tautan):
                terkirim += 1
            else:
                p.delete()
        except Exception:  # noqa: BLE001 - push gagal tidak boleh menggagalkan proses utama
            log.exception("Push notification gagal")
    return terkirim


def kirim_latar(user_ids, judul, isi="", tautan=""):
    if not aktif() or not user_ids:
        return

    def kerja():
        close_old_connections()
        try:
            kirim(list(user_ids), judul, isi, tautan)
        finally:
            connection.close()

    # on_commit: push baru dikirim setelah transaksi database benar-benar tersimpan.
    # Penting untuk uji coba rencana AI (transaksi di-rollback), supaya tidak ada push palsu.
    transaction.on_commit(lambda: threading.Thread(target=kerja, daemon=True).start())
