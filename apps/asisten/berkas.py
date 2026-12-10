"""Ubah file unggahan (Excel, CSV, PDF, Word, teks) menjadi teks biasa sebelum dikirim ke AI.
Cara ini murah (tidak perlu model AI yang bisa membaca gambar) dan bekerja dengan penyedia mana pun."""
import csv
import io

from apps.master.importer import baca_teks

BATAS_UKURAN = 5 * 1024 * 1024
BATAS_KARAKTER = 40_000
EKSTENSI = (".txt", ".csv", ".xlsx", ".pdf", ".docx")


def ekstrak(berkas):
    nama = (berkas.name or "").lower()
    if berkas.size > BATAS_UKURAN:
        raise ValueError("File maksimal 5 MB.")
    if not nama.endswith(EKSTENSI):
        raise ValueError("Jenis file yang didukung: " + ", ".join(EKSTENSI))
    data = berkas.read()
    if nama.endswith((".txt", ".csv")):
        teks = baca_teks(data)
    elif nama.endswith(".xlsx"):
        teks = _excel(data)
    elif nama.endswith(".pdf"):
        teks = _pdf(data)
    else:
        teks = _word(data)
    teks = teks.strip()
    if not teks:
        raise ValueError("File kosong atau tidak bisa dibaca (PDF hasil scan belum didukung).")
    if len(teks) > BATAS_KARAKTER:
        teks = teks[:BATAS_KARAKTER] + "\n...(dipotong, file terlalu panjang)"
    return teks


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
