# AI Studio MCP — kurulum talimatı (Claude için)

Bu dosya, bu paketi kuracak yapay zekâ asistanı (Claude Code ya da Claude Desktop) içindir.
Kullanıcı sana "bu klasördeki KURULUM.md'yi takip et" dediğinde adımları sırayla uygula,
her adımın sonucunu kontrol et, takıldığın yerde kullanıcıya sade Türkçeyle söyle.

## Bu ne işe yarar
Google AI Studio sitesini (aistudio.google.com) **API anahtarı olmadan**, kullanıcının kendi Google
hesabıyla, sitenin kendisi üzerinden kullanan bir MCP sunucusu. Ücret yok; AI Studio'nun ücretsiz
kotası geçerli. Araçlar:

| Araç | İş |
|---|---|
| `aistudio_seslendir` | Metni Gemini TTS ile seslendirir (WAV) |
| `aistudio_sohbet` | Herhangi bir AI Studio metin modeline soru sorar (dosya eklenebilir) |
| `aistudio_transkript` | Ses dosyasını yazıya döker (.txt, .json, .srt) |
| `aistudio_gorsel` | Görsel üretir |
| `aistudio_muzik` | Lyria ile müzik üretir (MP3) |
| `aistudio_video` | Kısa video üretir |
| `aistudio_modeller` | Güncel model listesi |
| `aistudio_kapat` | Arka plandaki Chrome'u kapatır |

Nasıl çalışır: ayrı bir Chrome profili ekranın dışında açılır (port 9333), sayfada yazar/tıklar,
sitenin cevabını ağdan alır. Görünmez (headless) kip Google'da çalışmadığı için gerçek pencere kullanılır.
Çıktılar varsayılan olarak `Masaüstü\AI Studio` klasörüne iner.

## Gerekenler
- **Google Chrome** kurulu olmalı (normal yerinde değilse `AISTUDIO_CHROME` ortam değişkeniyle yolu verilir).
- **Python 3.10 veya üstü.** Yoksa kullanıcıya söyle ve python.org'dan kurmasını iste
  (Windows'ta kurulumda "Add Python to PATH" işaretlenmeli).
- Bir Google hesabı (AI Studio'ya girebilen).

## Adımlar

### 1. Klasörü kalıcı bir yere koy
Paketi zipten çıkarılmış hâliyle kalıcı bir yere taşı (Masaüstü ya da İndirilenler değil, çünkü
oradan silinebilir). Önerilen yol:
- Windows: `%USERPROFILE%\aistudio-mcp`
- macOS/Linux: `~/aistudio-mcp`

Aşağıda bu klasöre `<KLASOR>` denir; komutlarda gerçek tam yolu kullan.

### 2. Sanal ortam ve paketler
Windows (PowerShell):
```powershell
cd <KLASOR>
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```
macOS/Linux:
```bash
cd <KLASOR>
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```
Not: `playwright install` **gerekmez**; sunucu kurulu Chrome'a bağlanır, ayrı tarayıcı indirmez.

Kontrol: `.venv\Scripts\python.exe -c "import mcp, playwright; print('tamam')"` → `tamam` yazmalı.

### 3. Google girişi (bir kez, kullanıcı yapar)
```powershell
.venv\Scripts\python.exe giris.py
```
Bir Chrome penceresi açılır. **Şifreyi sen girme**; kullanıcıya şunu söyle:
"Açılan Chrome penceresinde Google hesabınla giriş yap. AI Studio'nun seslendirme sayfası
açılınca (şartları kabul etmeni isterse kabul et) pencereyi kapat ve bana haber ver."
Giriş bilgisi `<KLASOR>\profil` klasöründe kalır; bu klasör kişiseldir, kimseyle paylaşılmamalı.

### 4. MCP sunucusunu kaydet
**Claude Code** kullanılıyorsa (tek satır, yolları tam ver):
```powershell
claude mcp add aistudio -s user -- "<KLASOR>\.venv\Scripts\python.exe" "<KLASOR>\sunucu.py"
```
**Claude Desktop** kullanılıyorsa `claude_desktop_config.json` dosyasına ekle
(Windows: `%APPDATA%\Claude\claude_desktop_config.json`, macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`).
Dosyada başka sunucular varsa silmeden `mcpServers` içine ekle:
```json
{
  "mcpServers": {
    "aistudio": {
      "command": "C:\\Users\\KULLANICI\\aistudio-mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\KULLANICI\\aistudio-mcp\\sunucu.py"]
    }
  }
}
```
(JSON içinde ters bölü çift yazılır. macOS'ta `.venv/bin/python` kullan.)

### 5. Yeniden başlat ve dene
Kullanıcıdan Claude'u tamamen kapatıp açmasını (Claude Code'da yeni oturum) iste. Sonra:
1. `aistudio_modeller` çağır → model listesi gelmeli.
2. `aistudio_seslendir` ile kısa bir deneme: metin "Merhaba, kurulum tamam.", ses "Enzo".
   `Masaüstü\AI Studio` içinde bir .wav oluşmalı.
3. Bittiğinde `aistudio_kapat`.

İkisi de çalıştıysa kullanıcıya "kurulum tamam" de.

## Sorun giderme
- **"Chrome açılmadı" / "Chrome bulunamadı":** Chrome kurulu mu bak; değilse yolu `AISTUDIO_CHROME`
  ortam değişkeniyle ver (MCP kaydında `env` olarak da verilebilir).
- **403 hatası ya da giriş sayfasına düşme:** oturum düşmüş. 3. adımı (giris.py) tekrarlat.
  Önce `aistudio_kapat` çağır ya da `python tarayici.py kapat` çalıştır, çünkü aynı profil iki kez açılamaz.
- **Port 9333 meşgul:** başka bir program kullanıyorsa `tarayici.py` içindeki `PORT` değiştirilebilir.
- **Bir düğme/alan bulunamadı:** AI Studio arayüzü İngilizce varsayılıyor. Google hesabının dili
  başka bir dildeyse AI Studio'yu İngilizceye al ya da `aistudio.py` içindeki düğme adlarını güncelle.
  Google sitenin tasarımını değiştirirse seçiciler de güncellenmeli.
- **Drive:** dosya eklenen işlerde AI Studio dosyayı kullanıcının Drive'ındaki "Google AI Studio"
  klasörüne yükler; sunucu iş bitince o kopyayı çöpe taşır (30 gün geri alınabilir). Klasörün adresi
  ilk seferde bulunup `drive_klasor.txt`'ye yazılır.
- **Gizlilik:** transkript/sohbet/görselde verilen dosyalar Google'a gider. Kişisel ya da gizli kayıtları gönderme.

## Ayarlar (isteğe bağlı ortam değişkenleri)
| Değişken | Ne |
|---|---|
| `AISTUDIO_CIKTI` | Çıktı klasörü (varsayılan `Masaüstü\AI Studio`) |
| `AISTUDIO_CHROME` | Chrome'un tam yolu |
| `AISTUDIO_DRIVE_KLASOR` | Drive'daki "Google AI Studio" klasörünün adresi (bulunamazsa) |
