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

### Linkten Video ve MP4/MP3 indirme (isteğe bağlı)

Linkten Video bölümü için FFmpeg, YouTube, Instagram ve X bağlantıları için ayrıca yt-dlp gerekir [yt-dlp](https://github.com/yt-dlp/yt-dlp) ve [FFmpeg](https://ffmpeg.org). İkisi de ücretsizdir:

- macOS: `brew install yt-dlp ffmpeg`
- Windows: `winget install yt-dlp.yt-dlp Gyan.FFmpeg`

İndirme çalışmazsa önce yt-dlp'yi güncelle (`brew upgrade yt-dlp` / `winget upgrade yt-dlp.yt-dlp`).

> Mikrofonla kayıt için siteyi `localhost` üzerinden açman gerekir; `index.html`'i doğrudan dosya olarak açarsan tarayıcı mikrofona izin vermez.

### AI kalite artırma (isteğe bağlı)

Düşük çözünürlüklü videoyu kendi bilgisayarında netleştirir. FFmpeg (yukarıda) ve ücretsiz [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) gerekir:

1. [Real-ESRGAN v0.2.5.0](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0) sayfasından sistemine uygun `realesrgan-ncnn-vulkan` zip dosyasını indir.
2. İçindekileri (program ve `models` klasörü) `~/.local/realesrgan/` ya da proje içindeki `realesrgan/` klasörüne çıkar. macOS ve Linux'ta programa izin ver: `chmod +x realesrgan-ncnn-vulkan`.
3. Siteyi yeniden başlat. Başka bir yerdeyse `KURGU_REALESRGAN` ortam değişkenine programın yolunu yaz.

Apple M2'de 1080p çıktı için ölçülen hız: 480p kaynakta Hızlı model saniyede yaklaşık 2,2 kare (30 sn'lik 30 fps video yaklaşık 7 dk); Kaliteli model kare başına yaklaşık 10-13 sn.

### Sarsıntı bulanıklığı giderme (isteğe bağlı, yalnızca Mac)

El titremesiyle bulanmış videoyu toparlar. macOS 15+ ve Apple geliştirici araçları (`xcode-select --install`) gerekir. `bulaniklik-kur.command` dosyasına çift tıkla ya da:

```bash
./bulaniklik-kur.command
```

Betik [NAFNet](https://github.com/megvii-research/NAFNet) modelinin (MIT) [Core ML sürümünü](https://huggingface.co/singletonstudio/NAFNet-REDS-CoreML) (136 MB) indirir, doğrular ve `~/.local/nafnet/` klasörüne kurar. Başka klasör için `KURGU_NAFNET` kullan. Sonra siteyi yeniden başlat; seçenek Kalite Artır sekmesindedir ve kapalı başlar.

- Net videoda açma: ince dokuyu yumuşatır. Odak kaçmasını ve hızlı hareket eden nesneleri düzeltmez.
- Apple M2'de 854×480 kare başına yaklaşık 0,6 sn ekler (30 sn'lik 30 fps video yaklaşık 9 dk). Kaynak en fazla Full HD olabilir.

## Özellikler

- **Linkten Video** (üst menü; "AI Kalite Artırıcı" düğmesi de buraya açılır). Beş sekme aynı medya kütüphanesini kullanır:
  - **Linkten Aktar:** bağlantı analizi, kaynakta gerçekten bulunan kaliteler, gerçek ilerleme, kopunca kaldığı yerden devam, teknik bilgi kartı; videoyu ya da yalnız sesini MP3 olarak indirme
  - **Kalite Artır:** ölçüme göre "Tek Tuşla Maksimum Kalite", 1x-4x AI büyütme (en fazla 4K), 11 profil, 11 filtre, Mac'te sarsıntı bulanıklığı giderme, 3 performans modu, gerçek önizleme, kaydırıcılı ve yan yana karşılaştırma
  - **Kes ve Dönüştür:** kare hassasiyetinde çok bölümlü kesim, hız, döndürme, kırpma, en-boy oranı, bulanık ya da renkli arka plan, siyah bant; MP4, MOV, WebM, MKV ve H.264, H.265, VP9, AV1; yeniden kodlamadan biçim değiştirme
  - **Toplu İşlem:** çok bağlantı ve dosya, video başına profil, sıralı kuyruk, sıra değiştirme, iptal, tekrar deneme
  - **İşlem Geçmişi:** sonuçlar ve geçici dosya temizliği
