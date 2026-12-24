# Mini YouTube Video Edit

Tarayıcıda çalışan, kurulum gerektirmeyen basit video düzenleyici. Editör `index.html` dosyasındadır; `sunucu.py` siteyi yalnızca kendi bilgisayarında açar. Videon bilgisayarından çıkmaz.

## Hızlı başlat

```bash
git clone https://github.com/Feridun44/mini-youtube-video-edit.git
cd mini-youtube-video-edit
./baslat.command
```

Sonra tarayıcıda aç: **http://localhost:8080**

- macOS: `baslat.command` dosyasına çift tıklaman da yeter.
- Windows: `baslat.bat` dosyasına çift tıkla.
- Gereken tek şey Python 3.9+ (macOS ve çoğu Linux'ta hazır gelir).

### MP4/MP3 indirme (isteğe bağlı)

YouTube ve Instagram linkinden MP4/MP3 indirmek için [yt-dlp](https://github.com/yt-dlp/yt-dlp) ve [FFmpeg](https://ffmpeg.org) gerekir. İkisi de ücretsizdir:

- macOS: `brew install yt-dlp ffmpeg`
- Windows: `winget install yt-dlp.yt-dlp Gyan.FFmpeg`

İndirme çalışmazsa önce yt-dlp'yi güncelle (`brew upgrade yt-dlp` / `winget upgrade yt-dlp.yt-dlp`).

> Mikrofonla kayıt için siteyi `localhost` üzerinden açman gerekir; `index.html`'i doğrudan dosya olarak açarsan tarayıcı mikrofona izin vermez.

### AI Kalite Artırıcı (isteğe bağlı)

Düşük çözünürlüklü videoyu kendi bilgisayarında netleştirir. FFmpeg (yukarıda) ve ücretsiz [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) gerekir:

1. [Real-ESRGAN v0.2.5.0](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0) sayfasından sistemine uygun `realesrgan-ncnn-vulkan` zip dosyasını indir.
2. İçindekileri (program ve `models` klasörü) `~/.local/realesrgan/` ya da proje içindeki `realesrgan/` klasörüne çıkar. macOS ve Linux'ta programa izin ver: `chmod +x realesrgan-ncnn-vulkan`.
3. Siteyi yeniden başlat. Başka bir yerdeyse `KURGU_REALESRGAN` ortam değişkenine programın yolunu yaz.

Apple M2'de 1080p çıktı için ölçülen hız: 480p kaynakta Hızlı model saniyede yaklaşık 2,2 kare (30 sn'lik 30 fps video yaklaşık 7 dk); Kaliteli model kare başına yaklaşık 10-13 sn.

## Özellikler

- **AI Kalite Artırıcı:** video analizi ve ayar önerisi, 1x-4x AI büyütme, 4K'ya kadar çıktı, 9 hazır mod, 10 ayrı filtre, gerçek önizleme, önce/sonra çizgisi, iptal; orijinal ses korunur
- **MP4/MP3 indirme:** YouTube ve Instagram linkinden MP4 (1080p/720p/480p) ya da MP3; bilgisayara kaydet veya doğrudan kurguya ekle
- **Video:** birden çok videoyu ekleyip birleştirme, zaman çizelgesinde sürükleyerek sıralama, kenardan sürükleyerek kesme, bölme, klip başına ses
- **Fotoğraf:** fotoğrafı klip olarak ekleme (süre ayarı, yavaş yakınlaşma) ya da videonun üstüne görsel katmanı (logo, çıkartma; boyut, saydamlık, köşe, gölge, giriş/çıkış animasyonu)
- **Fotoğraflardan video:** 6 hazır stil, toplu süre (15/30/60 sn, seslendirmeye ya da müziğin ritmine), karışık kamera hareketi, çerçeve (beyaz, polaroid, yuvarlak), sıralama (ad, tarih, ters, karışık), fotoğraf başına yazı, başta/sonda karartma
- **Klip sıralama:** zaman çizelgesinde sürükle (klip yerinde soluk kalır, bırakılacak yer çizgiyle gösterilir, Esc iptal eder), klip listesinde ⠿ tutamağıyla sürükle-bırak, ← Sola / Sağa → ya da Alt/Option + ← →
- **Zaman çizelgesi:** yazı ve görsel bloklarını sürükleyerek kaydırma, kenarlarından uzatma/kısaltma; klip sınırlarına ve oynatma çizgisine yapışma; cetvelde sürükleyerek sarma; saliseli cetvel, klip süresi ve oynatma çizgisi; yakınlaştırma (Cmd/Ctrl + tekerlek, − +, Sığdır)
- **Geçişler:** yumuşak, kararma, flaş, kaydırma, yakınlaşma, bulanık, ışık sızması, whip pan, zoom vuruşu, dönme, glitch, sarsıntı (süre ayarlı; kaydırma ve whip pan için 4 yön: ← → ↑ ↓; yakınlaşma ve zoom vuruşu için içeri/dışarı; her klibe ayrı geçiş seçilebilir)
- **Kamera hareketi:** klip başına yakınlaş, uzaklaş, zoom vuruşu, sola/sağa kay, el kamerası, titreme; tüm kliplere uygulama
- **Efektler:** film greni, VHS (tarama çizgileri, PLAY yazısı, sayaç), RGB kayması, sinema bantları, ilerleme çubuğu (üstte/altta, renk seçimi)
- **Sessiz yerleri kes:** konuşma videolarında uzun duraklamaları otomatik çıkarır (jump cut)
- **Hazır edit stilleri:** Slow edit, Velocity, Sinematik — tek tıkla tüm kliplere hız, geçiş ve renk uygular
- **Platformlar:** TikTok · Reels · Shorts (9:16, 1080×1920), YouTube (16:9, 1920×1080), Instagram gönderi (4:5), kare (1:1)
- **Boşluk doldurma:** bulanık arka plan, kırp ve doldur (sürükleyerek konum seç), yansıma, düz renk bant
- **Güvenli alan kılavuzu:** TikTok, Reels ve Shorts arayüzünün kapladığı yerleri önizlemede gösterir
- **Yazı:** font, boyut, renk, kenarlık, önizlemede sürükleyerek taşıma, yazı arka planı (kutu, satır, hap, kelime, bant, parıltı, çerçeve, eğik; renk/saydamlık/köşe ayarlı), her kelimeye ayrı renk (kelimeyi seç → renk seç → "Seçili kelimeyi renklendir")
- **Altyazı:** tarayıcıda otomatik altyazı (Whisper, ses dışarı gönderilmez), SRT/VTT içe/dışa aktarma, elle satır ekleme ve düzenleme; kelime vurgulu / klasik / kutulu / minimal stiller; önizlemede sürükleyerek konumlama
- **Hız:** klip başına 0.1x – 5x (hazır butonlar, serbest kaydırıcı, zaman çizelgesinde hız menüsü); hedef süreye sığdırma; hız eğrileri (yavaş başla, yavaş bitir, ortası ağır, ortası hızlı); tüm kliplere uygulama. Süre hıza göre kısalır/uzar, ses perdesi korunur
- **Kırpma:** klip başına üst/alt/sol/sağ kenarları kes (ör. alttaki bozuk kısım), tüm kliplere uygula; tek tıkla Shorts'a çevir (9:16 tam ekran, görünen kısmı sürükleyerek seç)
- **Klip başına görünüm:** kırpma, yakınlaştırma, filtre ve renk seçili klibe ya da tüm kliplere uygulanır (Görüntü sekmesindeki seçim)
- **Görüntü:** hazır filtreler (sinematik, vintage, siyah-beyaz, sıcak, soğuk, canlı, dramatik, mat) + güç ayarı, vinyet, parlaklık, kontrast, doygunluk, yakınlaştırma
- **Seslendirme:** geri sayımlı mikrofon kaydı, seviye göstergesi, dalga görünümü, kırpma, kaydırma, açılış/kapanış geçişi
- **Ses iyileştirme:** uğultu temizleme, gürültü kapısı, EQ, kompresör, normalize, önce/sonra dinleme
- **Arka plan müziği:** seviye, şarkıda başlangıç noktası, döngü, açılış/kapanış geçişi, konuşurken otomatik kısma
- **Yazı animasyonu:** giriş (belirme, büyüme, kayma, daktilo, kelime kelime), çıkış (solma, küçülme), süre ayarı
- **Otomatik kısma:** konuşurken video sesini kendiliğinden kısar
- **Dışa aktarma:** 1080×1920 standart MP4 (H.264 High + AAC, sabit 30 fps) — WhatsApp ve Instagram'da sorunsuz açılır; tek kare PNG

- **Otomatik kayıt:** videolar, yazılar, ses ve ayarlar tarayıcıda (IndexedDB) saklanır; sayfa yenilense de kaldığın yerden devam edersin. "Sıfırla" hepsini siler.
- **Geri al / yinele:** Ctrl/Cmd+Z, Ctrl/Cmd+Shift+Z ya da üst çubuktaki ↶ ↷

## Notlar

- AI, kaybolan ayrıntıyı tahmin eder; çok düşük kaliteli videoda küçük yüz ve yazılar bozulabilir. 4 katın üstü klasik büyütmeyle tamamlanır. HDR video SDR'ye çevrilir. AI en fazla Full HD kaynak, 30 dakika ve 4 GB kabul eder.
- Linkten indirme tek videoyu indirir; oynatma listesi, canlı yayın, gizli ve giriş isteyen içerikler desteklenmez. Yalnızca kendi içeriğini ya da izin aldığın içeriği indir; platform kuralları ve telif hakkı senin sorumluluğundadır.
- Sunucu testleri: `python3 -m unittest discover -s testler`
- Dışa aktarma gerçek zamanlıdır: 30 sn'lik video yaklaşık 30 sn sürer, sekmeyi açık tut.
- Arayüz fontu Plus Jakarta Sans (SIL Open Font License), Google Fonts'tan yüklenir.
- Fontlar: Anton, Bebas Neue, Montserrat, Poppins Google Fonts'tan yüklenir (SIL Open Font License). Impact, Arial ve Georgia sistem fontlarıdır, bilgisayarında yoksa yedek font kullanılır.
- Otomatik altyazı için [Transformers.js](https://github.com/huggingface/transformers.js) (Apache-2.0) ve Whisper modeli (MIT) ilk kullanımda indirilir: "Hızlı" base (~80 MB) veya "Daha doğru" small (~250 MB). Sonra tarayıcı önbelleğinde kalır. Altyazı SRT ya da düz metin (TXT) olarak indirilebilir.
- MP4 dönüştürme için [Mediabunny](https://mediabunny.dev) (MPL-2.0) dışa aktarma sırasında CDN'den yüklenir; bunun için internet gerekir. İnternet yoksa ham kayıt indirilir.
- Bu proje YouTube, Google veya Instagram ile bağlantılı değildir.

## Lisans

MIT. Ayrıntılar için [LICENSE](LICENSE) dosyasına bak.
