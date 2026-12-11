"""Pengaturan gunicorn. File ini dibaca otomatis setiap kali `gunicorn` dijalankan dari folder proyek,
apa pun perintah start yang diisi di hosting (Railway / Render).

Sebelum server menerima pengunjung:
  1. migrate      membuat/memperbarui tabel database (cepat kalau sudah terbaru)
  2. siapkan_data mengisi data awal di latar belakang, hanya kalau database masih kosong
"""
import os
import subprocess
import sys

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
workers = 1
threads = 4
timeout = 120


def on_starting(server):
    if os.getenv("LEWATI_MIGRASI"):
        return
    print("== migrate database ==", flush=True)
    subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], check=True)
    print("== mengisi data awal (latar belakang, hanya kalau kosong) ==", flush=True)
    subprocess.Popen([sys.executable, "manage.py", "siapkan_data", "--jika-kosong", "--demo"])
