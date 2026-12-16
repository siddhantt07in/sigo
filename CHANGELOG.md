# Changelog

## 0.3.1 (unreleased)

- Add optional inclusive container-duration bounds and configurable CLI processing timeouts while preserving default behavior and JSON exit codes.
- Add a reusable vertical video delivery preset and usage guide.
- Add automated regression coverage for duration validation and end-to-end preset acceptance and rejection using generated MP4 fixtures.
- Both feature branches passed the existing Linux, macOS and Windows workflows independently. Combined release qualification is pending.


## 0.3.0

- Added the separate sigo-produce CLI, plugin API, frame-based editing, optional render and analysis adapters, and local production examples.
- Require normal Chromium protections and stop when sandboxed launch fails. Guarded browser adapters support POSIX launchers on Linux and macOS only.
- Decode and measure audio in one pass. Reject cover-only audio, empty mapped outputs and malformed probe data.
- Report additional stream metadata and optionally check codec names, pixel format, channel count, sample rate, integrated loudness and true peak.
- Preserve existing JSON keys and exit codes. Add multi-track, album-art and CLI regression coverage.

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
