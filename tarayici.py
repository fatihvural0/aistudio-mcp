"""AI Studio profilli Chrome'u otomasyon işareti olmadan açar (CDP 9333), açık olanı bulur, düzgün kapatır.

Headless'ta Google 403 veriyor; bu yüzden gerçek pencere, ama ekran dışında.
Kapatma CDP Browser.close ile yapılır (zorla öldürmek "Sayfalar geri yüklensin mi?" kutusunu çıkarır).
"""
import json
import re
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

KOK = Path(__file__).parent
PROFIL = KOK / "profil"
PORT = 9333


def _chrome_bul() -> str:
    """Chrome'un yerini bulur (Windows / macOS / Linux). AISTUDIO_CHROME ortam değişkeniyle de verilebilir."""
    import os
    import shutil
    adaylar = [os.environ.get("AISTUDIO_CHROME", ""),
               r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
               os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
               "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
               shutil.which("google-chrome") or "", shutil.which("chrome") or ""]
    for a in adaylar:
        if a and Path(a).exists():
            return a
    raise RuntimeError("Google Chrome bulunamadı. Chrome'u kur ya da AISTUDIO_CHROME ile yolunu ver.")


CHROME = _chrome_bul()


def acik_mi() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def _temiz_cikis_isaretle() -> None:
    """Önceki kapanış düzgün değilse profili 'normal kapandı' diye işaretle (geri yükleme kutusu çıkmasın)."""
    pref = PROFIL / "Default" / "Preferences"
    if not pref.exists():
        return
    t = pref.read_text(encoding="utf-8")
    yeni = re.sub(r'"exit_type":\s*"[^"]*"', '"exit_type":"Normal"', t).replace('"exited_cleanly":false', '"exited_cleanly":true')
    if yeni != t:
        pref.write_text(yeni, encoding="utf-8")


def ac(gorunur: bool = False) -> None:
    if acik_mi():
        return
    _temiz_cikis_isaretle()
    args = [CHROME, f"--user-data-dir={PROFIL}", f"--remote-debugging-port={PORT}", "--no-first-run",
            "--no-default-browser-check", "--password-store=basic", "--disable-extensions", "--disable-sync",
            "--hide-crash-restore-bubble", "--disable-session-crashed-bubble", "--window-size=1600,1000"]
    if not gorunur:
        args.append("--window-position=-3000,-3000")
    args.append("about:blank")
    subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(40):
        if acik_mi():
            time.sleep(1)
            return
        time.sleep(0.5)
    raise RuntimeError("Chrome açılmadı")


def kapat() -> None:
    """Chrome'u kendi kapatma komutuyla kapatır."""
    if not acik_mi():
        return
    import asyncio
    from playwright.async_api import async_playwright

    async def _k():
        async with async_playwright() as pw:
            br = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
            cdp = await br.new_browser_cdp_session()
            try:
                await cdp.send("Browser.close")
            except Exception:
                pass
    asyncio.run(_k())
    for _ in range(20):
        if not acik_mi():
            return
        time.sleep(0.5)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "kapat":
        kapat()
        print("kapandı")
    else:
        ac(gorunur="gorunur" in sys.argv)
        print("açık, port", PORT)
