"""AI Studio'yu API anahtarı olmadan, sitenin kendisi üzerinden kullanır.

Yöntem: profilli gerçek Chrome (ekran dışında, otomasyon işaretsiz, CDP 9333) -> sayfada yaz/tıkla ->
sitenin GenerateContent yanıtını ağdan temiz veri olarak al. İstek yolda değiştirilemez: Google her isteği
içeriğe bağlı bir güvenlik damgasıyla imzalıyor (14 Ara 2026 ölçümü, değiştirilen istek 403).
Headless'ta da 403 (gerçek pencere şart).
"""
from __future__ import annotations

import asyncio
import base64
import json
import re
import time
import wave
from pathlib import Path

from oturum import oturum

SITE = "https://aistudio.google.com"
CIKTI = Path(__import__("os").environ.get("AISTUDIO_CIKTI") or (Path.home() / "Desktop" / "AI Studio"))


# ---------- yanıt çözme ----------
def _ara(o, kosul):
    if kosul(o):
        yield o
    if isinstance(o, list):
        for i in o:
            yield from _ara(i, kosul)


MIME = ("audio/", "image/", "video/")


def _medya(x):
    """Bir listede medya parçası varsa (mime, base64) döndürür. İki biçim görüldü:
    GenerateContent: [mime, base64] · Interactions: [tür, base64, None, None, mime]."""
    if not (isinstance(x, list) and len(x) >= 2):
        return None
    if isinstance(x[0], str) and x[0].startswith(MIME) and isinstance(x[1], str) and len(x[1]) > 100:
        return x[0], x[1]
    if isinstance(x[-1], str) and x[-1].startswith(MIME):
        uzun = [e for e in x[:-1] if isinstance(e, str) and len(e) > 100]
        if uzun:
            return x[-1], uzun[0]
    return None


IMZA = [(b"ftyp", 4, "video/mp4"), (b"\x89PNG", 0, "image/png"), (b"\xff\xd8\xff", 0, "image/jpeg"),
        (b"ID3", 0, "audio/mpeg"), (b"RIFF", 0, "audio/wav"), (b"OggS", 0, "audio/ogg"), (b"RIFF", 0, "image/webp")]


def _imzadan(b64: str):
    try:
        bas = base64.b64decode(b64[:64] + "=" * (-len(b64[:64]) % 4))
    except Exception:
        return None
    for imza, yer, mime in IMZA:
        if bas[yer:yer + len(imza)] == imza:
            return mime
    return None


def ses_parcalari(resp: str) -> list[tuple[str, bytes]]:
    """Yanıttaki tüm medya parçaları (ses, görsel, video): [(mime, bayt)].
    Etiketli parçalar yoksa (Omni videosu etiketsiz geliyor) uzun base64 dizgileri dosya imzasından tanınır."""
    d = json.loads(resp)
    out = [(m, base64.b64decode(b)) for m, b in (_medya(x) for x in _ara(d, lambda o: _medya(o) is not None))]
    if not out:
        for s in _ara(d, lambda o: isinstance(o, str) and len(o) > 20000):
            mime = _imzadan(s)
            if mime:
                out.append((mime, base64.b64decode(s)))
    return out


def metin_parcalari(resp: str) -> str:
    """Model yanıtındaki metin parçaları (düşünce parçaları hariç)."""
    d = json.loads(resp)
    out = []
    for aday in _ara(d, lambda x: isinstance(x, list) and len(x) == 2 and x[1] == "model" and isinstance(x[0], list)):
        for parca in aday[0]:
            if isinstance(parca, list) and len(parca) > 1 and isinstance(parca[1], str) and parca[1]:
                # 13. alan 1 ise düşünce parçasıdır
                if len(parca) > 12 and parca[12] == 1:
                    continue
                out.append(parca[1])
    return "".join(out)


def hata(resp: str) -> str | None:
    try:
        d = json.loads(resp)
    except Exception:
        return None
    if isinstance(d, list) and len(d) == 2 and d[0] is None and isinstance(d[1], list):
        return str(d[1])
    return None


