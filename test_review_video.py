import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sigo import review, summarize_audio


class ReviewVideoTests(unittest.TestCase):
    def test_audio_summary_uses_final_values(self):
        log = 'I: -5.0 LUFS\nSummary:\n I: -14.2 LUFS\n Peak: -1.3 dBFS'
        self.assertEqual(summarize_audio(log), {'integrated_lufs': -14.2, 'peak_dbfs': -1.3})

    def test_missing_measurements_are_unknown(self):
        self.assertEqual(summarize_audio('Summary:\n'), {'integrated_lufs': None, 'peak_dbfs': None})

    def test_missing_input_does_not_invoke_tools(self):
        with tempfile.TemporaryDirectory() as directory, patch('sigo.subprocess.run') as run:
            with self.assertRaises(FileNotFoundError):
                review(Path(directory) / 'missing.mp4')
            run.assert_not_called()

    def test_directory_rejected_before_invoking_tools(self):
        with tempfile.TemporaryDirectory() as directory, patch("sigo.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "regular local media file"):
                review(directory)
            run.assert_not_called()

    def test_video_only_skips_audio_analysis(self):
        metadata = {'streams': [{'codec_type': 'video'}]}
        with tempfile.TemporaryDirectory() as directory, patch('sigo.subprocess.run') as run:
            target = Path(directory) / 'example.mp4'
            target.touch()
            run.side_effect = [subprocess.CompletedProcess([], 0, stdout=json.dumps(metadata)), subprocess.CompletedProcess([], 0)]
            result = review(target)
            self.assertTrue(result['decode_ok'])
            self.assertIsNone(result['audio_levels'])
            self.assertEqual(run.call_count, 2)

    def test_audio_only_rejected_before_decode(self):
        metadata = {'streams': [{'codec_type': 'audio'}]}
        with tempfile.TemporaryDirectory() as directory, patch('sigo.subprocess.run') as run:
            target = Path(directory) / 'example.mp4'
            target.touch()
            run.return_value = subprocess.CompletedProcess([], 0, stdout=json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'Expected a video stream'):
                review(target)
            self.assertEqual(run.call_count, 1)

    def test_decode_failure_propagates(self):
        metadata = {'streams': [{'codec_type': 'video'}]}
        with tempfile.TemporaryDirectory() as directory, patch('sigo.subprocess.run') as run:
            target = Path(directory) / 'example.mp4'
            target.touch()
            run.side_effect = [subprocess.CompletedProcess([], 0, stdout=json.dumps(metadata)), subprocess.CalledProcessError(1, ['ffmpeg'])]
            with self.assertRaises(subprocess.CalledProcessError):
                review(target)
            self.assertEqual(run.call_count, 2)

    def test_video_with_audio_reports_measured_levels(self):
        metadata = {'streams': [{'codec_type': 'video'}, {'codec_type': 'audio'}]}
        with tempfile.TemporaryDirectory() as directory, patch('sigo.subprocess.run') as run:
            target = Path(directory) / 'example.mp4'
            target.touch()
            run.side_effect = [subprocess.CompletedProcess([], 0, stdout=json.dumps(metadata)), subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 0, stderr='Summary:\n I: -16.0 LUFS\n Peak: -2.0 dBFS')]
            self.assertEqual(review(target)['audio_levels'], {'integrated_lufs': -16.0, 'peak_dbfs': -2.0})
            self.assertEqual(run.call_count, 3)


if __name__ == '__main__':
    unittest.main()
