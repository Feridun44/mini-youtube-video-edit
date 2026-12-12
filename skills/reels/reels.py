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
    require("ffprobe", FFMPEG_INSTALL)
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


def convert(src, out, fill="blur", color="black", text=None, subtitles=None):
    require("ffmpeg", FFMPEG_INSTALL)
    info = probe(src)
    vfilter = build_video_filter(fill, color)
    with tempfile.TemporaryDirectory(prefix="reels_") as work:
        if text:
            textfile = os.path.join(work, "yazi.txt")
            Path(textfile).write_text(wrap_text(text), encoding="utf-8")
            vfilter = append_stage(vfilter, build_text_filter(textfile))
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
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    src = Path(args.input)
    if not src.is_file():
        print(f"Hata: girdi dosyası yok: {src}", file=sys.stderr)
        return EXIT_NO_INPUT
    out = Path(args.out) if args.out else src.with_name(f"{src.stem}_reels.mp4")
    try:
        convert(str(src), str(out), fill=args.fill, color=args.color, text=args.text)
    except ToolMissing as e:
        print(f"Hata: {e}", file=sys.stderr)
        return EXIT_TOOL_MISSING
    except (subprocess.CalledProcessError, ValueError) as e:
        print(f"Hata: dönüştürme başarısız: {e}", file=sys.stderr)
        return EXIT_ERROR
    print(out)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
