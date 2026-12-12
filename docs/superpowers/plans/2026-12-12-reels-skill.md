# Reels Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ajanın tek komutla ham videoyu Instagram Reels formatına çevirdiği bir skill (`skills/reels/`).

**Architecture:** `reels.py` saf fonksiyonlarla `ffmpeg` filtre zincirini kurar, sonra `ffmpeg`'i `subprocess` ile çağırır (shell yok, argüman listesi). İsteğe bağlı ön adımlar: `auto-editor` (sessiz kesim) ve `faster-whisper` (SRT). `SKILL.md` ajana ne zaman ve nasıl çağıracağını anlatır.

**Tech Stack:** Python 3 (yalnız standart kütüphane), `ffmpeg`/`ffprobe`, isteğe bağlı `auto-editor`, `faster-whisper`. Test: `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-12-reels-skill-design.md`

## Global Constraints

- Çıktı: 1080×1920, `libx264` `-profile:v high`, `-pix_fmt yuv420p`, `-r 30` (CFR, `-fps_mode cfr`), `aac` 48 kHz stereo, `-movflags +faststart`.
- Python yalnız standart kütüphane; `reels.py` hem modül hem CLI.
- Ağ çağrısı yok, ücretli API yok. (`faster-whisper` model indirmesi ilk kullanımda yereldir, ücretsizdir; SKILL.md bunu söyler.)
- Font: sistem fontu, fontconfig adıyla (`Arial`); dosya gömülmez.
- Commit/PR/README'de yapay zeka atfı yok.
- Test: `python3 -m unittest discover -s skills/reels/tests -v`. Lint: `python3 -m py_compile skills/reels/reels.py`.

## Review Focus

- Sessi olmayan girdi (ekran kaydı): çıktıda yine sessiz AAC iz olmalı (Instagram ses izi bekler) — Task 1 testi.
- Zaten dikey ya da tuhaf boyutlu (ör. 721×405, tek sayı) girdi: hata vermeden 1080×1920 — Task 1 testi.
- `--text` içinde `:`, `'`, `%`, `\` karakterleri: drawtext kırılmamalı — Task 2 testi (yazı `textfile` ile verilir, kaçış gerekmez).
- Boşluk/kesme işareti içeren dosya yolu, özellikle `subtitles` filtresinde — Task 4 testi.
- Telefon videosunda dönüş bilgisi (rotate metadata): `ffmpeg` otomatik döndürür; varsayılanı bozma (`-noautorotate` kullanma) — Task 1'de kod yorumu, ayrı test yok.

---

### Task 1: Çekirdek dönüşüm ve doldurma modları

**Files:**
- Create: `skills/reels/reels.py`
- Test: `skills/reels/tests/test_reels.py`, `skills/reels/tests/helpers.py`

**Interfaces:**
- Produces:
  - `build_video_filter(fill: str, color: str = "black") -> str` — `fill` ∈ `{"blur","crop","color"}`; çıktı etiketi `[v]`.
  - `build_ffmpeg_cmd(src: str, out: str, vfilter: str, has_audio: bool) -> list[str]`
  - `probe(path: str) -> dict` — `{"width","height","has_audio","fps","duration"}` (`ffprobe -of json`).
  - `convert(src: str, out: str, fill="blur", color="black", text=None, subtitles=None) -> None`
  - `main(argv: list[str] | None = None) -> int`
  - helpers: `make_video(path, w, h, seconds=2, audio=True)` (`testsrc2` + `sine`).

- [ ] **Step 1: Testleri yaz** — `test_fill_modes_output_spec` (blur/crop/color × girdi 1920×1080, 1080×1920, 721×405): `probe(out)` → `width==1080`, `height==1920`, codec `h264`, profil `High`, `pix_fmt=="yuv420p"`, `r_frame_rate=="30/1"`, ses `aac`. `test_no_audio_input_gets_silent_track`: `make_video(..., audio=False)` → çıktıda `has_audio is True`. `test_unknown_fill_rejected`: `build_video_filter("x")` → `ValueError`. `test_missing_input_exit_code`: `main(["yok.mp4"])` → `2`.
- [ ] **Step 2: Çalıştır, FAIL gör** — `python3 -m unittest discover -s skills/reels/tests -v` → `ModuleNotFoundError: reels`.
- [ ] **Step 3: Uygula.** Filtreler:
  - blur: `split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:2[bg];[b]scale=1080:1920:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30,format=yuv420p[v]`
  - crop: `scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30,format=yuv420p[v]`
  - color: `scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=<color>,setsar=1,fps=30,format=yuv420p[v]`
  - Ses yoksa `-f lavfi -i anullsrc=r=48000:cl=stereo` + `-shortest`. `scale` sonrası tek sayı oluşmasın: `force_divisible_by=2`.
  - CLI: `reels.py INPUT [--out] [--fill] [--color] [--text] [--cut-silence] [--subtitles]`; varsayılan çıktı `<ad>_reels.mp4`. `ffmpeg` yoksa mesaj + `3`.
- [ ] **Step 4: Çalıştır, PASS gör.**
- [ ] **Step 5: Commit** — `git commit -m "Reels skill: çekirdek dönüşüm ve doldurma modları"`

### Task 2: Üst yazı (`--text`)

**Files:** Modify `skills/reels/reels.py`; Test `skills/reels/tests/test_reels.py`

**Interfaces:**
- Produces: `build_text_filter(textfile: str) -> str` — zincire `[v]` → `[v]` olarak eklenir.

- [ ] **Step 1: Test** — `test_text_with_special_chars`: `convert(..., text="Saat 10:30 — %50 'indirim' \\ ok")` hatasız biter ve çıktı spec'e uyar. `test_text_filter_uses_textfile`: dönen dizgede `textfile=` var, `text=` yok.
- [ ] **Step 2: FAIL gör.**
- [ ] **Step 3: Uygula** — yazı geçici dosyaya UTF-8 yazılır; `drawtext=font=Arial:textfile=<yol>:fontsize=72:fontcolor=white:borderw=4:bordercolor=black:x=(w-tw)/2:y=220`. Geçici dosya yolu filtre için kaçışlanır (`\`, `:`, `'`).
- [ ] **Step 4: PASS gör.**
- [ ] **Step 5: Commit** — `"Reels skill: üst yazı"`

