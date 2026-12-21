# Reels skill — tasarım

Tarih: 2026-12-12 · Durum: onaylandı

## Amaç

Ajana (Claude Code, Codex vb.) "bu videoyu Reels yap" denince ham video, Instagram'a hazır bir MP4'e dönüşsün. Her şey yerelde ve ücretsiz çalışır. Önce GitHub'da ücretsiz yayınlanır; istenirse sonra Agensi'ye konur.

## Yaklaşımlar

- **A. Hazır betik + talimat (seçildi):** `SKILL.md` + `reels.py`. Ajan betiği seçeneklerle çağırır. Her seferinde aynı sonuç, test edilebilir.
- **B. Sadece talimat:** ajan `ffmpeg` komutunu her seferinde kendisi kurar. Sonuç ajana göre değişir; satılan bir ürün için güvenilmez.
- **C. Tarayıcı uygulamasını görünmez çalıştırmak:** tüm efektler gelir ama ağır, kırılgan ve dışa aktarma gerçek zamanlı.

## Kapsam

- Konum: `skills/reels/` (`SKILL.md`, `reels.py`).
- Girdi: tek video dosyası.
- Çıktı: 1080×1920 (9:16), H.264 High, `yuv420p`, sabit 30 fps, AAC, `+faststart` — uygulamanın dışa aktarma ayarıyla aynı.
- Seçenekler:
  - `--fill blur|crop|color` (varsayılan `blur`), `--color` düz renk için
  - `--cut-silence`: sessiz yerleri keser (uygulamada `auto-editor` yerine `ffmpeg silencedetect` kullanıldı; ek bağımlılık yok)
  - `--subtitles`: `faster-whisper` ile Türkçe altyazı çıkarır ve videoya gömer
  - `--text "..."`: üste yazı
  - `--out`: çıktı dosyası
- Gerekli tek araç `ffmpeg`. Diğerleri isteğe bağlı; eksikse betik kurulum komutunu söyler.

## Kapsam dışı

Geçişler, efektler, müzik, seslendirme, çoklu klip birleştirme, arayüz.

## Asla

Video bilgisayardan çıkmaz. Ücretli API çağrısı yok.

## Kararlar (geliştiricinin)

- Python (bash değil): Windows'ta da çalışsın; Python zaten README'de gereksinim.
- İlk sürüm tek video.
- Yazı ve altyazıda sistem fontu (lisans sorunu olmasın).
- Test: sentetik video üretip `ffprobe` ile boyut/codec kontrolü yapan `test` betiği.
- Commit, PR ve README'de yapay zeka atfı yok.
