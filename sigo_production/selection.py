"""Deterministic offline footage selection; no semantic relevance claims."""
import math
from pathlib import Path
from .media import positive
from .planner import script_plan


def select_plan(out, sources, video_output, target_frames, fps=24,
                min_brightness=25, max_brightness=235, min_sharpness=20,
                min_scene_frames=12, **options):
    import cv2
    from scenedetect import ContentDetector, detect
    positive(target_frames)
    positive(fps)
    positive(min_scene_frames)
    for v in (min_brightness, max_brightness, min_sharpness):
        if type(v) not in (int, float) or not math.isfinite(v) or v < 0:
            raise ValueError("Invalid quality threshold")
    if not 0 <= min_brightness < max_brightness <= 255:
        raise ValueError("Invalid brightness range")
    if not isinstance(sources, list) or not sources:
        raise ValueError("Expected local footage list")
    candidates = []
    seen = set()
    for item in sources:
        source = Path(item).resolve(strict=True)
        if source in seen:
            continue
        seen.add(source)
        cap = cv2.VideoCapture(str(source))
        try:
            rate = cap.get(cv2.CAP_PROP_FPS)
            if not cap.isOpened() or abs(rate-fps) > 0.001:
                raise ValueError("Selection requires footage at project FPS")
            for a, b in detect(str(source), ContentDetector(min_scene_len=min_scene_frames),
                               start_in_scene=True):
                start, end = a.frame_num, b.frame_num
                if end-start < min_scene_frames:
                    continue
                scores = []
                for index in (start, (start+end-1)//2, end-1):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, index)
                    ok, frame = cap.read()
                    if not ok:
                        raise ValueError("Cannot sample scene")
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    brightness = float(gray.mean())
                    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                    if not min_brightness <= brightness <= max_brightness or sharpness < min_sharpness:
                        break
                    scores.append(sharpness)
                if len(scores) == 3:
                    candidates.append((min(scores), str(source), start, end-start))
        finally:
            cap.release()
    remaining = target_frames
    scenes = []
    for _, source, start, frames in sorted(candidates, key=lambda c: (-c[0], c[1], c[2])):
        take = min(frames, remaining)
        scenes.append(dict(text="Quality-selected footage", source=source, start=start, frames=take))
        remaining -= take
        if not remaining:
            break
    if remaining:
        raise ValueError("Insufficient qualified footage for requested duration")
    script_plan(out, scenes, video_output, fps=fps, **options)
