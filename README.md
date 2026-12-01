# Mini YouTube Video Edit

Tarayıcıda çalışan, kurulum gerektirmeyen basit video düzenleyici. Tek dosya (`index.html`), sunucuya hiçbir şey yüklemez; videon bilgisayarından çıkmaz.

## Hızlı başlat

```bash
git clone https://github.com/Feridun44/mini-youtube-video-edit.git
cd mini-youtube-video-edit
./baslat.command
```

Sonra tarayıcıda aç: **http://localhost:8080**

- macOS: `baslat.command` dosyasına çift tıklaman da yeter.
- Windows: `baslat.bat` dosyasına çift tıkla.
- Gereken tek şey Python 3 (macOS ve çoğu Linux'ta hazır gelir).

> Mikrofonla kayıt için siteyi `localhost` üzerinden açman gerekir; `index.html`'i doğrudan dosya olarak açarsan tarayıcı mikrofona izin vermez.

## Özellikler

- **Video:** birden çok videoyu ekleyip birleştirme, zaman çizelgesinde sürükleyerek sıralama, kenardan sürükleyerek kesme, bölme, klip başına ses
- **Fotoğraf:** fotoğrafı klip olarak ekleme (süre ayarı, yavaş yakınlaşma) ya da videonun üstüne görsel katmanı (logo, çıkartma; boyut, saydamlık, köşe, gölge, giriş/çıkış animasyonu)
- **Fotoğraflardan video:** 6 hazır stil, fotoğraf başına ayrı süre, toplu süre (15/30/60 sn, seslendirmeye ya da müziğin ritmine), karışık kamera hareketi, çerçeve (beyaz, polaroid, yuvarlak), sıralama (ad, tarih, ters, karışık), fotoğraf başına yazı, başta/sonda karartma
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
- **Yazı stilleri:** saydam (yarı saydam, buzlu cam, içi boş, ters renk, karışım, oyma, eriyen, yankı), renkli (degrade, iki renk, altın, krom, hologram, gün batımı), efektli (neon, ışıltı, glitch, 3 boyutlu, çizgi roman, çıkartma); hazır renkler, opaklık, tüm yazılara uygulama
- **Altyazı:** tarayıcıda otomatik altyazı (Whisper, ses dışarı gönderilmez), SRT/VTT içe/dışa aktarma, elle satır ekleme ve düzenleme; kelime vurgulu / klasik / kutulu / minimal stiller; önizlemede sürükleyerek konumlama
- **Hız:** klip başına 0.1x – 5x (hazır butonlar, serbest kaydırıcı, zaman çizelgesinde hız menüsü); hedef süreye sığdırma; hız eğrileri (yavaş başla, yavaş bitir, ortası ağır, ortası hızlı); tüm kliplere uygulama. Süre hıza göre kısalır/uzar, ses perdesi korunur
- **Kırpma:** klip başına üst/alt/sol/sağ kenarları kes (ör. alttaki bozuk kısım), tüm kliplere uygula; tek tıkla Shorts'a çevir (9:16 tam ekran, görünen kısmı sürükleyerek seç)
- **Klip başına görünüm:** kırpma, yakınlaştırma, filtre ve renk seçili klibe ya da tüm kliplere uygulanır (Görüntü sekmesindeki seçim)
- **Düzeltme:** tek tuşla otomatik düzeltme, pozlama, parlak alanlar, gölgeler, beyazlar, siyahlar, sıcaklık, renk tonu, canlılık, netlik, berraklık, pus giderme, gürültü azaltma, döndürme, çevirme, ufuk düzeltme, önce/sonra karşılaştırma (WebGL2; Safari'de de çalışır)
- **Görüntü efektleri:** 23 efekt, güç ayarlı, birlikte kullanılabilir: parlama, ışık sızması, bokeh, lens parlaması, glitch, eski film, yarım ton, piksel, ayna, kaleydoskop, duotone, çizgi film, çizim, balık gözü, yuvarlak/şerit odak, tilt-shift, hareket bulanıklığı, kar, yağmur, toz, konfeti, kıvılcım
- **Görüntü:** 20 hazır filtre (sinematik, teal-orange, analog film, altın saat, neon gece, pastel, noir, rüya, Polaroid, moody…) + güç ayarı, vinyet, parlaklık, kontrast, doygunluk, yakınlaştırma
- **Seslendirme:** geri sayımlı mikrofon kaydı, seviye göstergesi, dalga görünümü, kırpma, kaydırma, açılış/kapanış geçişi
- **Ses iyileştirme:** uğultu temizleme, gürültü kapısı, EQ, kompresör, normalize, önce/sonra dinleme
- **Arka plan müziği:** seviye, şarkıda başlangıç noktası, döngü, açılış/kapanış geçişi, konuşurken otomatik kısma
- **Yazı animasyonu:** giriş (belirme, büyüme, kayma, daktilo, kelime kelime), çıkış (solma, küçülme), süre ayarı
- **Otomatik kısma:** konuşurken video sesini kendiliğinden kısar
- **Dışa aktarma:** standart MP4 (H.264 + AAC, sabit kare hızı; profil Chrome'da High, Safari'de Baseline), WhatsApp ve Instagram'da sorunsuz açılır; tek kare PNG. Chrome'da 1080p (30/60 fps) ya da 4K (30 fps) ve üç kalite; Safari'de 1080p 30 fps
- **Hazır görseller:** 28 arka plan (düz, degrade, doku, ışık, çerçeve) ve kendi rengin; tek tıkla 3 sn'lik klip olarak, istenirse üstünde yazıyla eklenir. Görselleri tarayıcı çizer, dış dosya ve lisans yoktur. Seçili ya da işaretli klipler tek tuşla siyah beyaz olur
- **Ses düzeyi:** dışa aktarırken bütün ses ölçülüp (ITU-R BS.1770) yaklaşık -14 LUFS'a getirilir, tepe sınırlayıcı patlamayı önler; istenirse olduğu gibi bırakılır. Önizlemede sol/sağ seviye göstergesi

- **Otomatik kayıt:** videolar, yazılar, ses ve ayarlar tarayıcıda (IndexedDB) saklanır; sayfa yenilense de kaldığın yerden devam edersin. "Sıfırla" hepsini siler.
- **Değişiklik çubuğu:** en üstte seçili klibe ve videoya yapılan her değişiklik etiket olarak görünür; gruplara göre süzülür, tıklayınca ayarı açar, × ile tek tek kaldırılır
- **Fotoğraf geçişi:** fotoğrafların geçişi tek yerden seçilir; "Geçişi ve hareketi kaldır" kaymayı ve yakınlaşmayı tek tıkla kapatır
- **Toplu düzenleme:** klip, fotoğraf ve yazıların yanındaki kutucukları işaretle; ayarlar yalnız işaretlilere birlikte uygulanır, tek ↶ ile geri alınır
- **Fotoğraf gibi akma:** video akıcı oynamak yerine art arda fotoğraflar gibi kare kare atlar; karenin ekranda kalma süresi 0,05–2 sn arası seçilir, ses normal akar
- **Düzelt sekmesi:** büyük görüntüde fareyle kırpma (serbest ya da hazır oran), baş/son kesme, kare kare gezme, bölme, aradan parça çıkarma ve renk düzeltme
- **Kurguya ekle:** Düzelt'in kendi listesi vardır; "Kurguya ekle" diyene kadar zaman çizelgesi değişmez. Kurgudaki klip "Düzelt'e al" ile getirilip sonra güncellenebilir
- **Sade paneller:** solda malzeme (Medya, Ses), sağda düzenleme (Klip, Görünüm, Yazı, Altyazı, Proje); bölümler açılıp kapanır, kapalıyken o anki değeri gösterir
- **Hızlı kurgu:** J/K/L ile sarma ve oynatma, I/O ile baş/son kesme, F ile kareyi dondurma, ↑/↓ ile kesimler arasında gezme, `?` ile kısayol listesi
- **İşaretçi ve ritim:** M ile işaretçi, müziğin vuruşları tek tuşla çizelgede; klip ve yazı kenarları bunlara yapışır
- **Ayar kopyala / yapıştır:** bir klibin rengi, hızı, hareketi, sesi vb. seçilerek işaretli kliplere geçer
- **Ses dalgası:** video kliplerinin üstünde (30 dakikayı ya da 500 MB'ı aşan dosyalarda gösterilmez)
- **Anahtar kare:** klip, yazı ve görselde konum, boyut, dönüş, opaklık; klip ve müzikte ses seviyesi zamanla değişir; kareler arası 5 geçiş türü, çizelgede sürüklenebilen noktalar
- **Video katmanı (B-roll):** ana videonun üstüne ikinci video; tam ekran, köşe ya da yarım kare; yeşil ekran silme, maske, 9 karışım modu (görsellerde de), ses, hız ve anahtar kare
- **J/L kesim:** klibin sesi görüntüden 5 sn'ye kadar önce başlar ya da sonra biter (1x hızda)
- **Profesyonel renk:** RGB eğrileri, gölge/orta/parlak renk tekerlekleri, 8 renk için HSL, `.cube` LUT (1B/3B), bir klibin rengini başka klibe benzetme; dalga, RGB, vektör ve histogram göstergeleri
- **Geri al / yinele:** Ctrl/Cmd+Z, Ctrl/Cmd+Shift+Z ya da üst çubuktaki ↶ ↷

## Notlar

- Proje aynı anda tek sekmede kaydedilir; ikinci sekmede uyarı çıkar, "Burada devam et" ile kayıt o sekmeye geçer.
- Geri yüklemede okunamayan dosyanın klibi silinmez, yer tutucuyla korunur.
- Otomatik altyazı ve MP4 dönüştürme kütüphaneleri internetten geldiği için çevrimdışı çalışmaz.
- Dışa aktarmanın ilk yaklaşık 1 saniyesi ısınmadır, MP4'e çevrilirken atılır (videonun başı donmasın diye). Fotoğraflar uzun kenarı 2560 piksele küçültülerek kullanılır. 4K dışa aktarırken en çok 24 fotoğraf 3840 piksel kullanılır. 4K 60 fps gerçek zamanda yetişmediği için yok; ağır efektli projede 4K 30 fps de yavaş kalabilir (sonuç mesajında yazar).
- Chrome'da kareler doğrudan kodlanır (WebCodecs + AudioWorklet), ayrıca dönüştürme gerekmez. Safari'de tarayıcı kaydı alınıp MP4'e çevrilir. Dışa aktarırken sekme gizlenirse kayıt bekler. Chrome yeni açıldığında donanım kodlayıcısı ilk kullanımda ~5 sn durabiliyor; kayıttan önce ısındırılır, bu yüzden ilk dışa aktarma birkaç saniye geç başlar.
- Dışa aktarma gerçek zamanlıdır: 30 sn'lik video yaklaşık 30 sn sürer, sekmeyi açık tut.
- Arayüz fontu Plus Jakarta Sans (SIL Open Font License), Google Fonts'tan yüklenir.
- Fontlar: Anton, Archivo Black, Bangers, Bebas Neue, Caveat, Montserrat, Oswald, Pacifico, Playfair Display ve Poppins Google Fonts'tan yüklenir (hepsi SIL Open Font License). Impact, Arial ve Georgia sistem fontlarıdır, bilgisayarında yoksa yedek font kullanılır.
- Otomatik altyazı için [Transformers.js](https://github.com/huggingface/transformers.js) (Apache-2.0) ve Whisper base modeli (MIT) ilk kullanımda indirilir (~80 MB), sonra tarayıcı önbelleğinde kalır.
- MP4 dönüştürme için [Mediabunny](https://mediabunny.dev) (MPL-2.0) dışa aktarma sırasında CDN'den yüklenir; bunun için internet gerekir. İnternet yoksa ham kayıt indirilir.
- Bu proje YouTube veya Google ile bağlantılı değildir.

## Lisans

MIT. Ayrıntılar için [LICENSE](LICENSE) dosyasına bak.