def pcm_wav(pcm: bytes, yol: Path, hz: int = 24000) -> Path:
    with wave.open(str(yol), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes(pcm)
    return yol


def _ad(on: str, uzanti: str, hedef: Path | None) -> Path:
    if hedef:
        hedef = Path(hedef)
        hedef.parent.mkdir(parents=True, exist_ok=True)
        return hedef
    CIKTI.mkdir(parents=True, exist_ok=True)
    return CIKTI / f"{on}-{time.strftime('%Y%m%d-%H%M%S')}.{uzanti}"


async def _uretimi_bekle(page, sure: int = 300, yontem: str = "GenerateContent"):
    son = time.time() + sure
    while time.time() < son:
        await page.wait_for_timeout(1000)
        g = [k for k in page.kayit if any(y in k["m"] for y in (yontem, "CreateInteraction")) and not k["m"].startswith("Count")]
        if g:
            return g[-1]
    raise TimeoutError(f"{sure} sn içinde {yontem} yanıtı gelmedi")


# ---------- Drive temizliği ----------
# AI Studio dosya eklenince dosyayı Drive'daki "Google AI Studio" klasörüne yükler (istek ayrıca dosyayı
# satır içinde de gönderir). İş bitince bu kopya çöpe taşınır (30 gün geri alınabilir).
# Drive API'ye oturum anahtarıyla doğrudan istek izin denetimine takılıyor; bu yüzden Drive'ın kendi sayfası kullanılır.
# Klasör adresi ilk kullanımda Drive'ım'da adından bulunur ve drive_klasor.txt'ye yazılır;
# istenirse AISTUDIO_DRIVE_KLASOR ile elle verilebilir.
DRIVE_KLASOR_ADI = "Google AI Studio"
_KLASOR_DOSYA = Path(__file__).parent / "drive_klasor.txt"


async def _drive_klasoru(page) -> str:
    elle = __import__("os").environ.get("AISTUDIO_DRIVE_KLASOR")
    if elle:
        return elle
    if _KLASOR_DOSYA.exists():
        return _KLASOR_DOSYA.read_text(encoding="utf-8").strip()
    await page.goto("https://drive.google.com/drive/my-drive", wait_until="domcontentloaded")
    for _ in range(20):
        await page.wait_for_timeout(1000)
        fid = await page.evaluate("""ad => { for (const e of document.querySelectorAll('[data-id]')) {
            const t = (e.innerText || '').trim(); if (t === ad || t.startsWith(ad + '\\n') || t.startsWith(ad + ' '))
            return e.getAttribute('data-id'); } return null; }""", DRIVE_KLASOR_ADI)
        if fid:
            url = f"https://drive.google.com/drive/folders/{fid}"
            _KLASOR_DOSYA.write_text(url, encoding="utf-8")
            return url
    raise RuntimeError(f"Drive'ım'da '{DRIVE_KLASOR_ADI}' klasörü bulunamadı")


async def drive_cop(page, kimlikler: list[str]) -> dict:
    """Verilen Drive dosyalarını Drive sayfasında seçip Delete tuşuyla çöp kutusuna taşır."""
    copte, bulunamadi = [], []
    if not kimlikler:
        return {"copte": copte, "bulunamadi": bulunamadi}
    await page.goto(await _drive_klasoru(page), wait_until="domcontentloaded")
    await page.wait_for_timeout(5000)
    for fid in kimlikler:
        satir = page.locator(f'[data-id="{fid}"]').first
        for _ in range(10):
            if await satir.count():
                break
            await page.wait_for_timeout(1000)
        if not await satir.count():
            bulunamadi.append(fid)
            continue
        await satir.click()
        await page.wait_for_timeout(500)
        await page.keyboard.press("Delete")
        await page.wait_for_timeout(2000)
    await page.reload(wait_until="domcontentloaded")
    await page.wait_for_timeout(5000)
    for fid in kimlikler:
        if fid in bulunamadi:
            continue
        (bulunamadi if await page.locator(f'[data-id="{fid}"]').count() else copte).append(fid)
    return {"copte": copte, "bulunamadi": bulunamadi}


async def _drive_temizle(page, s: dict) -> dict:
    if page.yuklenen:
        d = await drive_cop(page, list(page.yuklenen))
        s["drive_copte"] = d["copte"]
        if d["bulunamadi"]:
            s["drive_silinemedi"] = d["bulunamadi"]
    return s


# ---------- seslendirme ----------
async def seslendir(metin: str, ses: str = "Enzo", model: str = "gemini-3.8-flash-tts",
                    stil: str | None = None, sicaklik: float | None = None, hedef: Path | None = None) -> dict:
    """Tek konuşmacılı seslendirme. stil: AI Studio'daki doğal dil yönergesi (Style alanı), metnin başına eklenir."""
    async with oturum() as page:
        await page.goto(f"{SITE}/generate-speech", wait_until="domcontentloaded")
        await page.get_by_text("Create new dialog").click(timeout=30000)
        await page.wait_for_timeout(1500)
        if model != "gemini-3.8-flash-tts":
            await _model_sec(page, model)
        if ses:
            await page.locator("button.voice-chip").first.click()
            ov = page.locator(".cdk-overlay-container")
            await ov.get_by_text(ses, exact=True).first.click(timeout=15000)
            await page.wait_for_timeout(800)
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(500)
            secili = await page.locator("button.voice-chip").first.inner_text()
            if ses.lower() not in secili.lower():
                raise RuntimeError(f"ses seçilemedi: {secili}")
        if sicaklik is not None:
            await _sicaklik(page, sicaklik)
        govde = f"{stil}\n\n{metin}" if stil else metin
        await page.get_by_label("Speech block text").fill(govde)
        page.kayit.clear()
        await page.locator("button.ms-button-primary", has_text="Run").click()
        k = await _uretimi_bekle(page)
        if k["status"] != 200:
            raise RuntimeError(f"AI Studio hata {k['status']}: {k['resp'][:200]}")
        parcalar = ses_parcalari(k["resp"])
        if not parcalar:
            raise RuntimeError(f"yanıtta ses yok: {k['resp'][:200]}")
        mime = parcalar[0][0]
        hz = int(re.search(r"rate=(\d+)", mime).group(1)) if "rate=" in mime else 24000
        pcm = b"".join(p for _, p in parcalar)
        yol = pcm_wav(pcm, _ad(f"ses-{ses}", "wav", hedef), hz)
        return {"dosya": str(yol), "sure_sn": round(len(pcm) / (2 * hz), 2), "ses": ses, "model": model}


# ---------- genel: Playground'da herhangi bir model ----------
async def _gecici_durum(page) -> str:
    """'acik' | 'kapali' | 'desteklenmiyor' (bazı modellerde, ör. Omni video, seçenek soluk)."""
    await page.get_by_label("View more actions", exact=True).first.click(timeout=15000)
    oge = page.locator(".cdk-overlay-container [role=menuitem]", has_text="Temporary chat").first
    await oge.wait_for(timeout=5000)
    if await oge.is_disabled():
        durum = "desteklenmiyor"
    else:
        durum = "acik" if "check" in (await oge.inner_text()) else "kapali"
    await page.keyboard.press("Escape")
    await page.wait_for_timeout(400)
    return durum


async def gecici_sohbet(page) -> bool:
    """Sohbet AI Studio geçmişine (Drive'a) kaydedilmesin. Açıldıysa True; model desteklemiyorsa False."""
    for _ in range(3):
        durum = await _gecici_durum(page)
        if durum == "acik":
            return True
        if durum == "desteklenmiyor":
            return False
        await page.get_by_label("View more actions", exact=True).first.click(timeout=15000)
        await page.locator(".cdk-overlay-container [role=menuitem]", has_text="Temporary chat").first.click()
        await page.wait_for_timeout(1200)
    raise RuntimeError("geçici sohbet açılamadı; kaydedilmesin diye iş durduruldu")


async def _kutu(page):
    for _ in range(40):
        for sec in ("textarea[aria-label*='prompt' i]", "ms-prompt-box textarea", "textarea"):
            k = page.locator(sec)
            if await k.count() and await k.first.is_visible():
                return k.first
        await page.wait_for_timeout(750)
    raise RuntimeError("istem kutusu bulunamadı")


async def calistir(model: str, istem: str = "", dosyalar: list[str] | None = None, sistem: str | None = None,
                   ayarlar=None, sure: int = 600, gecici: bool = True, calistir_dugmesi: str = "Run") -> dict:
    """Playground'da modeli açar, (dosya ekler), istemi yazar, çalıştırır; ham yanıtı döndürür.
    ayarlar: async fn(page) -> sağ paneldeki ayarları yapar."""
    async with oturum() as page:
        await page.goto(f"{SITE}/prompts/new_chat?model={model}", wait_until="domcontentloaded")
        await page.wait_for_timeout(4000)
        if gecici:
            await gecici_sohbet(page)
        if sistem:
            await page.get_by_text("System instructions").first.click()
            await page.wait_for_timeout(800)
            alan = page.locator("textarea[aria-label*='System' i], ms-system-instructions textarea").first
            await alan.fill(sistem)
            await page.keyboard.press("Escape")
        if ayarlar:
            await ayarlar(page)
        if dosyalar:
            await page.locator("input[type=file]").first.set_input_files([str(d) for d in dosyalar])
            await page.wait_for_timeout(4000 + 2000 * len(dosyalar))
        if istem:
            kutu = await _kutu(page)
            await kutu.click()
            await kutu.fill(istem)
            await page.wait_for_timeout(400)
        if gecici:
            await gecici_sohbet(page)
        page.kayit.clear()
        if calistir_dugmesi == "Run":
            dugme = page.get_by_role("button", name=re.compile(r"^\s*Run\b"))
        else:
            dugme = page.get_by_role("button", name=calistir_dugmesi, exact=True)
        await dugme.last.click(timeout=15000)
        k = await _uretimi_bekle(page, sure)
        if k["status"] != 200:
            raise RuntimeError(f"AI Studio hata {k['status']}: {k['resp'][:300]}")
        await page.wait_for_timeout(1500)
        kaydedildi = "/prompts/new_chat" not in page.url and "/prompts/" in page.url
        sonuc = {"ham": k["resp"], "istek": k["req"][:400], "yontem": k["m"], "kaydedildi_mi": kaydedildi}
        return await _drive_temizle(page, sonuc)


def sonucu_yaz(ham: str, on: str, klasor: Path | None = None) -> dict:
    """Ham yanıttan metni ve medya dosyalarını çıkarır, medyayı diske yazar."""
    out = {"metin": metin_parcalari(ham), "dosyalar": []}
    uz = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "video/mp4": "mp4",
          "audio/mpeg": "mp3", "audio/wav": "wav", "audio/mp3": "mp3"}
    for i, (mime, veri) in enumerate(ses_parcalari(ham)):
        kok = mime.split(";")[0]
        hedef = (Path(klasor) if klasor else CIKTI)
        hedef.mkdir(parents=True, exist_ok=True)
        ad = hedef / f"{on}-{time.strftime('%Y%m%d-%H%M%S')}-{i + 1}"
        if kok == "audio/l16":
            hz = int(re.search(r"rate=(\d+)", mime).group(1)) if "rate=" in mime else 24000
            yol = pcm_wav(veri, ad.with_suffix(".wav"), hz)
        else:
            yol = ad.with_suffix("." + uz.get(kok, kok.split("/")[-1]))
            yol.write_bytes(veri)
        out["dosyalar"].append(str(yol))
    return out


