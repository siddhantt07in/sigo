"""Read an existing export and report technical checks without creating media."""
import argparse
import json
from fractions import Fraction
import sys
from pathlib import Path
import re
import subprocess


def summarize_audio(log):
    summary = log.rsplit("Summary:", 1)[-1]
    values = {}
    for key, pattern in {
        "integrated_lufs": r"\bI:\s*(-?\d+(?:\.\d+)?) LUFS",
        "peak_dbfs": r"\bPeak:\s*(-?\d+(?:\.\d+)?) dBFS",
    }.items():
        match = re.search(pattern, summary)
        values[key] = float(match.group(1)) if match else None
    return values


def review(path):
    resolved = Path(path).resolve(strict=True)
    if not resolved.is_file():
        raise ValueError("Expected a regular local media file")
    target = str(resolved)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate",
         "-of", "json", target], check=True, capture_output=True, text=True, timeout=30)
    result = json.loads(probe.stdout)
    if not any(s["codec_type"] == "video" for s in result["streams"]):
        raise ValueError("Expected a video stream")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                    "-i", target, "-map", "0:v", "-map", "0:a?", "-f", "null", "-"],
                   check=True, timeout=120)
    result["decode_ok"] = True
    result["audio_levels"] = None
    if any(s["codec_type"] == "audio" for s in result["streams"]):
        audio = subprocess.run(
            ["ffmpeg", "-nostdin", "-hide_banner", "-i", target, "-map", "0:a:0",
             "-af", "ebur128=peak=true", "-f", "null", "-"], check=True,
            capture_output=True, text=True, timeout=120)
        result["audio_levels"] = summarize_audio(audio.stderr)
    return result


def check_requirements(report, *, width=None, height=None, fps=None, require_audio=False):
    """Check the first video stream against explicitly requested requirements."""
    streams = report.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    checks = {}
    for key, expected in (("width", width), ("height", height)):
        if expected is not None:
            checks[key] = video.get(key) == expected
    if fps is not None:
        try:
            checks["fps"] = Fraction(video.get("avg_frame_rate", "")) == fps
        except (TypeError, ValueError, ZeroDivisionError):
            checks["fps"] = False
    if require_audio:
        checks["audio_present"] = any(s.get("codec_type") == "audio" for s in streams)
    return {"passed": bool(video) and all(checks.values()), "checks": checks}


def positive_int(value):
    try:
        result = int(value)
        if result <= 0:
            raise ValueError
        return result
    except ValueError:
        raise argparse.ArgumentTypeError("expected a positive integer") from None


def positive_fps(value):
    try:
        result = Fraction(value)
        if result <= 0:
            raise ValueError
        return result
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError("expected a positive frame rate") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("--width", type=positive_int)
    parser.add_argument("--height", type=positive_int)
    parser.add_argument("--fps", type=positive_fps)
    parser.add_argument("--require-audio", action="store_true")
    args = parser.parse_args()
    try:
        report = review(args.video)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"SIGO: {exc}", file=sys.stderr)
        return 2
    if any(v is not None for v in (args.width, args.height, args.fps)) or args.require_audio:
        report["requirements"] = check_requirements(
            report, width=args.width, height=args.height, fps=args.fps,
            require_audio=args.require_audio)
    print(json.dumps(report, indent=2))
    return 0 if report.get("requirements", {}).get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
