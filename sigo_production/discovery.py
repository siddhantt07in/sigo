"""Discover representative frames from explicitly scoped local footage."""
import json
from pathlib import Path
from .media import positive


def discover_samples(out, directory, fps=30, max_sources=20, max_samples=100,
                     min_scene_frames=30):
    from scenedetect import ContentDetector, detect
    import cv2
    for value in (fps, max_sources, max_samples, min_scene_frames):
        positive(value)
    root = Path(directory).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected footage directory")
    sources = sorted(p for p in root.iterdir()
                     if p.suffix.lower() == ".mp4" and p.is_file() and not p.is_symlink()
                     and p.resolve().parent == root)
    if not sources or len(sources) > max_sources:
        raise ValueError("Footage count outside configured bounds")
    samples = []
    for source in sources:
        cap = cv2.VideoCapture(str(source))
        try:
            if not cap.isOpened() or abs(cap.get(cv2.CAP_PROP_FPS)-fps) > 0.001:
                raise ValueError("Footage must match project FPS")
        finally:
            cap.release()
        for start, end in detect(str(source), ContentDetector(min_scene_len=min_scene_frames),
                                 start_in_scene=True):
            a, b = start.frame_num, end.frame_num
            if b-a >= min_scene_frames:
                samples.append(dict(source=str(source), frame=(a+b-1)//2,
                                    scene_start=a, scene_end=b))
                if len(samples) > max_samples:
                    raise ValueError("Sample limit exceeded")
    if not samples:
        raise ValueError("No eligible scenes")
    out.write_text(json.dumps(samples, indent=2), encoding="utf-8")
