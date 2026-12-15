"""AI Studio profiline bir kez elle giriş (otomasyonsuz gerçek Chrome).

    .venv\\Scripts\\python.exe giris.py   (macOS/Linux: .venv/bin/python giris.py)
Açılan pencerede Google'a gir, AI Studio'nun seslendirme sayfası açılınca pencereyi kapat.
"""
import subprocess
from pathlib import Path

from tarayici import CHROME
PROFIL = Path(__file__).parent / "profil"
URL = "https://aistudio.google.com/generate-speech"

if __name__ == "__main__":
    PROFIL.mkdir(exist_ok=True)
    subprocess.Popen([
        CHROME, f"--user-data-dir={PROFIL}", "--no-first-run", "--no-default-browser-check",
        "--password-store=basic", "--window-position=0,0", URL,
    ])
    print("Chrome açıldı: Google'a gir, seslendirme sayfası yüklenince pencereyi kapat.")
