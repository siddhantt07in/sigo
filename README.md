# SIGO

**Precision in every frame.**

SIGO is a small, local command-line toolkit for technical video validation. No account, API key or paid cloud service is required.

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
- The probe has a 30-second timeout. Decoding and loudness analysis share a single 120-second pass. A successful decode cannot establish that an export contains every intended frame.

See [development notes](DEVELOPMENT.md) for comparisons, upstream opportunities and a reproducible criticality snapshot.

## Tests

```sh
python -m unittest discover -v
```

Integration tests use small temporary synthetic fixtures and require H.264, MJPEG and AAC encoders. Windows and macOS have not yet been qualified.

## Limitations

Technical checks do not measure visual quality, editing, lip sync or subjective sound quality. Long files may exceed the decode timeout. Process trusted local media with a maintained FFmpeg build. Do not run as administrator or as a public upload service.

## Contributions

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Feedback and reproducible bug reports are welcome.

## License

MIT — see [LICENSE](LICENSE).

Version: 0.2.0 (public source). No community adoption or external contribution metrics are claimed.
