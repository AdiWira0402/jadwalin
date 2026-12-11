from django.conf import settings
from django.db import models


class RiwayatImpor(models.Model):
    """Catatan satu kali impor, supaya bisa dibatalkan.

    perubahan = daftar {"m": "app.Model", "pk": .., "a": "tambah"|"ubah"|"hapus", "sebelum": {...}}
    """
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    dibuat_pada = models.DateTimeField(auto_now_add=True)
    ringkasan = models.CharField(max_length=300)
    perubahan = models.JSONField(default=list)
    dibatalkan_pada = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-dibuat_pada"]
        verbose_name_plural = "riwayat impor"

    def __str__(self):
        return f"{self.dibuat_pada:%d-%m-%Y %H:%M} {self.ringkasan}"

    @property
    def bisa_dibatalkan(self):
        return self.dibatalkan_pada is None and any(p["a"] in ("tambah", "ubah") for p in self.perubahan)
