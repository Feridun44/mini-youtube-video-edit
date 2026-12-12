#!/usr/bin/env python3
"""Bir videoyu Instagram Reels / TikTok / Shorts formatına (1080x1920) çevirir.

Tamamen yerel çalışır: video bilgisayardan çıkmaz, ücretli bir servis çağrılmaz.
Gerekli: ffmpeg ve ffprobe. Altyazı için isteğe bağlı: faster-whisper.

Örnek:
    python3 reels.py video.mp4
    python3 reels.py video.mp4 --fill crop --text "Bugünün tarifi" --out reels.mp4
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

W, H, FPS = 1080, 1920, 30
FILLS = ("blur", "crop", "color")

EXIT_OK, EXIT_ERROR, EXIT_NO_INPUT, EXIT_TOOL_MISSING = 0, 1, 2, 3


class ToolMissing(Exception):
    def __init__(self, tool, install):
        super().__init__(f"'{tool}' bulunamadı. Kurmak için: {install}")
        self.tool = tool
        self.install = install


def require(tool, install):
    if shutil.which(tool) is None:
        raise ToolMissing(tool, install)


FFMPEG_INSTALL = "macOS: brew install ffmpeg · Windows: winget install ffmpeg · Linux: sudo apt install ffmpeg"


MIN_FFMPEG = (6, 1)  # -fps_mode ve drawtext text_align için


def parse_ffmpeg_version(line):
    """'ffmpeg version 6.1.1 ...' -> (6, 1). Git derlemelerinde (N-...) None."""
    m = re.search(r"ffmpeg version n?(\d+)\.(\d+)", line)
    return (int(m.group(1)), int(m.group(2))) if m else None


def check_ffmpeg_version(line):
    ver = parse_ffmpeg_version(line)
    if ver is not None and ver < MIN_FFMPEG:
        raise ToolMissing(
            f"ffmpeg {MIN_FFMPEG[0]}.{MIN_FFMPEG[1]}+ (kurulu: {ver[0]}.{ver[1]})",
            "güncel bir ffmpeg kur: https://ffmpeg.org/download.html "
            "(Ubuntu 22.04: sudo snap install ffmpeg ya da statik derleme)")
    return ver


_ffmpeg_checked = None


def require_ffmpeg():
    """ffmpeg/ffprobe var mı ve yeterince yeni mi; sürümü döner (git derlemesinde None)."""
    global _ffmpeg_checked
    require("ffmpeg", FFMPEG_INSTALL)
    require("ffprobe", FFMPEG_INSTALL)
    if _ffmpeg_checked is None:
        first = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True,
                               check=True).stdout.splitlines()[0]
        _ffmpeg_checked = (check_ffmpeg_version(first),)
    return _ffmpeg_checked[0]


def build_video_filter(fill, color="black"):
    """Girdi [0:v], çıktı [v] olan filtre zincirini döner."""
    tail = f"setsar=1,fps={FPS},format=yuv420p"
    cover = f"scale={W}:{H}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={W}:{H}"
    contain = f"scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    if fill == "blur":
        return (f"[0:v]split[a][b];[a]{cover},boxblur=20:2[bg];[b]{contain}[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,{tail}[v]")
    if fill == "crop":
        return f"[0:v]{cover},{tail}[v]"
    if fill == "color":
        return f"[0:v]{contain},pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={color},{tail}[v]"
    raise ValueError(f"Bilinmeyen doldurma modu: {fill!r}. Seçenekler: {', '.join(FILLS)}")


def ff_escape(value):
    """Bir değeri filtergraph içinde güvenle kullanılacak şekilde kaçışlar.

    İki seviye: önce filtre seçeneği (\\ ' :), sonra filtergraph (\\ ' [ ] , ;).
    """
    s = str(value)
    for ch in ("\\", "'", ":"):
        s = s.replace(ch, "\\" + ch)
    for ch in ("\\", "'", "[", "]", ",", ";"):
        s = s.replace(ch, "\\" + ch)
    return s


def wrap_text(text, width=22):
    lines = []
    for para in text.splitlines() or [""]:
        line = ""
        for word in para.split():
            if line and len(line) + 1 + len(word) > width:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}" if line else word
        lines.append(line)
    return "\n".join(lines)


def build_text_filter(textfile):
    """Üst yazı aşaması (etiketsiz). Yazı dosyadan okunur; kaçış derdi olmaz."""
    return (f"drawtext=font=Arial:expansion=none:textfile={ff_escape(textfile)}:fontsize=72:"
            "fontcolor=white:borderw=5:bordercolor=black:line_spacing=12:"
            "text_align=center:x=(w-tw)/2:y=220")


def append_stage(graph, stage):
    """Sonu [v] ile biten zincire bir aşama ekler; sonuç yine [v] ile biter."""
    n = graph.count(";[s")
    label = f"[s{n}]"
    assert graph.endswith("[v]")
    return graph[:-3] + label + ";" + label + stage + "[v]"


def probe(path):
    require_ffmpeg()
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise ValueError(f"Videoda görüntü izi yok: {path}")
    return {
        "width": video["width"],
        "height": video["height"],
        "has_audio": any(s["codec_type"] == "audio" for s in info["streams"]),
        "fps": video.get("r_frame_rate"),
        "duration": float(info["format"].get("duration", 0) or 0),
    }


def build_ffmpeg_cmd(src, out, vfilter, has_audio):
    # Telefon videolarındaki dönüş bilgisini ffmpeg kendiliğinden uygular;
    # -noautorotate eklenmemeli.
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src)]
    if not has_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-filter_complex", vfilter, "-map", "[v]", "-map", "0:a:0" if has_audio else "1:a:0"]
    cmd += ["-c:v", "libx264", "-profile:v", "high", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-fps_mode", "cfr",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart"]
    if not has_audio:
        cmd.append("-shortest")
    cmd.append(str(out))
    return cmd


def detect_silences(src, noise="-35dB", min_dur=0.5):
    """ffmpeg silencedetect ile sessiz aralıkları [(başlangıç, bitiş), ...] döner."""
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(src),
         "-af", f"silencedetect=noise={noise}:d={min_dur}", "-f", "null", "-"],
        capture_output=True, text=True, check=True)
    silences, start = [], None
    for line in res.stderr.splitlines():
        if "silence_start:" in line:
            start = float(line.split("silence_start:")[1].split()[0])
        elif "silence_end:" in line and start is not None:
            end = float(line.split("silence_end:")[1].split()[0])
            silences.append((max(0.0, start), end))
            start = None
    if start is not None:
        silences.append((max(0.0, start), probe(src)["duration"]))
    return silences


def keep_segments(silences, duration, margin=0.2):
    """Sessiz aralıkların dışında kalan (konuşulan) parçaları, kenar payıyla döner."""
    speech, cursor = [], 0.0
    for s, e in sorted(silences):
        if s > cursor:
            speech.append((cursor, s))
        cursor = max(cursor, e)
    if cursor < duration:
        speech.append((cursor, duration))
    if not speech:
        return [(0.0, duration)]
    merged = []
    for s, e in speech:
        s, e = max(0.0, s - margin), min(duration, e + margin)
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return [(round(s, 3), round(e, 3)) for s, e in merged]


def cut_silence(src, workdir):
    """Sessiz yerleri çıkarılmış ara dosyanın yolunu döner (sessizlik yoksa src)."""
    require_ffmpeg()
    info = probe(src)
    if not info["has_audio"]:
        return src
    segments = keep_segments(detect_silences(src), info["duration"])
    if segments == [(0.0, round(info["duration"], 3))]:
        return src
    out = os.path.join(workdir, "sessiz_kesilmis.mp4")
    subprocess.run(build_cut_cmd(src, out, segments, workdir), check=True)
    return out


def build_cut_cmd(src, out, segments, workdir):
    """Kesim komutu. Filtre grafiği dosyaya yazılır: uzun videolarda (yüzlerce parça)
    komut satırı Windows sınırını (32767 karakter) aşmasın diye."""
    parts, labels = [], []
    for i, (s, e) in enumerate(segments):
        parts.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a{i}]")
        labels.append(f"[v{i}][a{i}]")
    graph = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(segments)}:v=1:a=1[v][a]"
    script = os.path.join(workdir, "kesim_grafigi.txt")
    Path(script).write_text(graph, encoding="utf-8")
    ver = _ffmpeg_checked[0] if _ffmpeg_checked else None
    # ffmpeg 7+ '-/seçenek dosya' sözdizimini kullanır; 6.x'te -filter_complex_script.
    graph_args = (["-filter_complex_script", script] if ver is not None and ver < (7, 0)
                  else ["-/filter_complex", script])
    return (["ffmpeg", "-v", "error", "-y", "-i", str(src)] + graph_args +
            ["-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(out)])


WHISPER_INSTALL = "pip install faster-whisper (ya da faster-whisper kurulu bir Python ile çalıştır)"


def _ts(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def segments_to_srt(segments):
    blocks = [f"{i}\n{_ts(s)} --> {_ts(e)}\n{t.strip()}\n"
              for i, (s, e, t) in enumerate(segments, 1)]
    return "\n".join(blocks)


def transcribe(src, language="tr", model="small"):
    """faster-whisper ile yerelde konuşmayı yazıya döker: [(başlangıç, bitiş, metin), ...]."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise ToolMissing("faster-whisper", WHISPER_INSTALL) from None
    whisper = WhisperModel(model, device="cpu", compute_type="int8")
    segments, _ = whisper.transcribe(str(src), language=language, vad_filter=True)
    return [(seg.start, seg.end, seg.text) for seg in segments]


