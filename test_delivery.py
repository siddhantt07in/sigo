import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from sigo import check_requirements, main, review, summarize_audio


class DeliveryTests(unittest.TestCase):
    def test_bad_probe_data(self):
        for data in ({}, [], {"streams": None}, {"streams": [None]},
                     {"streams": [{"disposition": None}]}):
            with self.subTest(data=data), patch("sigo.subprocess.run") as run:
                run.return_value.stdout = json.dumps(data)
                with self.assertRaisesRegex(ValueError, "ffprobe"):
                    review(__file__)
                run.assert_called_once()

    def test_cover_art(self):
        streams = [{"codec_type": "video", "width": 100, "disposition": {"attached_pic": 1}},
                   {"codec_type": "audio"}]
        with patch("sigo.subprocess.run") as run:
            run.return_value.stdout = json.dumps({"streams": streams})
            with self.assertRaisesRegex(ValueError, "cover art"):
                review(__file__)
            run.assert_called_once()
        streams.append({"codec_type": "video", "width": 640})
        self.assertTrue(check_requirements({"streams": streams}, width=640)["passed"])

    def test_missing_audio_fails_each_constraint(self):
        result = check_requirements({"streams": [{"codec_type": "video"}]},
                                    audio_codec="aac", channels=2, sample_rate=48000,
                                    min_lufs=-25, max_lufs=-23, max_true_peak=0)
        self.assertEqual(len(result["checks"]), 6)
        self.assertFalse(any(result["checks"].values()))

    def test_inclusive_boundaries(self):
        report = {"streams": [{"codec_type": "video"}, {"codec_type": "audio"}],
                  "audio_levels": {"integrated_lufs": -23, "peak_dbfs": -1}}
        self.assertTrue(check_requirements(report, min_lufs=-23, max_lufs=-23,
                                           max_true_peak=-1)["passed"])
        self.assertFalse(check_requirements(report, max_true_peak=-2)["passed"])
        report["audio_levels"]["peak_dbfs"] = None
        self.assertFalse(check_requirements(report, max_true_peak=0)["passed"])

    def test_peak_units(self):
        self.assertEqual(summarize_audio("Summary: Peak: 0.2 dBTP")["peak_dbfs"], 0.2)

    def test_invalid_limits_before_processing(self):
        for args in (["--min-lufs", "nan"], ["--max-true-peak", "inf"],
                     ["--channels", "0"], ["--min-lufs", "-20", "--max-lufs", "-24"]):
            with self.subTest(args=args), patch("sys.argv", ["sigo", "file", *args]), \
                    patch("sigo.review") as process, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main()
                self.assertEqual(caught.exception.code, 2)
                process.assert_not_called()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class DeliveryIntegration(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "two tracks.mp4"

    def cli(self, status, *args):
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("sigo.py")),
                                 str(self.path), *args], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, status, result.stderr)
        return result

    def test_multiple_tracks(self):
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:r=10",
            "-f", "lavfi", "-i", "sine=sample_rate=48000",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-map", "0", "-map", "1", "-map", "2", "-t", "1", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-c:a", "aac", str(self.path),
        ], check=True, timeout=30)
        result = self.cli(0, "--video-codec", "h264", "--pixel-format", "yuv420p",
                          "--audio-codec", "aac", "--sample-rate", "48000", "--channels", "1",
                          "--min-lufs", "-25", "--max-lufs", "-18", "--max-true-peak", "-10")
        report = json.loads(result.stdout)
        self.assertEqual(len(report["streams"]), 3)
        self.assertEqual(len(report["requirements"]["checks"]), 8)
        mismatch = json.loads(self.cli(1, "--channels", "2", "--max-true-peak", "-30").stdout)
        self.assertEqual(mismatch["requirements"]["checks"], {"channels": False, "max_true_peak": False})

    def test_invalid_container(self):
        self.path.write_bytes(b"invalid media")
        result = self.cli(2)
        self.assertEqual(result.stdout, "")
        self.assertIn("ffprobe failed", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_music_with_cover_is_not_video(self):
        self.path = self.path.with_suffix(".m4a")
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=d=1",
            "-f", "lavfi", "-i", "color=s=64x64:d=0.1", "-map", "0", "-map", "1",
            "-c:v", "mjpeg", "-frames:v", "1", "-disposition:v", "attached_pic", str(self.path),
        ], check=True, timeout=30)
        self.assertIn("cover art", self.cli(2).stderr)