async def _model_sec(page, model: str):
    await page.locator("button.model-selector-card").first.click()
    await page.wait_for_timeout(1500)
    await page.locator(".cdk-overlay-container").get_by_text(model, exact=False).first.click(timeout=15000)
    await page.wait_for_timeout(1500)


async def _sicaklik(page, deger: float):
    kutu = page.locator("input.slider-number-input").first
    if not await kutu.is_visible():
        await page.get_by_label("Expand or collapse Model settings").click()
    await kutu.fill(str(deger))
    await kutu.press("Enter")


# ---------- sohbet / görsel / video ----------
async def sohbet(istem: str, model: str = "gemini-4-neon", dosyalar: list[str] | None = None,
                 sistem: str | None = None, klasor: Path | None = None, sure: int = 900) -> dict:
    """Metin (ve varsa medya) yanıtı. Dosya eklenirse AI Studio onu Drive'daki kendi klasörüne yükler."""
    r = await calistir(model, istem, dosyalar=dosyalar, sistem=sistem, sure=sure)
    s = sonucu_yaz(r["ham"], model.split("/")[-1], klasor)
    s.update(model=model, kaydedildi_mi=r["kaydedildi_mi"], **{a: r[a] for a in ("drive_copte", "drive_silinemedi") if a in r})
    return s