### Task 3: Sessiz yerleri kes (`--cut-silence`)

**Files:** Modify `skills/reels/reels.py`; Test aynı dosya

**Interfaces:**
- Produces: `cut_silence(src: str, workdir: str) -> str` — `auto-editor <src> --edit audio:threshold=4% --margin 0.2s -o <workdir>/cut.mp4 --no-open`; yolu döner. Araç yoksa `ToolMissing("auto-editor", "pip install auto-editor")`.

- [ ] **Step 1: Test** — `test_cut_silence_shortens`: 1 sn ton + 2 sn sessizlik + 1 sn ton üretilen videoda çıktı süresi < 3.0 sn (`auto-editor` yoksa `skipTest`). `test_tool_missing_message`: `PATH` boşken `main([..., "--cut-silence"])` → `3` ve stderr'de `pip install auto-editor`.
- [ ] **Step 2: FAIL gör.**
- [ ] **Step 3: Uygula** — `shutil.which` kontrolü; `convert` öncesi ön adım.
- [ ] **Step 4: PASS gör.**
- [ ] **Step 5: Commit** — `"Reels skill: sessiz yerleri kesme"`

### Task 4: Altyazı (`--subtitles`)

**Files:** Modify `skills/reels/reels.py`; Test aynı dosya

**Interfaces:**
- Produces:
  - `segments_to_srt(segments: list[tuple[float, float, str]]) -> str`
  - `transcribe(src: str, language: str = "tr") -> list[tuple[float, float, str]]` — `faster_whisper.WhisperModel("small", device="cpu", compute_type="int8")`; yoksa `ToolMissing("faster-whisper", "pip install faster-whisper")`.
  - `build_subtitle_filter(srt_path: str) -> str` — `subtitles=<kaçışlı yol>:force_style='FontName=Arial,FontSize=14,Outline=2,Alignment=2,MarginV=120'`

- [ ] **Step 1: Test** — `test_srt_format`: `[(0.0, 1.5, "Merhaba"), (61.25, 62.0, "dünya")]` → `"1\n00:00:00,000 --> 00:00:01,500\nMerhaba\n\n2\n00:01:01,250 --> 00:01:02,000\ndünya\n"`. `test_subtitles_path_with_spaces_and_quote`: `"tmp dir/it's.srt"` yolundaki SRT ile `convert(..., subtitles=yol)` hatasız biter.
- [ ] **Step 2: FAIL gör.**
- [ ] **Step 3: Uygula** — `--subtitles` CLI'de `transcribe` → geçici SRT → `convert(subtitles=...)`. `--language` (varsayılan `tr`).
- [ ] **Step 4: PASS gör.**
- [ ] **Step 5: Commit** — `"Reels skill: altyazı"`

### Task 5: SKILL.md ve README

**Files:** Create `skills/reels/SKILL.md`; Modify `README.md`

- [ ] **Step 1:** `SKILL.md` — frontmatter `name: reels`, `description:` ("Bir videoyu Instagram Reels / TikTok / Shorts formatına (1080×1920) çevirir; bulanık arka plan, kırpma, üst yazı, sessiz kesim, Türkçe altyazı. Tamamen yerel."). Gövde: gereksinimler, komut örnekleri, hangi istekte hangi seçenek, hata kodları (`2` girdi yok, `3` araç eksik), video dışarı gönderilmez notu, font ve model lisansı (Whisper modeli MIT).
- [ ] **Step 2:** README'ye "Ajan skill'i: Reels" bölümü (kurulum: `skills/reels` klasörünü `~/.claude/skills/` altına kopyala).
- [ ] **Step 3:** Testler + lint: `python3 -m unittest discover -s skills/reels/tests -v` ve `python3 -m py_compile skills/reels/reels.py` → hepsi geçer.
- [ ] **Step 4: Commit** — `"Reels skill: SKILL.md ve README"`
