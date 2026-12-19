# Local production guide

## Architecture

[MLT](https://github.com/mltframework/mlt) separates producers, filters and consumers. [OpenTimelineIO](https://opentimelineio.readthedocs.io/) represents editorial decisions and media references. SIGO uses small Python functions and file boundaries so the editor, renderers and inspectors can be used separately. FFmpeg handles the timeline render directly. There is no MLT dependency. The existing `sigo` command and Python module remain standalone.

Run `sigo-produce examples/cut.json` after installing the project or `python -m sigo_production examples/cut.json` from source. Each object in the JSON array names an action, a new output and keyword options. All relative paths use the working directory. Run trusted projects only. The runner checks duplicate and existing outputs up front, stages each result beside its destination and publishes by hard link. Use a filesystem with hard links such as ext4, APFS or NTFS. A failed step leaves earlier completed files. Use fresh names on reruns. Exit 0 indicates success, 1 a failed inspection with a saved report, and 2 a processing or input error.

| Action | Output | Options |
|---|---|---|
| slate | MP4 | Required frames, optional six-digit RGB color, width, height and fps |
| edit | MP4 | clips; optional width, height, fps, narration, gain_db, music, music_gain_db, subtitles, burn_subtitles |
| script_plan | JSON | scenes, video_output; optional fps, width, height, narration, music, whisper_model, captions_output, burn_subtitles |
| auto_editor | MP4 | source, threshold (default 0.04), margin (default 0.2 seconds) |
| moviepy_overlay | MP4 | Timed image overlay using optional MoviePy |
| pyav_frame | PNG | source, zero-based frame (default 0) |
| otio | .otio | Same clips and fps as edit, picture track only |
| inspect | JSON | source and optional SIGO checks using underscores, e.g. max_true_peak |
| opencv | JSON | source and optional every (sample interval in frames, default 24) |
| scenes | JSON | source, threshold (default 27), min_scene_len (default 15); returns half-open scene ranges |
| blender | MP4 | script for a trusted scene starting at frame 1, optional playback fps |
| hyperframes | MP4 | project directory with index.html, optional fps and browser executable path |
| remotion | MP4 | entry JS/JSX file, composition ID and optional browser executable path |
| piper | WAV | model path and text |
| whisper | SRT | source, local model directory and optional language code |

Defaults are 640×360 with even dimensions and 24 integer fps for editing. Each clip has a local source, zero-based start (default 0) and positive frames. The editor converts the first picture stream to the project rate, trims and letterboxes it, then joins clips in order. For example, start 6 with frames 24 selects frames 6 through 29. Use square-pixel SDR sources. The editor discards source audio, pads or trims optional narration to picture length, optionally mixes a music bed, and embeds selectable MP4 text subtitles or burns SRT captions into the picture when requested. Burn-in requires FFmpeg with libass. Supply cues within the edit. OTIO uses absolute file URIs, so relink after moving media. It stores cuts, without embedding rendered effects or media. Review paths before sharing.

The edit engine supports straight cuts on one picture track. It supports narration plus a music bed, but does not yet provide arbitrary multitrack mixing, import OTIO or provide interactive editing. Sampled brightness and Laplacian variance describe grayscale intensity and detail. They have no universal pass threshold. Always check detected cuts, transcription and loudness before delivery. The review timeouts described in README also apply to production inspection. Renderer subprocesses time out after 30 minutes.

## Offline automatic captions

Create a planning job such as the following, substituting existing local files and a local Faster Whisper model directory. Use unused output paths.

```json
[
  {
    "action": "script_plan",
    "output": "build/plan.json",
    "options": {
      "scenes": [{"text": "Opening", "source": "footage.mp4", "frames": 240}],
      "video_output": "build/final.mp4",
      "narration": "voice.wav",
      "whisper_model": "models/whisper",
      "captions_output": "build/captions.srt",
      "burn_subtitles": true
    }
  }
]
```

Save as `caption-job.json`, then run:

```sh
python -m sigo_production caption-job.json
python -m sigo_production build/plan.json
```

The second command transcribes narration locally, then renders the edit with the resulting SRT. The planner defaults to 1080×1920 at 24 fps. Set burn_subtitles to false for selectable captions. Scene text is planning metadata, not synthesized speech. The footage must cover the requested frame ranges. Review transcription timing and text before delivery.

The automatic caption integration test passed on Windows with a local Whisper model. Core planning tests run across Windows, Linux and macOS; the full Whisper integration is not qualified across all three. macOS burn-in requires a compatible FFmpeg build and remains unqualified. The full showcase is a separate opt-in test.

## Write an adapter

Register trusted callables explicitly in Python. JSON cannot import arbitrary plugin names. Each adapter receives a temporary output Path, writes one nonempty file, and returns None for success or False to publish a failing report and stop. Raise an exception to discard that step.

```python
from sigo_production import produce

def cue(out, text):
    out.write_text(f"1\n00:00:00,000 --> 00:00:01,000\n{text}\n", encoding="utf-8")

produce([{"action": "cue", "output": "build/open.srt",
          "options": {"text": "Opening shot"}}], plugins={"cue": cue})
```

## Local compatibility and license review

The MIT license applies to SIGO. External programs, optional packages and models retain their own terms. No third-party renderer, browser, model or JS library is bundled. Check licenses again before distributing software or using a project commercially.

| Tested component | Local use and terms |
|---|---|
| [FFmpeg and ffprobe](https://ffmpeg.org/legal.html) 7.1.5 | Local binaries. LGPL or GPL by build. This GPL build includes libx264. Check codec rights separately. |
| [Blender](https://www.blender.org/about/license/) 4.3.2 | GPL, invoked as a separate program. The example uses CPU Cycles. |
| [HyperFrames](https://github.com/heygen-com/hyperframes) 0.10.41 | Apache-2.0. Node ≥22.19, local Chromium and FFmpeg. No cloud render. |
| [GSAP](https://gsap.com/community/standard-license/) 3.15.1 | Custom free standard license with restrictions including competing visual animation builders. The example runs a seekable GSAP timeline inside HyperFrames. |
| [Remotion](https://www.remotion.dev/docs/license/faq) 4.0.549 | Custom license. Free for individuals, teams up to three, nonprofits and qualifying noncommercial evaluation. Other organizations must check eligibility and omit if payment is required. Tested for evaluation only. |
| [OpenCV](https://opencv.org/license/) 5.1.0.95 and [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) 0.7.4 | Apache-2.0 and BSD-3-Clause respectively. Wheel dependencies have separate notices. |
| [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) 0.18.1 | Apache-2.0. Uses the native OTIO JSON adapter. |
| [Faster Whisper](https://github.com/SYSTRAN/faster-whisper) 1.2.1 | MIT. Local CPU int8 inference with [tiny.en](https://huggingface.co/Systran/faster-whisper-tiny.en). PyAV 19.1 rejected metadata_errors, so the tested extra selects 16.1.0. |
| [Piper](https://github.com/OHF-Voice/piper1-gpl) 1.9.1 | Separate GPL-3.0-or-later CLI. Check each voice. The [LJ Speech voice card](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/ljspeech/medium/MODEL_CARD) identifies the training dataset as public domain. |

## Reproduce the full example

Use a clean, activated Python 3.12 virtual environment. Install only the extras needed. The basic cut needs just the project and the FFmpeg tools. For the showcase, have Blender and FFmpeg on PATH, a local Chromium binary and Node (tested with 24.22.3). Use local assets and read the license table first.

```sh
python -m pip install ".[analysis,timeline,captions]" piper-tts==1.9.1
npm install --prefix .venv/js --no-audit --no-fund --ignore-scripts hyperframes@0.10.41 gsap@3.15.1 @remotion/cli@4.0.549 remotion@4.0.549 react@19.3.1 react-dom@19.3.1
export SIGO_JS="$PWD/.venv/js"
export PATH="$SIGO_JS/node_modules/.bin:$PATH"
export SIGO_BROWSER=/usr/bin/chromium
export SIGO_VOICE="$PWD/.venv/models/en_US-ljspeech-medium.onnx"
export SIGO_WHISPER="$PWD/.venv/models/tiny"
python -m examples.showcase build/demo
SIGO_FULL_TEST=1 python -m unittest discover -v
```

Before rendering, put the linked Piper voice and its adjacent .onnx.json config in the indicated folder. Place config.json, model.bin, tokenizer.json and vocabulary.txt from the linked tiny.en repository in the tiny directory. No model download occurs in the adapters. Point SIGO_BROWSER at the installed browser. The showcase copies the installed GSAP runtime into a temporary project for rendering. The output directory must be new. No payment credentials or hosted services are needed. External programs can still contact their vendors or load network assets. Use only reviewed local projects.

### Supported environments and verification

The commands above use POSIX syntax. The manual workflow runs the core suite and both installed CLI help commands on Linux, Windows and macOS. For Windows use a Python virtual environment and NTFS. The browser adapter requires a POSIX launcher and is unsupported on Windows. For macOS specify the binary inside the browser application bundle. Optional macOS renders remain unqualified.

Use a maintained Chromium or Chrome binary with normal sandbox settings. The launcher first requests a blank document, uses temporary profiles, forwards a small allowlist of renderer arguments and forces HyperFrames sandbox enforcement. No fallback to a less protected browser is allowed. Restricted containers where Chrome cannot start with its normal sandbox, including the original Cloud workspace, cannot render these browser projects. Use a supported host. The browser sandbox does not make untrusted project code safe.

- Default `python -m unittest discover -v` skips opt-in tests. FFmpeg and ffprobe must be present for media fixtures.
- `SIGO_BROWSER_TEST=1 python -m unittest test_release.BrowserIntegration` verifies both JS animations with real frame differences on a supported host.
- `SIGO_MEDIA_TEST=1 python -m unittest test_release.MediaIntegration` exercises Blender, narration, transcription, timeline interchange and analysis without a browser.
- `SIGO_FULL_TEST=1 python -m unittest test_production.ProductionIntegration` regenerates all assets together. Run from the repository root with the configured variables above.

## Upstream research

- [OpenTimelineIO #2107](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/issues/2107) reproduced on 0.18.1. Both 10 and 50 microseconds formatted as `00:00:00e-05` using RationalTime(seconds, 1). Offer focused formatting and round-trip regression tests after confirming current status. [Policy](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/CONTRIBUTING.md) asks for prior coordination, focused tests and a CLA.
- [PySceneDetect #640](https://github.com/Breakthrough/PySceneDetect/issues/640) tracks Python 3.14 OTIO release testing. Check wheel availability on each target before proposing a matrix change. [Policy](https://github.com/Breakthrough/PySceneDetect/blob/main/CONTRIBUTING.md) requires advance discussion, human ownership and disclosure of substantial AI assistance. No upstream submissions were made.

The optional production checkbox in the manual workflow requires confirmation of free license eligibility. It downloads test models, verifies them against `examples/models.sha256`, and runs the three opt-in cases on Linux.
