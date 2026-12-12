import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import reels  # noqa: E402
from helpers import make_video, streams  # noqa: E402


class Tmp(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def assert_reels_spec(self, path):
        info = streams(path)
        v = [s for s in info["streams"] if s["codec_type"] == "video"][0]
        a = [s for s in info["streams"] if s["codec_type"] == "audio"]
        self.assertEqual((v["width"], v["height"]), (1080, 1920))
        self.assertEqual(v["codec_name"], "h264")
        self.assertEqual(v["profile"], "High")
        self.assertEqual(v["pix_fmt"], "yuv420p")
        self.assertEqual(v["r_frame_rate"], "30/1")
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]["codec_name"], "aac")


class TestCore(Tmp):
    def test_fill_modes_output_spec(self):
        for w, h in [(1920, 1080), (1080, 1920), (721, 405)]:
            src = make_video(self.tmp / f"in_{w}x{h}.mp4", w, h)
            for fill in ["blur", "crop", "color"]:
                with self.subTest(size=(w, h), fill=fill):
                    out = self.tmp / f"out_{w}x{h}_{fill}.mp4"
                    reels.convert(src, str(out), fill=fill)
                    self.assert_reels_spec(out)

    def test_no_audio_input_gets_silent_track(self):
        src = make_video(self.tmp / "mute.mp4", 640, 360, audio=False)
        out = self.tmp / "out.mp4"
        reels.convert(src, str(out))
        self.assertTrue(reels.probe(str(out))["has_audio"])
        self.assert_reels_spec(out)

    def test_unknown_fill_rejected(self):
        with self.assertRaises(ValueError):
            reels.build_video_filter("x")

    def test_missing_input_exit_code(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(reels.main([str(self.tmp / "yok.mp4")]), 2)

    def test_default_output_name(self):
        src = make_video(self.tmp / "klip.mp4", 640, 360, seconds=1)
        self.assertEqual(reels.main([src]), 0)
        self.assertTrue((self.tmp / "klip_reels.mp4").exists())


class TestText(Tmp):
    def test_text_with_special_chars(self):
        src = make_video(self.tmp / "in.mp4", 1280, 720, seconds=1)
        out = self.tmp / "out.mp4"
        reels.convert(src, str(out), text="Saat 10:30 — %50 'indirim' \\ ok")
        self.assert_reels_spec(out)

    def test_text_filter_uses_textfile(self):
        f = reels.build_text_filter("/tmp/a b/it's:x.txt")
        self.assertIn("textfile=", f)
        self.assertNotIn(":text=", f)

    def test_cli_text_option(self):
        src = make_video(self.tmp / "in.mp4", 640, 360, seconds=1)
        out = self.tmp / "out.mp4"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(reels.main([src, "--text", "Merhaba", "--out", str(out)]), 0)
        self.assert_reels_spec(out)


class TestCutSilence(Tmp):
    def test_keep_segments(self):
        self.assertEqual(
            reels.keep_segments([(1.0, 3.0)], duration=4.0, margin=0.2),
            [(0.0, 1.2), (2.8, 4.0)])

    def test_keep_segments_silence_at_edges(self):
        self.assertEqual(
            reels.keep_segments([(0.0, 1.0), (3.0, 4.0)], duration=4.0, margin=0.2),
            [(0.8, 3.2)])

    def test_keep_segments_all_silent_keeps_everything(self):
        self.assertEqual(reels.keep_segments([(0.0, 4.0)], duration=4.0), [(0.0, 4.0)])

    def test_cut_silence_shortens(self):
        from helpers import make_tone_gap_tone
        src = make_tone_gap_tone(self.tmp / "gap.mp4")
        out = reels.cut_silence(src, str(self.tmp))
        self.assertLess(reels.probe(out)["duration"], 3.0)
        self.assertGreater(reels.probe(out)["duration"], 1.8)

    def test_cut_silence_no_audio_returns_src(self):
        src = make_video(self.tmp / "mute.mp4", 640, 360, audio=False)
        self.assertEqual(reels.cut_silence(src, str(self.tmp)), src)

    def test_cli_cut_silence(self):
        from helpers import make_tone_gap_tone
        src = make_tone_gap_tone(self.tmp / "gap.mp4")
        out = self.tmp / "out.mp4"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(reels.main([src, "--cut-silence", "--out", str(out)]), 0)
        self.assert_reels_spec(out)
        self.assertLess(reels.probe(str(out))["duration"], 3.0)


class TestSubtitles(Tmp):
    def test_srt_format(self):
        self.assertEqual(
            reels.segments_to_srt([(0.0, 1.5, "Merhaba"), (61.25, 62.0, "dünya")]),
            "1\n00:00:00,000 --> 00:00:01,500\nMerhaba\n\n"
            "2\n00:01:01,250 --> 00:01:02,000\ndünya\n")

    def test_subtitles_path_with_spaces_and_quote(self):
        d = self.tmp / "tmp dir"
        d.mkdir()
        srt = d / "it's [1], a;b.srt"
        srt.write_text(reels.segments_to_srt([(0.0, 1.0, "Selam: 'test'")]), encoding="utf-8")
        src = make_video(self.tmp / "in.mp4", 640, 360, seconds=1)
        out = self.tmp / "out.mp4"
        reels.convert(src, str(out), subtitles=str(srt))
        self.assert_reels_spec(out)

    def test_subtitles_missing_tool_exit_code(self):
        try:
            import faster_whisper  # noqa: F401
            self.skipTest("faster-whisper kurulu")
        except ImportError:
            pass
        src = make_video(self.tmp / "in.mp4", 640, 360, seconds=1)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(reels.main([src, "--subtitles"]), 3)
        self.assertIn("pip install faster-whisper", err.getvalue())

    def test_missing_srt_exit_code(self):
        src = make_video(self.tmp / "in.mp4", 640, 360, seconds=1)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(reels.main([src, "--srt", str(self.tmp / "yok.srt")]), 2)

    def test_transcribe_returns_segments(self):
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            self.skipTest("faster-whisper kurulu değil")
        src = make_video(self.tmp / "in.mp4", 640, 360, seconds=2)
        segs = reels.transcribe(src, language="tr")
        self.assertIsInstance(segs, list)
        for s, e, t in segs:
            self.assertLessEqual(s, e)
            self.assertIsInstance(t, str)


class TestReviewFixes(Tmp):
    def test_ffmpeg_version_parse(self):
        self.assertEqual(reels.parse_ffmpeg_version("ffmpeg version 4.4.2-0ubuntu0.22.04.1 Copyright"), (4, 4))
        self.assertEqual(reels.parse_ffmpeg_version("ffmpeg version 9.0.2 Copyright (c)"), (9, 0))
        self.assertEqual(reels.parse_ffmpeg_version("ffmpeg version n7.1-3-gabc Copyright"), (7, 1))
        # git derlemeleri (N-12345-g...) güncel kabul edilir
        self.assertIsNone(reels.parse_ffmpeg_version("ffmpeg version N-118000-g1234abcd Copyright"))

    def test_old_ffmpeg_rejected(self):
        with self.assertRaises(reels.ToolMissing) as cm:
            reels.check_ffmpeg_version("ffmpeg version 4.4.2-0ubuntu0.22.04.1 Copyright")
        self.assertIn("6.1", str(cm.exception))
        reels.check_ffmpeg_version("ffmpeg version 6.1.1 Copyright")
        reels.check_ffmpeg_version("ffmpeg version N-118000-g1234abcd Copyright")

    def test_cut_cmd_length_bounded(self):
        segs = [(i * 2.0, i * 2.0 + 1.0) for i in range(500)]
        cmd = reels.build_cut_cmd("in.mp4", "out.mp4", segs, str(self.tmp))
        self.assertLess(len(" ".join(cmd)), 2000)

    def test_output_dir_created(self):
        src = make_video(self.tmp / "in.mp4", 640, 360, seconds=1)
        out = self.tmp / "yeni" / "alt" / "x.mp4"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(reels.main([src, "--out", str(out)]), 0)
        self.assertTrue(out.exists())

    def test_srt_with_cut_silence_rejected(self):
        src = make_video(self.tmp / "in.mp4", 640, 360, seconds=1)
        srt = self.tmp / "a.srt"
        srt.write_text(reels.segments_to_srt([(0.0, 1.0, "a")]), encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(reels.main([src, "--srt", str(srt), "--cut-silence"]), 1)
        self.assertIn("--cut-silence", err.getvalue())


if __name__ == "__main__":
    unittest.main()
