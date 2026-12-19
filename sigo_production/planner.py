"""Offline planning from user-supplied scene text and local footage."""
import json
from pathlib import Path
from .media import positive, size


def script_plan(out, scenes, video_output, fps=24, width=1080, height=1920,
                narration=None, music=None):
    """Write a trusted local edit job and retain scene text as planning metadata."""
    positive(fps)
    size(width, height)
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Expected nonempty scenes")
    destination = Path(video_output).absolute()
    if destination.suffix.lower() != ".mp4" or destination.exists() or destination.is_symlink():
        raise ValueError("Expected unused MP4 destination")
    clips = []
    for scene in scenes:
        if not isinstance(scene.get("text"), str) or not scene["text"].strip():
            raise ValueError("Each scene needs script text")
        start = scene.get("start", 0)
        if type(start) is not int or start < 0:
            raise ValueError("Invalid start frame")
        source = Path(scene["source"]).resolve(strict=True)
        if not source.is_file() or source == destination.resolve():
            raise ValueError("Invalid source file")
        clips.append(dict(source=str(source), start=start, frames=positive(scene["frames"])))
    options = dict(clips=clips, fps=fps, width=width, height=height)
    for key, value in (("narration", narration), ("music", music)):
        if value is not None:
            options[key] = str(Path(value).resolve(strict=True))
    out.write_text(json.dumps([dict(action="edit", output=str(destination),
                                    options=options,
                                    script=[scene["text"] for scene in scenes])],
                              indent=2, ensure_ascii=False), encoding="utf-8")