async def gorsel(istem: str, model: str = "gemini-nano-banana-3", referanslar: list[str] | None = None,
                 klasor: Path | None = None, sure: int = 600) -> dict:
    """Görsel üretimi. Oran/çözünürlük istem içinde de söylenebilir."""
    r = await calistir(model, istem, dosyalar=referanslar, sure=sure)
    s = sonucu_yaz(r["ham"], "gorsel", klasor)
    if not s["dosyalar"]:
        raise RuntimeError(f"yanıtta görsel yok. Metin: {s['metin'][:300]}")
    s.update(model=model, kaydedildi_mi=r["kaydedildi_mi"], **{a: r[a] for a in ("drive_copte", "drive_silinemedi") if a in r})
    return s


async def video(istem: str, model: str = "gemini-omni-1.2-flash", referanslar: list[str] | None = None,
                klasor: Path | None = None, sure: int = 1500) -> dict:
    r = await calistir(model, istem, dosyalar=referanslar, sure=sure)
    s = sonucu_yaz(r["ham"], "video", klasor)
    if not s["dosyalar"]:
        raise RuntimeError(f"yanıtta video yok. Yanıt başı: {r['ham'][:300]}")
    s.update(model=model, kaydedildi_mi=r["kaydedildi_mi"], **{a: r[a] for a in ("drive_copte", "drive_silinemedi") if a in r})
    return s


