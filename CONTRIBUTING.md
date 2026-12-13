# Contributing

General feature suggestions are welcome. Please report reproducible bugs with OS, Python and FFmpeg versions, expected behavior and actual output. Use synthetic or rights-cleared test fixtures, never private media or credentials. Keep proposed changes focused and follow the project's licensing requirements.

Run `python -m unittest discover -v` before submitting a change. Add a regression test for fixes and explain any changes to CLI behavior or JSON output. Install Python 3.10+ and FFmpeg/ffprobe; integration tests require H.264, MJPEG and AAC encoders.

Keep the default suite independent of optional packages. See [PRODUCTION.md](PRODUCTION.md) for the opt-in end-to-end test. Check both installed commands from outside the source tree. Keep models, assets with separate terms, rendered files and local caches out of commits.
