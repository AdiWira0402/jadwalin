# Jadwalin

Aplikasi web + PWA untuk melihat jadwal ruangan, mencari ruang kosong, booking ruangan, dan konsultasi dosen
di tingkat fakultas. Dibangun dengan Python (Django), bisa dibuka di HP, tablet, dan laptop.

Mulai cepat (Windows + Laragon, database `jadwalin` sudah dibuat di HeidiSQL):

```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py siapkan_data --demo
python manage.py runserver
```

Buka http://127.0.0.1:8000, login `admin` / `admin12345`.

Panduan lengkap (instalasi, fitur, aturan, CSV, konsep OOP, keamanan, API, deploy): **PANDUAN.md**.
Diagram class: `docs/class-diagram.png`. Contoh tampilan: `docs/screenshots/`.
