"""Opt-in local renderer and speech integration demo. See PRODUCTION.md."""
import os
from pathlib import Path
import shutil
import sys

from sigo_production import produce


def showcase(output):
    here = Path(__file__).resolve().parent
    js = Path(os.environ["SIGO_JS"]).resolve(strict=True)
    browser = os.environ["SIGO_BROWSER"]
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    # Resolve React and the renderer from the user's local npm project.
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir=js) as tmp:
        motion = shutil.copytree(here / "motion", Path(tmp) / "motion")
        shutil.copyfile(js / "node_modules/gsap/dist/gsap.min.js", motion / "gsap.min.js")
        entry = shutil.copy(here / "title.jsx", tmp)
        steps = []

        def add(action, filename, **options):
            path = str(output / filename)
            steps.append(dict(action=action, output=path, options=options))
            return path

        intro = add("hyperframes", "intro.mp4", project=str(motion), browser=browser)
        rings = add("blender", "rings.mp4", script=str(here / "orbit.py"))
        title = add("remotion", "title.mp4", entry=entry, composition="Title", browser=browser)
        narration = add("piper", "voice.wav", model=os.environ["SIGO_VOICE"],
                        text="Welcome to the video production studio. Today we are learning to edit a short film.")
        captions = add("whisper", "voice.srt", model=os.environ["SIGO_WHISPER"],
                       source=narration, language="en")
        clips = [dict(source=intro, frames=48), dict(source=rings, frames=24),
                 dict(source=title, frames=48), dict(source=rings, frames=24)]
        add("otio", "picture.otio", clips=clips)
        movie = add("edit", "showcase.mp4", clips=clips, narration=narration, subtitles=captions, gain_db=-5)
        add("opencv", "samples.json", source=movie, every=12)
        add("scenes", "cuts.json", source=movie)
        add("inspect", "delivery.json", source=movie, fps=24, require_audio=True,
            width=640, height=360, video_codec="h264", audio_codec="aac", max_true_peak=-1)
        return produce(steps)


if __name__ == "__main__":
    raise SystemExit(0 if showcase(sys.argv[1]) else 1)
