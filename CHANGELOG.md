# Changelog

## 0.2.0 — 2026-12-13

- Added optional export width, height, average frame rate and audio-presence requirements.
- Added structured pass/fail results and CLI exit codes (0 success, 1 requirements mismatch, 2 processing error).
- Accepted exact fractional frame rates.
- Expanded unit coverage for validation and legacy JSON output.
- Added a manual Linux, Windows and macOS test workflow; hosted results are pending.
- Retained existing media inspection and first-audio-stream loudness reporting.

This is a source version. A tagged GitHub release and PyPI publication have not been verified. Technical checks are not creative-quality certification.

## 0.1.0 — 2026-12-13

- Initial MIT-licensed public source.
- Local FFmpeg/ffprobe metadata inspection, decode checking and audio loudness reporting.
- Python CLI, JSON output and synthetic-media tests.
