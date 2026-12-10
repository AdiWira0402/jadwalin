"""
Penghubung ke penyedia AI (Gemini, DeepSeek, Qwen, OpenAI, ...).

Semua penyedia di atas menerima format "OpenAI Chat Completions", jadi cukup SATU
class. Ganti penyedia = ganti AI_BASE_URL, AI_MODEL, dan AI_API_KEY di file .env.

Konsep OOP: KlienAI adalah abstract class. KlienOpenAI adalah implementasi nyata
(lewat internet), KlienPalsu dipakai di tes otomatis supaya tes tidak butuh internet.
"""
import json
import urllib.error
import urllib.request
from abc import ABC, abstractmethod

from django.conf import settings


class AIError(Exception):
    pass


class KlienAI(ABC):
    @abstractmethod
    def ngobrol(self, pesan, alat):
        """pesan = list {"role","content",...}; alat = list skema fungsi.
        Kembalikan dict pesan balasan: {"content": str|None, "tool_calls": [...]}."""


class KlienOpenAI(KlienAI):
    def __init__(self, base_url, api_key, model, timeout=60):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def ngobrol(self, pesan, alat):
        badan = {"model": self.model, "messages": pesan, "temperature": 0.2}
        if alat:
            badan["tools"] = alat
        req = urllib.request.Request(
            self.url, data=json.dumps(badan).encode(), method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise AIError("Kuota AI dari penyedia sedang habis. Coba lagi beberapa saat lagi.") from e
            if e.code in (401, 403):
                raise AIError("API key AI ditolak. Minta admin mengecek AI_API_KEY di file .env.") from e
            raise AIError(f"Penyedia AI membalas error {e.code}.") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise AIError("Tidak bisa menghubungi penyedia AI. Cek koneksi internet server.") from e
        try:
            return data["choices"][0]["message"]
        except (KeyError, IndexError) as e:
            raise AIError("Balasan AI tidak dikenali.") from e


class KlienPalsu(KlienAI):
    """Untuk tes: mengembalikan balasan yang sudah disiapkan secara berurutan."""

    def __init__(self, balasan):
        self.balasan = list(balasan)
        self.terkirim = []

    def ngobrol(self, pesan, alat):
        self.terkirim.append(list(pesan))  # salinan, karena list pesan terus bertambah
        return self.balasan.pop(0)


def ai_aktif():
    return bool(settings.AI_API_KEY)


def klien_default():
    if not ai_aktif():
        raise AIError("Asisten AI belum diaktifkan. Admin perlu mengisi AI_API_KEY di file .env.")
    return KlienOpenAI(settings.AI_BASE_URL, settings.AI_API_KEY, settings.AI_MODEL)
