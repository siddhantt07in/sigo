import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from sigo import review


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
class MediaIntegrationTests(unittest.TestCase):
    def check_fixture(self, with_audio):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'fixture.mp4'
            cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=black:s=64x64:r=10']
            if with_audio:
                cmd += ['-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000']
            cmd += ['-t', '1', '-c:v', 'libx264', '-pix_fmt', 'yuv420p']
            if with_audio:
                cmd += ['-c:a', 'aac']
            subprocess.run(cmd + [str(target)], check=True, timeout=30)
            report = review(target)
            self.assertTrue(report['decode_ok'])
            self.assertAlmostEqual(float(report['format']['duration']), 1, places=1)
            if with_audio:
                self.assertIsInstance(report['audio_levels']['integrated_lufs'], float)
                self.assertIsInstance(report['audio_levels']['peak_dbfs'], float)
            else:
                self.assertIsNone(report['audio_levels'])

    def test_video_and_audio(self):
        self.check_fixture(True)

    def test_video_only(self):
        self.check_fixture(False)
