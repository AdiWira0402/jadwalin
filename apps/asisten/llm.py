"""
Penghubung ke penyedia AI.

- KlienGemini : jalur resmi Gemini (generateContent). Dipakai kalau AI_PENYEDIA=gemini (bawaan).
                Mendukung API key baru Google yang berawalan "AQ.".
- KlienOpenAI : format "OpenAI Chat Completions", dipakai DeepSeek, Qwen, OpenAI, dll.
                Dipakai kalau AI_PENYEDIA=openai.
- KlienPalsu  : untuk tes otomatis, tanpa internet.

Di dalam aplikasi, percakapan selalu disimpan dalam format OpenAI (role, content, tool_calls).
KlienGemini menerjemahkan format itu ke format Gemini dan sebaliknya.

Konsep OOP: KlienAI adalah abstract class; ketiga klien di atas adalah turunannya
(polymorphism: AsistenService cukup memanggil klien.ngobrol(...)).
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


def _kirim_json(url, badan, header, timeout):
    """POST JSON lalu kembalikan JSON balasan. Error diterjemahkan menjadi pesan yang mudah dipahami."""
    req = urllib.request.Request(url, data=json.dumps(badan).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **header})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001 - isi error tidak selalu JSON
            detail = ""
        if e.code == 429:
            raise AIError("Kuota AI dari penyedia sedang habis. Coba lagi beberapa saat lagi.") from e
        if e.code in (401, 403):
            raise AIError("API key AI ditolak. Cek AI_API_KEY di file .env. " + detail[:200]) from e
        if e.code == 404:
            raise AIError("Model AI tidak ditemukan. Cek AI_MODEL di file .env. " + detail[:200]) from e
        raise AIError(f"Penyedia AI membalas error {e.code}. {detail[:300]}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise AIError("Tidak bisa menghubungi penyedia AI. Cek koneksi internet laptop/server.") from e


class KlienGemini(KlienAI):
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key, model, timeout=60):
        self.url = self.URL.format(model=model)
        self.api_key = api_key
        self.timeout = timeout

    @staticmethod
    def _alat(alat):
        deklarasi = []
        for a in alat:
            f = dict(a["function"])
            if not f.get("parameters", {}).get("properties"):
                f.pop("parameters", None)   # Gemini menolak objek parameter yang kosong
            deklarasi.append(f)
        return [{"functionDeclarations": deklarasi}] if deklarasi else []

    @staticmethod
    def ke_gemini(pesan):
        """Ubah percakapan format OpenAI menjadi (systemInstruction, contents) format Gemini."""
        sistem, isi, nama_alat = "", [], {}

        def tambah(role, parts):
            if isi and isi[-1]["role"] == role:
                isi[-1]["parts"].extend(parts)      # gabungkan pesan berurutan dengan role sama
            else:
                isi.append({"role": role, "parts": list(parts)})

        for p in pesan:
            if p["role"] == "system":
                sistem += p["content"]
            elif p["role"] == "user":
                tambah("user", [{"text": p["content"]}])
            elif p["role"] == "assistant":
                for tc in p.get("tool_calls") or []:
                    nama_alat[tc.get("id", "")] = tc["function"]["name"]
                if p.get("_mentah"):
                    tambah("model", p["_mentah"])   # kirim balik apa adanya (termasuk thoughtSignature)
                elif p.get("content"):
                    tambah("model", [{"text": p["content"]}])
            elif p["role"] == "tool":
                try:
                    hasil = json.loads(p["content"])
                except ValueError:
                    hasil = p["content"]
                tambah("user", [{"functionResponse": {"name": nama_alat.get(p.get("tool_call_id"), ""),
                                                      "response": {"hasil": hasil}}}])
        while isi and isi[0]["role"] != "user":   # Gemini: percakapan harus diawali user
            isi.pop(0)
        return sistem, isi

    @staticmethod
    def dari_gemini(data):
        """Ubah balasan Gemini menjadi format OpenAI {content, tool_calls, _mentah}."""
        try:
            parts = data["candidates"][0]["content"].get("parts", [])
        except (KeyError, IndexError) as e:
            alasan = (data.get("promptFeedback") or {}).get("blockReason", "")
            raise AIError("AI tidak memberi jawaban." + (f" Alasan: {alasan}" if alasan else "")) from e
        teks = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        panggilan = [{"id": f.get("id") or f"g{i}", "type": "function",
                      "function": {"name": f["name"], "arguments": json.dumps(f.get("args") or {})}}
                     for i, f in enumerate(p["functionCall"] for p in parts if "functionCall" in p)]
        return {"content": teks or None, "tool_calls": panggilan, "_mentah": parts}

    def ngobrol(self, pesan, alat):
        sistem, isi = self.ke_gemini(pesan)
        badan = {"contents": isi, "generationConfig": {"temperature": 0.2}}
        if sistem:
            badan["systemInstruction"] = {"parts": [{"text": sistem}]}
        if alat:
            badan["tools"] = self._alat(alat)
        data = _kirim_json(self.url, badan, {"x-goog-api-key": self.api_key}, self.timeout)
        return self.dari_gemini(data)


class KlienOpenAI(KlienAI):
    def __init__(self, base_url, api_key, model, timeout=60):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def ngobrol(self, pesan, alat):
        bersih = [{k: v for k, v in p.items() if not k.startswith("_")} for p in pesan]
        badan = {"model": self.model, "messages": bersih, "temperature": 0.2}
        if alat:
            badan["tools"] = alat
        data = _kirim_json(self.url, badan, {"Authorization": f"Bearer {self.api_key}"}, self.timeout)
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
    if settings.AI_PENYEDIA == "gemini":
        return KlienGemini(settings.AI_API_KEY, settings.AI_MODEL)
    return KlienOpenAI(settings.AI_BASE_URL, settings.AI_API_KEY, settings.AI_MODEL)
