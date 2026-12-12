---
name: reels
description: Convert any video into a vertical Instagram Reels / TikTok / YouTube Shorts video (1080x1920, 30 fps, H.264 + AAC) that uploads cleanly. Options - blurred background, crop or solid colour fill; a title on top; cut silent pauses; auto subtitles (Turkish by default, any Whisper language). Runs 100% locally, no paid API. Use for "make this a Reel", "convert to 9:16", "Shorts'a çevir", "Reels yap", "dikey video yap", "altyazı ekle ve Reels yap".
---

# Reels

Turns one video file into a ready-to-post vertical video with `reels.py` (next to this file). Everything runs on the user's machine: the video is never uploaded and no paid service is called.

## Requirements

- Python 3.9+
- `ffmpeg` 6.1 or newer (with `ffprobe`) on `PATH`
  - macOS: `brew install ffmpeg` · Windows: `winget install ffmpeg` · Linux: `sudo apt install ffmpeg`
- Only for `--subtitles`: `pip install faster-whisper`. The first run downloads the Whisper model once (free, `small` is about 460 MB) and then works offline.

## How to run

Use the script's absolute path. Output defaults to `<name>_reels.mp4` next to the input.

```bash
python3 <skill-dir>/reels.py "input.mp4"
python3 <skill-dir>/reels.py "input.mp4" --fill crop --out "reel.mp4"
python3 <skill-dir>/reels.py "talk.mp4" --cut-silence --subtitles --text "3 tips for better sleep"
```

If `faster-whisper` is installed in a separate environment, run the script with that environment's Python (for example `~/tools/whisper-venv/bin/python reels.py ...`).

## Choosing options from the request

| The user says | Use |
|---|---|
| nothing special | defaults (`--fill blur`) |
| "fill the screen", "no bars", "zoom in" | `--fill crop` (cuts the sides of a landscape video) |
| "black/white background", "plain background" | `--fill color --color black` (or `white`, `#1a1a1a`) |
| a title, hook or caption on top | `--text "..."` |
| "remove pauses", "jump cut", "tighten it" | `--cut-silence` |
| "add subtitles/captions" | `--subtitles` (add `--language en` etc. if not Turkish) |
| they already have an `.srt` | `--srt file.srt` |
| better subtitle accuracy, slower | `--model medium` or `--model large-v3` |

With `--subtitles` the generated `.srt` is also saved next to the output, so the user can fix a word and re-run with `--srt`. `--srt` cannot be combined with `--cut-silence` (subtitle times would no longer match the cut video); to fix subtitles on a cut video, re-run on the `_reels.mp4` output or use `--subtitles` again.

## Output

1080x1920, H.264 High, `yuv420p`, constant 30 fps, AAC 48 kHz stereo, `+faststart`. A video without sound gets a silent audio track, because Instagram expects one.

## Exit codes

- `0` done; the output path is printed
- `1` conversion failed (ffmpeg error, output path equals input, or `--srt` with `--cut-silence`)
- `2` input video or `--srt` file not found
- `3` a required tool is missing or ffmpeg is older than 6.1; the message says how to install it

Tell the user the output path when it succeeds. On exit code `3`, show the install command and ask before installing anything.

## Licences

- Text and subtitles use the system font Arial (not bundled). If it is missing, the system picks a fallback font.
- faster-whisper and the Whisper models are MIT licensed. ffmpeg is LGPL/GPL and installed by the user.
- This skill is MIT licensed, part of [mini-youtube-video-edit](https://github.com/Feridun44/mini-youtube-video-edit).