# ---------- müzik (Lyria; ayrı sayfa, 'Generate' düğmesi) ----------
async def muzik(istem: str, model: str = "lyria-3.5", klasor: Path | None = None, sure: int = 900) -> dict:
    async with oturum() as page:
        await page.goto(f"{SITE}/new_music?model={model}", wait_until="domcontentloaded")
        await page.get_by_role("button", name="Describe the music you want").click(timeout=30000)
        await page.wait_for_timeout(1500)
        ed = page.locator("textarea").first
        await ed.click()
        await ed.fill(istem)
        page.kayit.clear()
        await page.get_by_role("button", name="Generate", exact=True).click()
        k = await _uretimi_bekle(page, sure)
        if k["status"] != 200:
            raise RuntimeError(f"AI Studio hata {k['status']}: {k['resp'][:300]}")
        s = sonucu_yaz(k["resp"], "muzik", klasor)
        if not s["dosyalar"]:
            raise RuntimeError(f"yanıtta ses yok: {k['resp'][:300]}")
        s["model"] = model
        return s


# ---------- yazıya dökme (Transcribe; ayrı ekran, 'Transcribe' düğmesi) ----------
def _sn(t) -> float:
    if not isinstance(t, list) or not t:
        return 0.0
    s = int(t[0]) if t[0] not in (None, "") else 0
    n = t[1] if len(t) > 1 and t[1] else 0
    return round(s + n / 1e9, 3)


