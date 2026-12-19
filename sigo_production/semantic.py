"""Offline lexical matching of reviewed visual descriptions to script beats."""
import json
import re
from pathlib import Path
from .media import positive
from .planner import script_plan


def semantic_plan(out, tags, beats, video_output, fps=24, **options):
    positive(fps)
    records = json.loads(Path(tags).read_text(encoding="utf-8"))
    if not isinstance(beats, list) or not beats:
        raise ValueError("Expected script beats")
    scenes = []
    used = set()
    for beat in beats:
        terms = beat["keywords"]
        if not isinstance(terms, list) or not terms or any(
                not isinstance(t, str) or not re.fullmatch(r"[a-zA-Z0-9]+", t) for t in terms):
            raise ValueError("Expected explicit single-word subject keywords")
        terms = set(t.lower() for t in terms)
        frames = positive(beat["frames"])
        ranked = []
        for record in records:
            source = str(Path(record["source"]).resolve(strict=True))
            index = record["frame"]
            if type(index) is not int or index < 0:
                raise ValueError("Invalid tagged frame")
            key = (source, index)
            if key in used:
                continue
            words = set(re.findall(r"[a-z0-9]+", record["description"].lower()))
            if terms <= words:
                ranked.append((source, index))
        if not ranked:
            raise ValueError("No unused matching footage for beat: " + beat["text"])
        source, index = sorted(ranked)[0]
        used.add((source, index))
        scenes.append(dict(text=beat["text"], source=source, start=index, frames=frames))
    script_plan(out, scenes, video_output, fps=fps, **options)
