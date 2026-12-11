#!/usr/bin/env sh
# Perintah start Railway (lihat railway.json). Migrate + data awal dijalankan oleh gunicorn.conf.py.
exec gunicorn config.wsgi