def build_subtitle_filter(srt_path):
    """Altyazı aşaması (etiketsiz). Alt kısımda, Reels arayüzünün üstünde durur."""
    style = "FontName=Arial,FontSize=12,Outline=2,Shadow=0,Alignment=2,MarginV=40"
    return f"subtitles=filename={ff_escape(srt_path)}:force_style={ff_escape(style)}"


def convert(src, out, fill="blur", color="black", text=None, subtitles=None):
    require_ffmpeg()
    info = probe(src)
    vfilter = build_video_filter(fill, color)
    with tempfile.TemporaryDirectory(prefix="reels_") as work:
        if text:
            textfile = os.path.join(work, "yazi.txt")
            Path(textfile).write_text(wrap_text(text), encoding="utf-8")
            vfilter = append_stage(vfilter, build_text_filter(textfile))
        if subtitles:
            # Kullanıcının yolunda tuhaf karakterler olabilir; güvenli bir kopyayla çalış.
            srt = os.path.join(work, "altyazi.srt")
            shutil.copyfile(subtitles, srt)
            vfilter = append_stage(vfilter, build_subtitle_filter(srt))
        subprocess.run(build_ffmpeg_cmd(src, out, vfilter, info["has_audio"]), check=True)


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="reels.py",
        description="Videoyu Instagram Reels / TikTok / Shorts formatına (1080x1920, 30 fps, H.264 + AAC) çevirir.")
    p.add_argument("input", help="girdi video dosyası")
    p.add_argument("--out", help="çıktı dosyası (varsayılan: <ad>_reels.mp4)")
    p.add_argument("--fill", choices=FILLS, default="blur",
                   help="boşluk doldurma: blur (bulanık arka plan), crop (kırp), color (düz renk)")
    p.add_argument("--color", default="black", help="--fill color için renk (ör. black, white, #1a1a1a)")
    p.add_argument("--text", help="videonun üstüne yazılacak başlık")
    p.add_argument("--cut-silence", action="store_true",
                   help="konuşma videolarında uzun sessiz yerleri keser")
    p.add_argument("--subtitles", action="store_true",
                   help="konuşmayı yazıya döküp altyazı olarak gömer (faster-whisper gerekir)")
    p.add_argument("--language", default="tr", help="altyazı dili (varsayılan: tr)")
    p.add_argument("--model", default="small", help="Whisper modeli: tiny, base, small, medium, large-v3")
    p.add_argument("--srt", help="hazır bir SRT dosyasını göm (yazıya dökme yapılmaz)")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    src = Path(args.input)
    if not src.is_file():
        print(f"Hata: girdi dosyası yok: {src}", file=sys.stderr)
        return EXIT_NO_INPUT
    if args.srt and not Path(args.srt).is_file():
        print(f"Hata: SRT dosyası yok: {args.srt}", file=sys.stderr)
        return EXIT_NO_INPUT
    out = Path(args.out) if args.out else src.with_name(f"{src.stem}_reels.mp4")
    if args.srt and args.cut_silence:
        print("Hata: --srt ile --cut-silence birlikte kullanılamaz: SRT orijinal videonun "
              "zamanlarına göre, kesimden sonra altyazılar kayar. --subtitles kullan.",
              file=sys.stderr)
        return EXIT_ERROR
    if out.resolve() == src.resolve():
        print("Hata: çıktı dosyası girdiyle aynı olamaz", file=sys.stderr)
        return EXIT_ERROR
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="reels_") as work:
            current = str(src)
            if args.cut_silence:
                current = cut_silence(current, work)
            srt = args.srt
            if args.subtitles and not srt:
                srt = os.path.join(work, "altyazi.srt")
                segs = transcribe(current, language=args.language, model=args.model)
                Path(srt).write_text(segments_to_srt(segs), encoding="utf-8")
                # Altyazıyı videonun yanına da kaydet; kullanıcı düzeltmek isteyebilir.
                shutil.copyfile(srt, out.with_suffix(".srt"))
            convert(current, str(out), fill=args.fill, color=args.color, text=args.text,
                    subtitles=srt)
    except ToolMissing as e:
        print(f"Hata: {e}", file=sys.stderr)
        return EXIT_TOOL_MISSING
    except (subprocess.CalledProcessError, ValueError, OSError) as e:
        print(f"Hata: dönüştürme başarısız: {e}", file=sys.stderr)
        return EXIT_ERROR
    print(out)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
