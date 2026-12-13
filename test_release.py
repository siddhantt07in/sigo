import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from sigo_production.browser import chrome_args, guarded_browser
from sigo_production import adapters, media


class ReleaseTests(unittest.TestCase):
    def test_renderer_arguments(self):
        args = chrome_args(["--no-sandbox", "--single-process", "--disable-web-security",
                            "--disable-features=IsolateOrigins", "--user-data-dir=other",
                            "--remote-debugging-port=0"], "private")
        self.assertEqual(args, ["--headless=new", "--user-data-dir=private",
                                "--remote-debugging-port=0"])

    @patch("sigo_production.browser.sys.platform", "linux")
    @patch("sigo_production.browser.subprocess.run", side_effect=subprocess.TimeoutExpired("chrome", 30))
    @patch("sigo_production.adapters.run")
    def test_no_browser_fallback(self, render, probe):
        for adapter in [adapters.hyperframes, adapters.remotion]:
            with self.assertRaisesRegex(RuntimeError, "Sandboxed"):
                adapter("test.mp4", __file__, "Title", browser=__file__)
        render.assert_not_called()
        self.assertEqual(probe.call_count, 2)

    @patch("sigo_production.browser.sys.platform", "win32")
    def test_unsupported_browser_host(self):
        with self.assertRaises(RuntimeError), guarded_browser(None):
            self.fail("Unsupported browser launcher ran")

    def test_fractional_job_rate(self):
        with tempfile.TemporaryDirectory() as tmp, patch("sigo_production.media.review") as review:
            review.return_value = {"streams": [{"codec_type": "video", "avg_frame_rate": "30000/1001"}]}
            self.assertTrue(media.inspect(Path(tmp) / "check.json", "unused", fps="30000/1001"))


@unittest.skipUnless(os.environ.get("SIGO_BROWSER_TEST") == "1", "Optional browser stack")
class BrowserIntegration(unittest.TestCase):
    def test_motion(self):
        import shutil
        import cv2
        js = Path(os.environ["SIGO_JS"])
        browser = os.environ["SIGO_BROWSER"]
        with tempfile.TemporaryDirectory(dir=js) as tmp:
            folder = Path(tmp)
            project = shutil.copytree("examples/motion", folder / "motion")
            shutil.copy(js / "node_modules/gsap/dist/gsap.min.js", project)
            entry = shutil.copy("examples/title.jsx", folder)
            adapters.hyperframes(folder / "html.mp4", project, browser=browser)
            adapters.remotion(folder / "react.mp4", entry, "Title", browser=browser)
            for name in ("html.mp4", "react.mp4"):
                video = cv2.VideoCapture(str(folder / name))
                try:
                    self.assertEqual(video.get(cv2.CAP_PROP_FRAME_COUNT), 48)
                    first = video.read()[1]
                    video.set(cv2.CAP_PROP_POS_FRAMES, 15)
                    self.assertGreater(cv2.absdiff(first, video.read()[1]).mean(), 0.1)
                finally:
                    video.release()
