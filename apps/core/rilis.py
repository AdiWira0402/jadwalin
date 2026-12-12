"""
Info APK terbaru dari GitHub Releases, supaya halaman /unduh/ dan cek update di aplikasi
otomatis mengikuti rilis baru tanpa mengubah pengaturan server.

APK_REPO=pemilik/nama-repo  -> baca https://api.github.com/repos/<repo>/releases/latest (disimpan 30 menit)
Kalau APK_REPO kosong atau GitHub tidak bisa dihubungi, pakai APK_URL dan APK_VERSI dari .env.
"""
import json
import urllib.request

from django.conf import settings
from django.core.cache import cache


def versi_dari_tag(tag):
    """'v1.2.2', 'v.1.2.2', 'V 1.2.2' -> '1.2.2' (tag dibuat manual di GitHub, jadi formatnya bisa beda-beda)."""
    return str(tag).strip().lstrip("vV. ").strip()


def info_apk():
    hasil = {"versi": settings.APK_VERSI, "url": settings.APK_URL}
    repo = getattr(settings, "APK_REPO", "")
    if not repo:
        return hasil
    simpan = cache.get("info_apk")
    if simpan:
        return simpan
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers={"Accept": "application/vnd.github+json", "User-Agent": "jadwalin-server"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.load(r)
        if not any(a.get("name") == "jadwalin.apk" for a in data.get("assets") or []):
            # Rilis baru dibuat tapi APK-nya masih di-build GitHub Actions (sekitar 10 menit):
            # jangan tawarkan update dulu, supaya tombol Unduh tidak membuka halaman 404.
            cache.set("info_apk", hasil, 2 * 60)
            return hasil
        hasil = {"versi": versi_dari_tag(data["tag_name"]),
                 "url": f"https://github.com/{repo}/releases/download/{data['tag_name']}/jadwalin.apk"}
        cache.set("info_apk", hasil, 30 * 60)
    except Exception:  # noqa: BLE001 - GitHub tidak bisa dihubungi: pakai nilai dari .env
        cache.set("info_apk", hasil, 5 * 60)
    return hasil
