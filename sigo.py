"""Read an existing export and report technical checks without creating media."""
import argparse
import json
import math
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
        "peak_dbfs": r"\bPeak:\s*(-?\d+(?:\.\d+)?) dB(?:FS|TP)",
    }.items():
        match = re.search(pattern, summary)
        values[key] = float(match.group(1)) if match else None
    return values


def first_stream(streams, kind):
    return next((stream for stream in streams if stream.get("codec_type") == kind
                 and not (kind == "video" and stream.get("disposition", {}).get("attached_pic"))), {})


def probe_media(target, *, timeout=30):
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries",
         "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,"
         "pix_fmt,color_space,color_transfer,color_primaries,sample_rate,channels,"
         "channel_layout:stream_disposition=attached_pic",
         "-of", "json", target], check=True, capture_output=True, text=True, timeout=timeout)
    result = json.loads(probe.stdout)
    streams = result.get("streams") if isinstance(result, dict) else None
    if not isinstance(streams, list) or any(
        not isinstance(s, dict) or not isinstance(s.get("disposition", {}), dict)
        for s in streams
    ):
        raise ValueError("Invalid ffprobe stream metadata")
    if not first_stream(streams, "video"):
        raise ValueError("Expected a video stream (cover art does not count)")
    return result


def review(path, *, probe_timeout=30, decode_timeout=120):
    resolved = Path(path).resolve(strict=True)
    if not resolved.is_file():
        raise ValueError("Expected a regular local media file")
    target = str(resolved)
    result = probe_media(target, timeout=probe_timeout)
    has_audio = bool(first_stream(result["streams"], "audio"))
    command = [
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-v", "info" if has_audio else "error",
        "-xerror", "-abort_on", "empty_output_stream", "-protocol_whitelist", "file", "-i", target,
        "-map", "0:V", "-map", "0:a?",
    ]
    if has_audio:
        # Analyze only the first audio output while decoding every mapped stream.
        command += ["-filter:a:0", "ebur128=peak=true:framelog=verbose"]
    decoded = subprocess.run(
        command + ["-f", "null", "-"], check=True, capture_output=True,
        text=True, errors="replace", timeout=decode_timeout,
    )
    result["decode_ok"] = True
    result["audio_levels"] = summarize_audio(decoded.stderr) if has_audio else None
    return result


def check_requirements(report, *, width=None, height=None, fps=None, require_audio=False,
                       video_codec=None, pixel_format=None, audio_codec=None,
                       sample_rate=None, channels=None, min_lufs=None, max_lufs=None,
                       max_true_peak=None, min_duration=None, max_duration=None):
    """Check the first video stream against explicitly requested requirements."""
    streams = report.get("streams", [])
    video = first_stream(streams, "video")
    audio = first_stream(streams, "audio")
    checks = {}
    for key, expected, actual in (
        ("width", width, video.get("width")),
        ("height", height, video.get("height")),
        ("video_codec", video_codec, video.get("codec_name")),
        ("pixel_format", pixel_format, video.get("pix_fmt")),
        ("audio_codec", audio_codec, audio.get("codec_name")),
        ("channels", channels, audio.get("channels")),
        ("sample_rate", sample_rate, audio.get("sample_rate")),
    ):
        if expected is not None:
            checks[key] = str(actual) == str(expected) if key == "sample_rate" else actual == expected
    levels = report.get("audio_levels") or {}
    for key, limit, field in (
        ("min_lufs", min_lufs, "integrated_lufs"),
        ("max_lufs", max_lufs, "integrated_lufs"),
        ("max_true_peak", max_true_peak, "peak_dbfs"),
    ):
        if limit is not None:
            value = levels.get(field)
            checks[key] = bool(audio) and isinstance(value, (int, float)) and math.isfinite(value) and (
                value >= limit if key == "min_lufs" else value <= limit
            )
    if min_duration is not None or max_duration is not None:
        try:
            duration = float((report.get("format") or {}).get("duration"))
            valid_duration = math.isfinite(duration) and duration >= 0
        except (AttributeError, TypeError, ValueError, OverflowError):
            duration, valid_duration = 0, False
        if min_duration is not None:
            checks["min_duration"] = valid_duration and duration >= min_duration
        if max_duration is not None:
            checks["max_duration"] = valid_duration and duration <= max_duration
    if fps is not None:
        try:
            checks["fps"] = Fraction(video.get("avg_frame_rate", "")) == fps
        except (TypeError, ValueError, ZeroDivisionError):
            checks["fps"] = False
    if require_audio:
        checks["audio_present"] = bool(audio)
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


def finite_level(value):
    level = float(value)
    if not math.isfinite(level):
        raise argparse.ArgumentTypeError("expected a finite audio level")
    return level


def positive_seconds(value):
    try:
        seconds = float(value)
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError
        return seconds
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError("expected positive finite seconds") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("--width", type=positive_int)
    parser.add_argument("--height", type=positive_int)
    parser.add_argument("--fps", type=positive_fps)
    parser.add_argument("--require-audio", action="store_true")
    parser.add_argument("--video-codec", help="ffprobe codec name, e.g. h264")
    parser.add_argument("--pixel-format", help="e.g. yuv420p")
    parser.add_argument("--audio-codec", help="ffprobe codec name, e.g. aac")
    parser.add_argument("--sample-rate", type=positive_int, help="audio sample rate in Hz")
    parser.add_argument("--channels", type=positive_int, help="audio channel count")
    parser.add_argument("--min-lufs", type=finite_level, help="minimum integrated loudness")
    parser.add_argument("--max-lufs", type=finite_level, help="maximum integrated loudness")
    parser.add_argument("--max-true-peak", type=finite_level, help="true peak ceiling in dBTP")
    parser.add_argument("--min-duration", type=positive_seconds, help="minimum container duration in seconds")
    parser.add_argument("--max-duration", type=positive_seconds, help="maximum container duration in seconds")
    parser.add_argument("--probe-timeout", type=positive_seconds, default=30, help="ffprobe timeout in seconds")
    parser.add_argument("--decode-timeout", type=positive_seconds, default=120, help="FFmpeg timeout in seconds")
    args = parser.parse_args()
    if args.min_duration is not None and args.max_duration is not None and args.min_duration > args.max_duration:
        parser.error("--min-duration exceeds --max-duration")
    if args.min_lufs is not None and args.max_lufs is not None and args.min_lufs > args.max_lufs:
        parser.error("--min-lufs exceeds --max-lufs")
    try:
        report = review(args.video, probe_timeout=args.probe_timeout, decode_timeout=args.decode_timeout)
    except subprocess.CalledProcessError as exc:
        lines = (exc.stderr or "").strip().splitlines()
        detail = lines[-1] if lines else f"exit code {exc.returncode}"
        print(f"SIGO: {exc.cmd[0]} failed: {detail}", file=sys.stderr)
        return 2
    except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as exc:
        print(f"SIGO: {exc}", file=sys.stderr)
        return 2
    requirements = {k: v for k, v in vars(args).items()
                    if k not in {"video", "probe_timeout", "decode_timeout"} and v is not None and v is not False}
    if requirements:
        report["requirements"] = check_requirements(report, **requirements)
    print(json.dumps(report, indent=2))
    return 0 if report.get("requirements", {}).get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
