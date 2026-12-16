"""End-to-end qualification of the published vertical delivery preset."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class VerticalDeliveryTests(unittest.TestCase):
    def test_preset_accepts_and_rejects_real_exports(self):
        repo = Path(__file__).resolve().parent
        preset = repo / "examples" / "vertical-delivery.json"
        env = dict(os.environ, PYTHONPATH=str(repo))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "export.mp4"
            report_path = root / "build" / "vertical-delivery-review.json"
            # A synthetic title-card and stereo tone, not an adoption example.
            # Calibrate using measured loudness to accommodate encoder versions.
            from sigo import review
            for size, gain, audio, expected in (
                ("1080x1920", 0, True, 0),
                ("1080x1920", 7, True, 1),
                ("720x1280", 0, False, 1),
            ):
                with self.subTest(size=size, gain=gain, audio=audio):
                    if target.exists():
                        target.unlink()
                    if report_path.exists():
                        report_path.unlink()
                    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                           "-i", f"color=c=0x101c30:s={size}:r=30"]
                    if audio:
                        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                                "-af", "pan=stereo|c0=c0|c1=c0,volume=8dB", "-c:a", "aac",
                                "-ar", "48000", "-ac", "2"]
                    cmd += ["-t", "2", "-c:v", "libx264", "-preset", "ultrafast",
                            "-threads", "2", "-pix_fmt", "yuv420p"]
                    subprocess.run(cmd + [str(target)], check=True, timeout=60)
                    if audio:
                        measured = review(target)["audio_levels"]["integrated_lufs"]
                        self.assertIsNotNone(measured)
                        adjusted = root / "adjusted.mp4"
                        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(target),
                                        "-c:v", "copy", "-af", f"volume={-14 - measured + gain}dB",
                                        "-c:a", "aac", str(adjusted)], check=True, timeout=60)
                        adjusted.replace(target)
                    result = subprocess.run([sys.executable, "-m", "sigo_production", str(preset)],
                                            env=env, cwd=root, capture_output=True, text=True, timeout=90)
                    self.assertEqual(result.returncode, expected, result.stderr)
                    report = json.loads(report_path.read_text())
                    self.assertTrue(report["decode_ok"])
                    self.assertEqual(report["requirements"]["passed"], expected == 0)
                    checks = report["requirements"]["checks"]
                    if expected == 0:
                        self.assertEqual(len(checks), 11)
                        self.assertTrue(all(checks.values()))
                    elif audio:
                        self.assertFalse(checks["max_lufs"])
                    else:
                        self.assertFalse(checks["width"])
                        self.assertFalse(checks["audio_codec"])


if __name__ == "__main__":
    unittest.main()
