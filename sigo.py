"""Read an existing export and report technical checks without creating media."""
import argparse
import json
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    args = parser.parse_args()
    print(json.dumps(review(args.video), indent=2))


if __name__ == "__main__":
    main()
