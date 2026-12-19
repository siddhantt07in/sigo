"""Single-action local semantic production using existing adapters."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from . import adapters, media, semantic, vision


def semantic_video(out, samples, beats, narration, whisper_model, music=None,
                   vision_model="qwen3.5:4b", fps=30, width=1080, height=1920,
                   caption_style="shorts", caption_animation="pop"):
    if out.suffix.lower() != ".mp4":
        raise ValueError("Expected MP4 output")
    if not media.supports_subtitle_burn():
        raise RuntimeError("Semantic video requires FFmpeg libass")
    with TemporaryDirectory(dir=out.parent) as directory:
        root = Path(directory)
        tags, captions, plan = (root / name for name in ("tags.json", "captions.srt", "plan.json"))
        vision.vision_tags(tags, samples, model=vision_model)
        adapters.whisper(captions, narration, whisper_model, language="en", word_level=True)
        semantic.semantic_plan(plan, tags, beats, str(out), fps=fps,
                               alignment_srt=str(captions), narration=narration,
                               music=music, width=width, height=height)
        steps = json.loads(plan.read_text(encoding="utf-8"))
        options = steps[-1]["options"]
        options.update(subtitles=str(captions), burn_subtitles=True,
                       caption_style=caption_style, caption_animation=caption_animation)
        media.edit(out, **options)