- **MP4/MP3 indirme:** YouTube, Instagram ve X linkinden MP4 (1080p/720p/480p) ya da MP3; bilgisayara kaydet veya doğrudan kurguya ekle
- **Video:** birden çok videoyu ekleyip birleştirme, zaman çizelgesinde sürükleyerek sıralama, kenardan sürükleyerek kesme, bölme, klip başına ses
- **Fotoğraf:** fotoğrafı klip olarak ekleme (süre ayarı, yavaş yakınlaşma) ya da videonun üstüne görsel katmanı (logo, çıkartma; boyut, saydamlık, köşe, gölge, giriş/çıkış animasyonu)
- **Fotoğraflardan video:** 6 hazır stil, toplu süre (15/30/60 sn, seslendirmeye ya da müziğin ritmine), karışık kamera hareketi, çerçeve (beyaz, polaroid, yuvarlak), sıralama (ad, tarih, ters, karışık), fotoğraf başına yazı, başta/sonda karartma
- **Klip sıralama:** zaman çizelgesinde sürükle (klip yerinde soluk kalır, bırakılacak yer çizgiyle gösterilir, Esc iptal eder), klip listesinde ⠿ tutamağıyla sürükle-bırak, ← Sola / Sağa → ya da Alt/Option + ← →
- **Zaman çizelgesi:** yazı ve görsel bloklarını sürükleyerek kaydırma, kenarlarından uzatma/kısaltma; klip sınırlarına ve oynatma çizgisine yapışma; cetvelde sürükleyerek sarma; saliseli cetvel, klip süresi ve oynatma çizgisi; yakınlaştırma (Cmd/Ctrl + tekerlek, − +, Sığdır)
- **Geçişler:** yumuşak, kararma, flaş, kaydırma, yakınlaşma, bulanık, ışık sızması, whip pan, zoom vuruşu, dönme, glitch, sarsıntı (süre ayarlı; kaydırma ve whip pan için 4 yön: ← → ↑ ↓; yakınlaşma ve zoom vuruşu için içeri/dışarı; her klibe ayrı geçiş seçilebilir)
- **Kamera hareketi:** klip başına yakınlaş, uzaklaş, zoom vuruşu, sola/sağa kay, el kamerası, titreme; tüm kliplere uygulama
- **Yanıp sönme:** klip başına anlık beyaz, siyah ya da sırayla beyaz + siyah; hız (saniyede 1–3) ve güç ayarı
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

## Linkten Video: destek ve sınırlar

| Kaynak | Durum |
| --- | --- |
| Doğrudan https MP4, MOV, WebM, MKV | Aktarılır |
| YouTube, Shorts, Instagram, Reels | yt-dlp ile aktarılır; giriş isteyen, gizli, canlı ve DRM'li içerik desteklenmez |
| Dropbox, Google Drive | Herkese açık tek dosya aktarılır; Drive büyük dosyalarda uyarı sayfası gösterirse aktarılamaz |
| X / Twitter | Herkese açık tek gönderi için x.com veya twitter.com linkini yapıştır. Birden çok video varsa ilk video alınır. Belirli bir videoyu seçmek için sonu `/video/2` gibi bir bağlantı kullan. |
| TikTok, Facebook, Vimeo, Reddit, Twitch, OneDrive | Yalnızca tanınır; resmi indirme yolu gösterilir |

