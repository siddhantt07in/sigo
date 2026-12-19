"""Offline planning from user-supplied scene text and local footage."""
import json
from pathlib import Path
from .media import positive, size, caption_force_style


def script_plan(out, scenes, video_output, fps=24, width=1080, height=1920,
                narration=None, music=None, whisper_model=None, captions_output=None,
                burn_subtitles=False, word_level=False, caption_style=None, caption_animation=None):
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
    if type(burn_subtitles) is not bool:
        raise ValueError("Expected boolean burn_subtitles")
    if type(word_level) is not bool or (word_level and whisper_model is None):
        raise ValueError("Word-level captions require a local Whisper model")
    if caption_style is not None:
        if not burn_subtitles or whisper_model is None:
            raise ValueError("Caption style requires automatic burn-in")
        caption_force_style(caption_style)
        options["caption_style"] = caption_style
    if caption_animation is not None:
        if caption_animation not in ("pop", "fade") or not burn_subtitles or whisper_model is None:
            raise ValueError("Caption animation requires automatic burn-in and a known effect")
        options["caption_animation"] = caption_animation
    steps = []
    if whisper_model is not None:
        if not narration or not captions_output:
            raise ValueError("Automatic captions require narration and captions_output")
        model = Path(whisper_model).resolve(strict=True)
        if not model.is_dir():
            raise ValueError("Expected local Whisper model directory")
        captions = Path(captions_output).absolute()
        if (captions.suffix.lower() != ".srt" or captions.exists()
                or captions.is_symlink() or captions.resolve() == out.resolve()):
            raise ValueError("Expected unused SRT destination")
        steps.append(dict(action="whisper", output=str(captions),
                          options=dict(source=options["narration"], model=str(model), word_level=word_level)))
        options.update(subtitles=str(captions), burn_subtitles=burn_subtitles)
    elif captions_output is not None or burn_subtitles:
        raise ValueError("Automatic captions require a local Whisper model")
    steps.append(dict(action="edit", output=str(destination), options=options,
                      script=[scene["text"] for scene in scenes]))
    out.write_text(json.dumps(steps,
                              indent=2, ensure_ascii=False), encoding="utf-8")
