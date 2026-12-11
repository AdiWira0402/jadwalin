#!/usr/bin/env bash
# Dijalankan Render setiap kali deploy (lihat render.yaml).
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
# Isi data awal hanya saat database masih kosong (deploy pertama).
python manage.py siapkan_data --jika-kosong --demo