- **Olmayanlar:** AI FPS artırma, yüz iyileştirme, odak kaçması düzeltme, akıllı kırpma, 8K AI çıktı, HDR koruma. FPS yalnızca düşürülebilir.
- **Dosyalar:** her video ve sonuç sayfayı açan tarayıcı oturumuna aittir. Geçici dosyalar sayfa kapandıktan 30 dakika sonra, indirilmemiş sonuçlar 24 saat sonra, sunucu kapanınca hemen silinir. Asıl dosyana dokunulmaz.
- **Güvenlik:** sunucu yalnızca bu bilgisayarı dinler ve başka sitelerden gelen istekleri reddeder. Doğrudan bağlantılarda yalnızca https açılır; yerel ağ adresleri her yönlendirmede engellenir. FFmpeg girdileri ağa ya da başka dosyaya erişemez.
- **Web'de yayınlama:** işlem motoru Python ve FFmpeg ister; GitHub Pages gibi statik sitelerde Linkten Video çalışmaz. Kod yerel kullanım içindir: internete açmadan önce kullanıcı girişi, kullanıcı başına kota ve süreç yalıtımı eklenmelidir.
- **Kod yapısı:** `servisler/` işlem motoru (kaynaklar, medya, kalite, disaaktar, isler), `arayuz/` sekmeler, `sunucu.py` HTTP katmanı.

X bağlantıları için giriş bilgisi, çerez veya ücretli API kullanılmaz. Giriş, gizlilik ve erişim kısıtları nedeniyle bazı gönderiler aktarılamayabilir. Yalnızca erişim ve indirme iznin olan içerikleri [X kullanım koşullarına](https://x.com/tr/tos) uygun şekilde aktar. X, önceden yazılı izin olmadan otomatik veri toplamayı yasaklıyor.

## Notlar

- AI, kaybolan ayrıntıyı tahmin eder; çok düşük kaliteli videoda küçük yüz ve yazılar bozulabilir. 4 katın üstü klasik büyütmeyle tamamlanır. HDR video SDR'ye çevrilir. AI en fazla Full HD kaynak kabul eder. Linkten Video'da sınır 3 saat ve 4 GB'tır; uzun videoda AI işlemi saatler ya da günler sürebilir, önce tahmini süreye bak.
- Linkten indirme tek videoyu indirir; oynatma listesi, canlı yayın, gizli ve giriş isteyen içerikler desteklenmez. Yalnızca kendi içeriğini ya da izin aldığın içeriği indir; platform kuralları ve telif hakkı senin sorumluluğundadır.
- Testler: `sh testler/hepsi.sh` (Windows: `python -m unittest discover -s testler`)
- Dışa aktarma gerçek zamanlıdır: 30 sn'lik video yaklaşık 30 sn sürer, sekmeyi açık tut.
- Arayüz fontu Plus Jakarta Sans (SIL Open Font License), Google Fonts'tan yüklenir.
- Fontlar: Anton, Bebas Neue, Montserrat, Poppins Google Fonts'tan yüklenir (SIL Open Font License). Impact, Arial ve Georgia sistem fontlarıdır, bilgisayarında yoksa yedek font kullanılır.
- Otomatik altyazı için [Transformers.js](https://github.com/huggingface/transformers.js) (Apache-2.0) ve Whisper modeli (MIT) ilk kullanımda indirilir: "Hızlı" base (~80 MB) veya "Daha doğru" small (~250 MB). Sonra tarayıcı önbelleğinde kalır. Altyazı SRT ya da düz metin (TXT) olarak indirilebilir.
- MP4 dönüştürme için [Mediabunny](https://mediabunny.dev) (MPL-2.0) dışa aktarma sırasında CDN'den yüklenir; bunun için internet gerekir. İnternet yoksa ham kayıt indirilir.
- Bu proje YouTube, Google, Instagram veya X ile bağlantılı değildir.

## Lisans

MIT. Ayrıntılar için [LICENSE](LICENSE) dosyasına bak.
