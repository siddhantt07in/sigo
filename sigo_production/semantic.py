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


def aligned_beats(beats, captions, total, fps):
    def words(text):
        return re.findall(r"[a-z0-9]+", text.lower())

    def millis(value):
        h, m, s, ms = map(int, re.split("[:,]", value))
        if m >= 60 or s >= 60:
            raise ValueError("Invalid caption timestamp")
        return ((h*60+m)*60+s)*1000+ms

    observed = []
    previous = 0
    for block in re.split(r"\n\s*\n", Path(captions).read_text(encoding="utf-8-sig").strip()):
        lines = block.splitlines()
        if len(lines) != 3 or not lines[0].isdigit():
            raise ValueError("Expected word-level SRT")
        match = re.fullmatch(r"(\d{2,}:\d{2}:\d{2},\d{3}) --> (\d{2,}:\d{2}:\d{2},\d{3})", lines[1])
        if not match:
            raise ValueError("Invalid caption timing")
        start, end = map(millis, match.groups())
        if start < previous or end <= start or end*fps > total*1000+1000:
            raise ValueError("Caption timing outside narration or overlapping")
        previous = end
        observed.extend((word, start) for word in words(lines[2]))
    expected = [words(beat["text"]) for beat in beats]
    if any(not group for group in expected) or [w for group in expected for w in group] != [w for w, _ in observed]:
        raise ValueError("Narration transcript does not match script")
    offset = 0
    boundaries = [0]
    for group in expected[:-1]:
        offset += len(group)
        boundaries.append(round(Fraction(observed[offset][1]*fps, 1000)))
    boundaries.append(total)
    return [dict(beat, frames=positive(end-start))
            for beat, start, end in zip(beats, boundaries, boundaries[1:])]


def semantic_plan(out, tags, beats, video_output, fps=24, alignment_srt=None, **options):
    positive(fps)
    records = json.loads(Path(tags).read_text(encoding="utf-8"))
    if not isinstance(beats, list) or not beats:
        raise ValueError("Expected script beats")
    if alignment_srt is not None:
        if not options.get("narration") or any("frames" in beat for beat in beats):
            raise ValueError("Alignment requires narration WAV and automatic beat durations")
        with wave.open(str(options["narration"]), "rb") as audio:
            total = round(Fraction(audio.getnframes()*fps, audio.getframerate()))
        beats = aligned_beats(beats, alignment_srt, total, fps)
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
            start = index
            if "scene_start" in record or "scene_end" in record:
                a, b = record["scene_start"], record["scene_end"]
                if type(a) is not int or type(b) is not int or not 0 <= a <= index < b:
                    raise ValueError("Invalid scene boundaries")
                if b-a < frames:
                    continue
                start = max(a, min(index-frames//2, b-frames))
            key = (source, index)
            if key in used:
                continue
            words = set(re.findall(r"[a-z0-9]+", record["description"].lower()))
            overlap = len(terms & words)
            if (overlap >= min(2, len(terms)) if automatic else terms <= words):
                ranked.append((-overlap, source, index, start))
        if not ranked:
            raise ValueError("No unused matching footage for beat: " + beat["text"])
        _, source, index, start = sorted(ranked)[0]
        used.add((source, index))
        scenes.append(dict(text=beat["text"], source=source, start=start, frames=frames))
    script_plan(out, scenes, video_output, fps=fps, **options)