def _srt_zaman(x: float) -> str:
    ms = int(round(x * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def kelimelerden_srt(kelimeler: list[dict], en_cok_kelime: int = 7, en_cok_sn: float = 3.5) -> str:
    satirlar, grup = [], []
    for w in kelimeler:
        grup.append(w)
        son = w["metin"].endswith((".", "?", "!", "…"))
        if len(grup) >= en_cok_kelime or grup[-1]["bitis"] - grup[0]["baslangic"] >= en_cok_sn or son:
            satirlar.append(grup)
            grup = []
    if grup:
        satirlar.append(grup)
    return "\n".join(f"{i}\n{_srt_zaman(g[0]['baslangic'])} --> {_srt_zaman(g[-1]['bitis'])}\n{' '.join(w['metin'] for w in g)}\n"
                     for i, g in enumerate(satirlar, 1))


def transkript_coz(resp: str) -> dict:
    d = json.loads(resp)
    metin, kelimeler = [], []
    for blok in _ara(d, lambda x: isinstance(x, list) and len(x) >= 3 and isinstance(x[0], str)
                     and isinstance(x[2], list) and x[2] and isinstance(x[2][0], list)
                     and len(x[2][0]) >= 3 and isinstance(x[2][0][0], str) and isinstance(x[2][0][1], list)):
        metin.append(blok[0])
        for w in blok[2]:
            e = {"metin": w[0], "baslangic": _sn(w[1]), "bitis": _sn(w[2])}
            if len(w) > 3 and w[3] is not None:
                e["konusmaci"] = w[3]
            kelimeler.append(e)
    if not metin:
        metin = [metin_parcalari(resp)]
    return {"metin": "\n".join(metin).strip(), "kelimeler": kelimeler}


async def transkript(dosya: str, model: str = "gemini-transcribe-1", dil: str | None = None,
                     konusmaci: bool = False, akilli: bool = False, sozluk: str | None = None,
                     klasor: Path | None = None, sure: int = 1800) -> dict:
    """Ses dosyasını yazıya döker; .txt, kelime zamanlı .json ve .srt yazar.
    AI Studio dosyayı Drive'daki kendi klasörüne de yükler; iş bitince o kopya çöpe taşınır (drive_copte)."""
    dosya = str(Path(dosya).resolve())
    async with oturum() as page:
        await page.goto(f"{SITE}/prompts/new_chat?model={model}", wait_until="domcontentloaded")
        await page.get_by_text("Turn speech to transcriptions").wait_for(timeout=30000)
        await gecici_sohbet(page)
        if konusmaci:
            await page.get_by_role("switch", name="Speaker labels").click()
        if akilli:
            await page.get_by_role("switch", name="Smart transcription").click()
        if sozluk:
            v = page.get_by_placeholder(re.compile("vocabulary", re.I)).first
            await v.fill(sozluk)
        if dil:
            await page.get_by_text("Detect").first.click()
            await page.wait_for_timeout(800)
            await page.locator(".cdk-overlay-container").get_by_text(dil, exact=False).first.click(timeout=10000)
        await page.locator("input[type=file]").first.set_input_files(dosya)
        dugme = page.get_by_role("button", name="Transcribe", exact=True).last
        for _ in range(120):
            if await dugme.is_enabled():
                break
            await page.wait_for_timeout(1000)
        await gecici_sohbet(page)
        page.kayit.clear()
        await dugme.click()
        k = await _uretimi_bekle(page, sure)
        if k["status"] != 200:
            raise RuntimeError(f"AI Studio hata {k['status']}: {k['resp'][:300]}")
        drive = await _drive_temizle(page, {})
    t = transkript_coz(k["resp"])
    hedef = Path(klasor) if klasor else CIKTI
    hedef.mkdir(parents=True, exist_ok=True)
    kok = hedef / f"{Path(dosya).stem}-transkript"
    kok.with_suffix(".txt").write_text(t["metin"], encoding="utf-8")
    kok.with_suffix(".json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    dosyalar = [str(kok.with_suffix(".txt")), str(kok.with_suffix(".json"))]
    if t["kelimeler"]:
        kok.with_suffix(".srt").write_text(kelimelerden_srt(t["kelimeler"]), encoding="utf-8")
        dosyalar.append(str(kok.with_suffix(".srt")))
    return {"metin": t["metin"], "kelime_sayisi": len(t["kelimeler"]), "dosyalar": dosyalar,
            "model": model, **drive}


# ---------- model listesi ----------
async def modeller() -> list[dict]:
    async with oturum() as page:
        await page.goto(f"{SITE}/prompts/new_chat", wait_until="domcontentloaded")
        for _ in range(30):
            await page.wait_for_timeout(1000)
            g = [k for k in page.kayit if k["m"] == "ListModels" and k["status"] == 200]
            if g:
                break
        else:
            raise RuntimeError("model listesi alınamadı")
    out = []
    for m in json.loads(g[-1]["resp"])[0]:
        out.append({"ad": m[0].replace("models/", ""), "gorunen": m[3], "aciklama": m[4]})
    return out


if __name__ == "__main__":
    import sys
    r = asyncio.run(seslendir(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "Enzo",
                              hedef=Path(sys.argv[3]) if len(sys.argv) > 3 else None))
    print(r)
