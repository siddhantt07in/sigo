"""Regression tests for delivery duration and processing budgets."""
import argparse
import contextlib
import io
import unittest
from unittest.mock import patch

import sigo


class DurationChecks(unittest.TestCase):
    def report(self, duration):
        return {"streams": [{"codec_type": "video"}], "format": {"duration": duration}}

    def test_inclusive_bounds(self):
        result = sigo.check_requirements(self.report("30.0"), min_duration=30, max_duration=30)
        self.assertEqual(result, {"passed": True, "checks": {"min_duration": True, "max_duration": True}})

    def test_outside_bounds(self):
        self.assertFalse(sigo.check_requirements(self.report("29.99"), min_duration=30)["passed"])
        self.assertFalse(sigo.check_requirements(self.report("45.01"), max_duration=45)["passed"])

    def test_bad_duration_fails_closed(self):
        for duration in (None, "N/A", "nan", "inf", "-1"):
            with self.subTest(duration=duration):
                self.assertFalse(sigo.check_requirements(self.report(duration), max_duration=45)["passed"])

    def test_no_duration_check_without_bounds(self):
        self.assertEqual(sigo.check_requirements(self.report(None)), {"passed": True, "checks": {}})

    def test_positive_seconds(self):
        self.assertEqual(sigo.positive_seconds("0.5"), 0.5)
        for value in ("0", "-1", "nan", "inf", "bad"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                sigo.positive_seconds(value)

    def test_timeouts_are_not_delivery_requirements(self):
        args = ["sigo", "video.mp4", "--probe-timeout", "60", "--decode-timeout", "600"]
        with patch("sys.argv", args), patch("sigo.review", return_value=self.report("35")) as review:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(sigo.main(), 0)
            review.assert_called_once_with("video.mp4", probe_timeout=60, decode_timeout=600)
            self.assertNotIn('"requirements"', output.getvalue())

    def test_invalid_interval_rejected_before_review(self):
        args = ["sigo", "video.mp4", "--min-duration", "45", "--max-duration", "30"]
        with patch("sys.argv", args), patch("sigo.review") as review:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                sigo.main()
            self.assertEqual(error.exception.code, 2)
            review.assert_not_called()


if __name__ == "__main__":
    unittest.main()
