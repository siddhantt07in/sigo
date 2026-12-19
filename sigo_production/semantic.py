"""Offline lexical matching of reviewed visual descriptions to script beats."""
import json
import re
import wave
from fractions import Fraction
from pathlib import Path
from .media import positive
from .planner import script_plan


STOP = set("the a an is are was were be been being of to in on at for with and or as by from our your their this that these those it its has have had can will does do how what which who".split())


def tokens(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP


def semantic_plan(out, tags, beats, video_output, fps=24, **options):
    positive(fps)
    records = json.loads(Path(tags).read_text(encoding="utf-8"))
    if not isinstance(beats, list) or not beats:
        raise ValueError("Expected script beats")
    if any("frames" not in beat for beat in beats):
        if any("frames" in beat for beat in beats) or not options.get("narration"):
            raise ValueError("Provide all beat frames or a narration WAV")
        with wave.open(str(options["narration"]), "rb") as audio:
            total = round(Fraction(audio.getnframes()*fps, audio.getframerate()))
        weights = [max(1, len(beat["text"].split())) for beat in beats]
        cumulative = 0
        previous = 0
        timed = []
        for beat, weight in zip(beats, weights):
            cumulative += weight
            end = round(Fraction(total*cumulative, sum(weights)))
            timed.append(dict(beat, frames=positive(end-previous)))
            previous = end
        beats = timed
    scenes = []
    used = set()
    for beat in beats:
        automatic = "keywords" not in beat
        terms = sorted(tokens(beat["text"])) if automatic else beat["keywords"]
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
            overlap = len(terms & words)
            if (overlap >= min(2, len(terms)) if automatic else terms <= words):
                ranked.append((-overlap, source, index))
        if not ranked:
            raise ValueError("No unused matching footage for beat: " + beat["text"])
        _, source, index = sorted(ranked)[0]
        used.add((source, index))
        scenes.append(dict(text=beat["text"], source=source, start=index, frames=frames))
    script_plan(out, scenes, video_output, fps=fps, **options)
