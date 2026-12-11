#!/usr/bin/env sh
# Dijalankan Railway setiap kali server menyala (lihat railway.json).
set -e
echo "== migrate database =="
python manage.py migrate --noinput
# Isi data awal di latar belakang (hanya kalau database masih kosong), supaya server langsung bisa
# menjawab pemeriksaan kesehatan. siapkan_data memakai satu transaksi: kalau gagal di tengah,
# tidak ada data setengah jadi dan akan dicoba lagi saat server menyala berikutnya.
( python manage.py siapkan_data --jika-kosong --demo && echo "== data awal siap ==" ) &
echo "== menyalakan gunicorn =="
exec gunicorn config.wsgi --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 4 --timeout 120
