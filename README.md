# SIGO — Open-Source Video Production Framework

**Precision in every frame.**

SIGO creates, edits and validates video locally. Use `sigo` to inspect existing files and `sigo-produce` to render a timeline or run a sequence of production steps. The MIT core has no required Python dependencies. No account, API key or paid cloud service is required.

## Produce a first cut

With FFmpeg and ffprobe on PATH, run these commands from the framework checkout in a directory without the example outputs.

```sh
python -m sigo_production examples/cut.json
python sigo.py build/cut.mp4 --width 640 --fps 24
```

This creates two backgrounds, trims and joins 54 frames and writes `build/review.json`. See the [production guide](PRODUCTION.md) for the job format, optional tools, licensing, plugin API and a six-second animated example with narration and subtitles.

## Features

- Inspect video stream metadata and duration using ffprobe.
- Check video and audio decoding with FFmpeg.
- Measure integrated audio loudness (LUFS) and peak level (dBFS) for the first audio stream.
- Return a JSON report.
- Optionally enforce width, height, average frame rate and audio presence for automated export checks.

## Requirements and installation

Python 3.10+ and FFmpeg/ffprobe on PATH with the ebur128 true-peak filter and empty_output_stream abort option (tested with FFmpeg 7.1.5). FFmpeg is installed separately, not bundled.

```sh
git clone https://github.com/siddhantt07in/sigo.git
cd sigo
python -m pip install .
sigo path/to/video.mp4
```

Alternatively, run `python sigo.py path/to/video.mp4` directly. Install from this repository; no PyPI publication is claimed.

## Validate export requirements

```sh
sigo path/to/video.mp4 --width 1080 --height 1920 --fps 30 --require-audio
```

Only supplied requirements are checked. Fractional rates such as `30000/1001` are accepted. The JSON report includes individual results under `requirements` when options are supplied. Exit codes: 0 for success, 1 for unmet requirements, 2 for input or processing errors. Frame rate refers to ffprobe's average frame rate, not constant-frame-rate verification.

### Delivery checks

Example for a stereo export with a target of −23 LUFS ±0.5 LU and a −1 dBTP ceiling. Adjust these limits to the delivery contract.

```sh
sigo export.mp4 --video-codec h264 --pixel-format yuv420p --fps 30000/1001 \
  --audio-codec aac --sample-rate 48000 --channels 2 \
  --min-lufs -23.5 --max-lufs -22.5 --max-true-peak -1
```

- Use exact ffprobe names. Inspect `streams` for pixel format, color primaries, transfer function, color space, channel layout and sample rate when available. Dimensions use stored pixels before rotation.
- Checks select the first video excluding attached pictures and the first audio track in stream order. All mapped video and audio tracks are decoded. Audio-only files with album art are rejected.
- Audio constraints require audio. Numeric bounds include their endpoints and use FFmpeg's rounded summary. The existing `audio_levels.peak_dbfs` key holds the true peak. Missing or nonfinite readings (including a silent peak) appear as `null` and fail the affected check. Very short or silent tracks may return FFmpeg's loudness floor.
- For example, a mono file checked with `--channels 2` returns status 1 and includes `"requirements": {"passed": false, "checks": {"channels": false}}`. Without checks, the report omits `requirements`. Processing errors go to stderr.
- The probe defaults to a 30-second timeout. Decoding and loudness analysis share a single pass with a 120-second default timeout. Override these limits with `--probe-timeout` and `--decode-timeout` (positive finite seconds). A successful decode cannot establish that an export contains every intended frame.

### Duration and longer exports

```sh
sigo short.mp4 --min-duration 30 --max-duration 45 --decode-timeout 600
```

Duration limits are inclusive and use ffprobe's container duration in seconds, not a decoded frame count. Missing or invalid duration fails a requested duration check. The timeout options control processing only and do not add delivery requirements.

See [development notes](DEVELOPMENT.md) for comparisons, upstream opportunities and a reproducible criticality snapshot.

## Tests

```sh
python -m unittest discover -v
```

Integration tests use small temporary synthetic fixtures and require H.264, MJPEG and AAC encoders. Core tests run on Linux, Windows and macOS in the manual workflow. Optional production checks have separate requirements in the production guide.

## Limitations

Technical checks do not measure visual quality, editing, lip sync or subjective sound quality. Long files may exceed the decode timeout. Process trusted local media with a maintained FFmpeg build. Do not run as administrator or as a public upload service.

## Vertical short delivery

Use the [vertical delivery workflow](examples/vertical-delivery.md) to check an example 1080 × 1920 H.264/AAC delivery contract. The associated end-to-end test exercises compliant and rejected synthetic exports. These checks do not establish external adoption or subjective quality.

## Contributions

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Feedback and reproducible bug reports are welcome.

## License

MIT — see [LICENSE](LICENSE).

Package version 0.3.1. No community adoption or external contribution metrics are claimed.
