import argparse
import contextlib
from fractions import Fraction
import io
import json
import unittest
from unittest.mock import patch

from sigo import check_requirements, main, positive_fps, positive_int


class RequirementTests(unittest.TestCase):
    def setUp(self):
        self.report = {"streams": [{"codec_type": "video", "width": 1080,
                                    "height": 1920, "avg_frame_rate": "30000/1001"},
                                   {"codec_type": "audio"}], "decode_ok": True}

    def test_matching_requirements(self):
        result = check_requirements(self.report, width=1080, height=1920,
                                    fps=Fraction(30000, 1001), require_audio=True)
        self.assertTrue(result["passed"])
        self.assertEqual(len(result["checks"]), 4)

    def test_mismatch(self):
        self.assertEqual(check_requirements(self.report, width=720, fps=30),
                         {"passed": False, "checks": {"width": False, "fps": False}})

    def test_missing_audio(self):
        self.report["streams"].pop()
        self.assertFalse(check_requirements(self.report, require_audio=True)["passed"])

    def test_invalid_fps_metadata(self):
        self.report["streams"][0]["avg_frame_rate"] = "0/0"
        self.assertFalse(check_requirements(self.report, fps=30)["passed"])

    def test_missing_video(self):
        self.assertFalse(check_requirements({"streams": []})["passed"])

    def test_input_validation(self):
        for invalid in ("0", "-1", "bad", "1/0"):
            with self.assertRaises(argparse.ArgumentTypeError):
                positive_fps(invalid)
        with self.assertRaises(argparse.ArgumentTypeError):
            positive_int("0")

    def test_cli_legacy_output(self):
        with patch("sys.argv", ["sigo", "input.mp4"]), patch("sigo.review", return_value=self.report), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(), 0)
        self.assertEqual(json.loads(output.getvalue()), self.report)

    def test_cli_mismatch_exit(self):
        with patch("sys.argv", ["sigo", "input.mp4", "--width", "720"]), patch("sigo.review", return_value=self.report), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(), 1)
        self.assertFalse(json.loads(output.getvalue())["requirements"]["passed"])

    def test_cli_error_exit(self):
        with patch("sys.argv", ["sigo", "missing.mp4"]), patch("sigo.review", side_effect=FileNotFoundError("missing")), contextlib.redirect_stderr(io.StringIO()) as error:
            self.assertEqual(main(), 2)
        self.assertIn("missing", error.getvalue())
