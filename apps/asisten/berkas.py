"""Ubah file unggahan menjadi teks biasa sebelum dikirim ke AI.

- Excel, CSV, PDF, Word, teks: dibaca langsung di server (murah, tanpa AI).
- Foto/screenshot (.jpg/.png/.webp) dan PDF hasil scan: disalin jadi teks oleh Gemini (satu panggilan
  tambahan), karena server tidak bisa membaca tulisan di gambar.
Boleh beberapa file sekaligus (ekstrak_banyak)."""
import csv
import io

from apps.master.importer import baca_teks

BATAS_UKURAN = 5 * 1024 * 1024
BATAS_KARAKTER = 40_000
BATAS_FILE = 5
GAMBAR = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
EKSTENSI = (".txt", ".csv", ".xlsx", ".pdf", ".docx", ".zip") + tuple(GAMBAR)


def ekstrak(berkas, boleh_ai=True):
    nama = (berkas.name or "").lower()
    if berkas.size > BATAS_UKURAN:
        raise ValueError(f"{berkas.name}: file maksimal 5 MB.")
    if not nama.endswith(EKSTENSI):
        raise ValueError(f"{berkas.name}: jenis file yang didukung: " + ", ".join(EKSTENSI))
    data = berkas.read()
    ekst = "." + nama.rsplit(".", 1)[-1]
    if ekst in GAMBAR:
        if not boleh_ai:
            raise ValueError(f"{berkas.name}: membaca foto/screenshot hanya tersedia untuk admin.")
        teks = _lewat_ai(data, GAMBAR[ekst])
    elif nama.endswith((".txt", ".csv")):
        teks = baca_teks(data)
    elif nama.endswith(".zip"):
        teks = _zip(data)
    elif nama.endswith(".xlsx"):
        teks = _excel(data)
    elif nama.endswith(".pdf"):
        teks = _pdf(data)
        if len(teks.strip()) < 20 and boleh_ai:          # PDF hasil scan: tidak ada teksnya, baca lewat AI
            teks = _lewat_ai(data, "application/pdf")
    else:
        teks = _word(data)
    teks = teks.strip()
    if not teks:
        raise ValueError(f"{berkas.name}: file kosong atau tidak bisa dibaca.")
    if len(teks) > BATAS_KARAKTER:
        teks = teks[:BATAS_KARAKTER] + "\n...(dipotong, file terlalu panjang)"
    return teks


def ekstrak_banyak(daftar_berkas, boleh_ai=True):
    """Beberapa file -> (teks gabungan, nama-nama file). Setiap file diberi judul [File: nama]."""
    daftar_berkas = [f for f in daftar_berkas if f]
    if not daftar_berkas:
        return "", ""
    if len(daftar_berkas) > BATAS_FILE:
        raise ValueError(f"Maksimal {BATAS_FILE} file sekali kirim.")
    bagian, nama = [], []
    sisa = BATAS_KARAKTER
    for f in daftar_berkas:
        teks = ekstrak(f, boleh_ai)
        if len(teks) > sisa:
            teks = teks[:max(sisa, 0)] + "\n...(dipotong, total file terlalu panjang)"
        sisa -= len(teks)
        bagian.append(f"[File: {f.name}]\n{teks}")
        nama.append(f.name)
    return "\n\n".join(bagian), ", ".join(nama)


def _lewat_ai(data, mime):
    from . import llm

    try:
        return llm.transkripsi_file(data, mime)
    except llm.AIError as e:
        raise ValueError(f"Gagal membaca foto/scan: {e}") from e


def _zip(data):
    """Isi .zip: setiap CSV/TXT di dalamnya diberi judul [File: nama] supaya AI tahu jenis datanya."""
    from apps.master.importer import file_dari_zip

    try:
        isi = file_dari_zip(data)
    except Exception as e:  # noqa: BLE001 - zip rusak
        raise ValueError("File .zip tidak bisa dibuka.") from e
    if not isi:
        raise ValueError("Di dalam .zip tidak ada file CSV.")
    return "\n\n".join(f"[File: {n}]\n{t}" for n, t in isi.items())


def _excel(data):
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    buf = io.StringIO()
    w = csv.writer(buf)
    for ws in wb.worksheets:
        buf.write(f"# Sheet: {ws.title}\n")
        for row in ws.iter_rows(values_only=True):
            if any(v not in (None, "") for v in row):
                w.writerow(["" if v is None else v for v in row])
    return buf.getvalue()


def _pdf(data):
    from pypdf import PdfReader

    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)


def _word(data):
    from docx import Document

    doc = Document(io.BytesIO(data))
    bagian = [p.text for p in doc.paragraphs if p.text.strip()]
    for tabel in doc.tables:
        for baris in tabel.rows:
            bagian.append(",".join(c.text.strip() for c in baris.cells))
    return "\n".join(bagian)
