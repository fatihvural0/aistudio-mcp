"""AI Studio MCP sunucusu (stdio). API anahtarı yok, AI Studio sitesi abonelikle kullanılır.

Kayıt: KURULUM.md
Aynı anda tek iş: Chrome tek sekmeyle çalışır; işler sıraya girer (süreç içi kilit + dosya kilidi).
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

KOK = Path(__file__).parent
sys.path.insert(0, str(KOK))
os.chdir(KOK)

from mcp.server.fastmcp import FastMCP  # noqa: E402

import aistudio  # noqa: E402
import tarayici  # noqa: E402

mcp = FastMCP("aistudio", instructions=(
    "Google AI Studio'yu API anahtarı olmadan, kullanıcının kendi Google hesabıyla sitenin kendisi üzerinden kullanır. "
    "Ücret yok, kota AI Studio'nun ücretsiz kotası. "
    "Dosya isteyen işler (transkript, referanslı görsel, dosyalı sohbet) dosyayı Drive'daki AI Studio klasörüne yükler; iş bitince o kopya Drive'da çöpe taşınır (30 gün geri alınabilir). "
    "Çıktılar varsayılan olarak Masaüstü\\AI Studio klasörüne iner; klasor ile proje klasörü verilebilir. "
    "İşler sırayla çalışır; video ve müzik birkaç dakika sürer."))

_kilit = asyncio.Lock()
_KILIT_DOSYA = KOK / ".calisiyor"


async def _sirayla(coro):
    async with _kilit:
        # başka süreç (ör. komut satırından deneme) çalışıyorsa bekle
        for _ in range(1800):
            try:
                fd = os.open(_KILIT_DOSYA, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                break
            except FileExistsError:
                if time.time() - _KILIT_DOSYA.stat().st_mtime > 3600:
                    _KILIT_DOSYA.unlink(missing_ok=True)
                await asyncio.sleep(1)
        try:
            return await coro
        finally:
            _KILIT_DOSYA.unlink(missing_ok=True)


def _k(klasor: str | None) -> Path | None:
    return Path(klasor) if klasor else None


@mcp.tool()
async def aistudio_seslendir(metin: str, ses: str = "Enzo", model: str = "gemini-3.8-flash-tts",
                             stil: str | None = None, hedef_dosya: str | None = None) -> dict:
    """Metni seslendirir (WAV, 24 kHz). ses: AI Studio ses adı (Enzo, Ludo, Daro, Fola, Arlo...).
    model: gemini-3.8-flash-tts (varsayılan), gemini-3.8-flash-lite-tts, gemini-2.5-pro-preview-tts...
    stil: doğal dille okuma yönergesi (ör. 'sakin, belgesel anlatıcısı'), metnin başına eklenir.
    Uzun metni parça parça ver; her parça ayrı dosya olur."""
    return await _sirayla(aistudio.seslendir(metin, ses, model, stil, hedef=_k(hedef_dosya)))


@mcp.tool()
async def aistudio_sohbet(istem: str, model: str = "gemini-4-neon", dosyalar: list[str] | None = None,
                          sistem: str | None = None, klasor: str | None = None) -> dict:
    """Herhangi bir AI Studio metin modeliyle tek turluk istem (gemini-4-neon, gemini-4-hydrogen, gemini-4-carbon,
    gemini-4-argon, gemini-3.8-flash, gemma-4-31b-it...). Geçici sohbet kipinde çalışır, geçmişe kaydedilmez.
    dosyalar: eklenecek dosyaların tam yolları (Drive'a yüklenir, iş bitince çöpe taşınır)."""
    return await _sirayla(aistudio.sohbet(istem, model, dosyalar, sistem, _k(klasor)))


@mcp.tool()
async def aistudio_transkript(dosya: str, model: str = "gemini-transcribe-1", dil: str | None = None,
                              konusmaci: bool = False, akilli: bool = False, sozluk: str | None = None,
                              klasor: str | None = None) -> dict:
    """Ses dosyasını yazıya döker (Gemini Transcribe 1; 8 saate kadar). Kelime zaman damgalı .json, .txt ve .srt yazar.
    dil: menüdeki dil adı (ör. 'Turkish'); boşsa otomatik. konusmaci: konuşmacı ayırma. akilli: Smart transcription.
    sozluk: özel sözlük (özel adlar). Kişisel/hukuk kayıtlarını gönderme (dış servis)."""
    return await _sirayla(aistudio.transkript(dosya, model, dil, konusmaci, akilli, sozluk, _k(klasor)))


@mcp.tool()
async def aistudio_gorsel(istem: str, model: str = "gemini-nano-banana-3", referanslar: list[str] | None = None,
                          klasor: str | None = None) -> dict:
    """Görsel üretir. Modeller: gemini-nano-banana-3, gemini-nano-banana-2.1,
    gemini-3.1-flash-image, gemini-3-pro-image... Varsayılan 2K. referanslar: görsel dosya yolları."""
    return await _sirayla(aistudio.gorsel(istem, model, referanslar, _k(klasor)))


@mcp.tool()
async def aistudio_muzik(istem: str, model: str = "lyria-3.5", klasor: str | None = None) -> dict:
    """Müzik üretir (MP3). Modeller: lyria-3.5, lyria-3-pro-preview, lyria-3-clip-preview (30 sn).
    İstemde '[00:00-00:20] Intro' gibi bölümler, BPM ve ton verilebilir. Birkaç dakika sürer."""
    return await _sirayla(aistudio.muzik(istem, model, _k(klasor)))


@mcp.tool()
async def aistudio_video(istem: str, model: str = "gemini-omni-1.2-flash", referanslar: list[str] | None = None,
                         klasor: str | None = None) -> dict:
    """Video üretir (Omni 1.2 Flash, sesli, varsayılan 10 sn 360p). Bu model geçici sohbeti desteklemiyor:
    istem AI Studio geçmişine kaydedilir. Birkaç dakika sürer."""
    return await _sirayla(aistudio.video(istem, model, referanslar, _k(klasor)))


@mcp.tool()
async def aistudio_modeller() -> list[dict]:
    """AI Studio'daki güncel model listesi (ad, görünen ad, açıklama)."""
    return await _sirayla(aistudio.modeller())


@mcp.tool()
async def aistudio_kapat() -> str:
    """AI Studio için açılan Chrome'u düzgün kapatır (iş bitince çağrılabilir)."""
    tarayici.kapat()
    return "kapandı"


if __name__ == "__main__":
    mcp.run()
