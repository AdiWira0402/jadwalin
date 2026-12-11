"""
Data asisten AI: riwayat chat dan rencana aksi yang menunggu persetujuan user.

Alur: user menulis pesan -> AI memanggil "alat" (lihat alat.py) -> alat yang
MENGUBAH data tidak langsung jalan, tapi membuat RencanaAI. User menekan
Setujui (mode "Tanya dulu"), atau rencana langsung dijalankan (mode "Langsung").
"""
import uuid

from django.conf import settings
from django.db import models


class PesanAI(models.Model):
    class Peran(models.TextChoices):
        USER = "user", "User"
        AI = "assistant", "Asisten"

    class Status(models.TextChoices):
        PROSES = "PROSES", "Sedang diproses"
        SELESAI = "SELESAI", "Selesai"
        GAGAL = "GAGAL", "Gagal"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pesan_ai")
    peran = models.CharField(max_length=10, choices=Peran.choices)
    isi = models.TextField(help_text="Teks yang tampil di layar")
    isi_untuk_ai = models.TextField(blank=True, help_text="Teks lengkap yang dikirim ke AI (termasuk isi file)")
    lampiran = models.CharField(max_length=150, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.SELESAI, db_index=True,
                              help_text="Untuk pesan user: PROSES = AI sedang mengerjakan di latar")
    galat = models.CharField(max_length=300, blank=True)
    token = models.PositiveIntegerField(default=0, help_text="Untuk pesan AI: total token yang dipakai menjawab")
    dibuat_pada = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["dibuat_pada", "id"]
        verbose_name = "pesan AI"
        verbose_name_plural = "pesan AI"

    def __str__(self):
        return f"{self.user} {self.peran}: {self.isi[:40]}"


class RencanaAI(models.Model):
    class Status(models.TextChoices):
        MENUNGGU = "MENUNGGU", "Menunggu persetujuan"
        DIJALANKAN = "DIJALANKAN", "Sudah dijalankan"
        DIBATALKAN = "DIBATALKAN", "Dibatalkan"
        GAGAL = "GAGAL", "Gagal"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rencana_ai")
    pesan = models.ForeignKey(PesanAI, on_delete=models.SET_NULL, null=True, blank=True, related_name="rencana")
    alat = models.CharField(max_length=50, help_text="Nama alat yang akan menjalankan rencana ini")
    judul = models.CharField(max_length=150)
    rincian = models.TextField(help_text="Penjelasan untuk user, satu poin per baris")
    data = models.JSONField(default=dict)
    peringatan = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.MENUNGGU, db_index=True)
    hasil = models.CharField(max_length=300, blank=True)
    dibuat_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-dibuat_pada"]
        verbose_name = "rencana AI"
        verbose_name_plural = "rencana AI"

    def __str__(self):
        return f"{self.judul} ({self.get_status_display()})"

    @property
    def baris_rincian(self):
        return [b for b in self.rincian.splitlines() if b.strip()]
