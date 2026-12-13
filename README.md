# SIGO

**Precision in every frame.**

SIGO is a small, local command-line toolkit for technical video validation. No account, API key or paid cloud service is required.

## Features

- Inspect video stream metadata and duration using ffprobe.
- Check video and audio decoding with FFmpeg.
- Measure integrated audio loudness (LUFS) and peak level (dBFS) for the first audio stream.
- Return a JSON report.

## Requirements and installation

Python 3.10+ and FFmpeg/ffprobe on PATH. FFmpeg is installed separately, not bundled.

```sh
git clone https://github.com/siddhantt07in/sigo.git
cd sigo
python -m pip install .
sigo path/to/video.mp4
```

Alternatively, run `python sigo.py path/to/video.mp4` directly. Install from this repository; no PyPI publication is claimed.

## Tests

```sh
python -m unittest discover -v
```

Eight unit tests and two integration tests passed locally on Linux on December 13, 2026. Integration tests use small temporary synthetic fixtures and require H.264 and AAC encoders. Windows and macOS have not yet been qualified.

## Limitations

Technical checks do not measure visual quality, editing, lip sync or subjective sound quality. Long files may exceed the decode timeout. Process trusted local media with a maintained FFmpeg build. Do not run as administrator or as a public upload service.

## Contributions

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Feedback and reproducible bug reports are welcome.

## License

MIT — see [LICENSE](LICENSE).

Version: 0.1.0 (initial public source). No community adoption or external contribution metrics are claimed.
