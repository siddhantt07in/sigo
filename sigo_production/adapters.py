"""Optional adapters. No model or tool installation at import time."""
import json
import os
from pathlib import Path
import tempfile

from .browser import guarded_browser
from .media import encode, positive, run


def blender(out, script, fps=24):
    """A trusted scene script sets the camera, frame range, fps and animation."""
    with tempfile.TemporaryDirectory() as tmp:
        run("blender", "-b", "--factory-startup", "--python-exit-code", "1",
            "-P", Path(script).resolve(strict=True), "-o", Path(tmp) / "frame####",
            "-F", "PNG", "-a")
        encode(out, "-framerate", positive(fps), "-i", Path(tmp) / "frame%04d.png")


def hyperframes(out, project, fps=24, browser=None):
    with guarded_browser(browser) as launch:
        env = dict(os.environ, HYPERFRAMES_NO_TELEMETRY="1", HYPERFRAMES_CHROME_SANDBOX="1",
                   HYPERFRAMES_BROWSER_PATH=str(launch))
        run("hyperframes", "render", Path(project).resolve(strict=True), "--fps", positive(fps),
            "--output", out, "--workers", "1", env=env)


def remotion(out, entry, composition, browser=None):
    with guarded_browser(browser) as launch:
        run("remotion", "render", Path(entry).resolve(strict=True), composition, out,
            "--concurrency=1", f"--browser-executable={launch}",
            env=dict(os.environ, REMOTION_DISABLE_TELEMETRY="1"))


def piper(out, model, text):
    if not text.strip():
        raise ValueError("Missing narration text")
    run("piper", "-m", Path(model).resolve(strict=True), "-f", out, text=text + "\n")


def timestamp(seconds):
    minutes, ms = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{ms // 1000:02},{ms % 1000:03}"


def whisper(out, source, model, language=None, word_level=False):
    if type(word_level) is not bool:
        raise ValueError("Expected boolean word_level")
    from faster_whisper import WhisperModel
    engine = WhisperModel(str(Path(model).resolve(strict=True)), device="cpu",
                          compute_type="int8", local_files_only=True)
    segments, _ = engine.transcribe(str(Path(source).resolve(strict=True)),
                                    language=language, word_timestamps=word_level)
    cues = (word for seg in segments for word in (seg.words or [])) if word_level else segments
    with out.open("w", encoding="utf-8") as stream:
        index = 0
        for cue in cues:
            text = (cue.word if word_level else cue.text).strip()
            if word_level and (not text or cue.start is None or cue.end is None
                               or round(cue.end * 1000) <= round(cue.start * 1000)):
                continue
            index += 1
            stream.write(f"{index}\n{timestamp(cue.start)} --> {timestamp(cue.end)}\n"
                         f"{text}\n\n")


def scenes(out, source, threshold=27.0, min_scene_len=15):
    import math
    from scenedetect import ContentDetector, detect
    if type(threshold) not in (int, float) or not math.isfinite(threshold) or not 0 < threshold <= 255:
        raise ValueError("Invalid scene threshold")
    positive(min_scene_len)
    cuts = detect(str(Path(source).resolve(strict=True)),
                  ContentDetector(threshold=threshold, min_scene_len=min_scene_len),
                  start_in_scene=True)
    out.write_text(json.dumps([[a.frame_num, b.frame_num] for a, b in cuts]),
                   encoding="utf-8")


def opencv(out, source, every=24):
    """Sample grayscale brightness and Laplacian variance without retaining frames."""
    import cv2
    positive(every)
    video = cv2.VideoCapture(str(Path(source).resolve(strict=True)))
    samples = []
    try:
        index = 0
        while video.grab():
            if index % every == 0:
                ok, frame = video.retrieve()
                if not ok:
                    raise ValueError(f"Cannot read frame {index}")
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                samples.append(dict(frame=index, brightness=float(gray.mean()),
                                    laplacian_variance=float(cv2.Laplacian(gray, cv2.CV_64F).var())))
            index += 1
    finally:
        video.release()
    if not samples:
        raise ValueError("No readable frames")
    out.write_text(json.dumps(samples), encoding="utf-8")


def auto_editor(out, source, threshold=0.04, margin=0.2):
    """Use an independently installed Auto-Editor CLI to remove quiet sections."""
    import math
    for value, maximum in ((threshold, 1), (margin, 60)):
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= maximum:
            raise ValueError("Invalid Auto-Editor threshold or margin")
    run("auto-editor", Path(source).resolve(strict=True),
        "--edit", f"audio:threshold={threshold}", "--margin", f"{margin}s",
        "--no-open", "-o", out)


def moviepy_overlay(out, source, image, start=0, duration=1, x=0, y=0, fps=24):
    """Composite a timed local image overlay while retaining source audio."""
    import math
    from moviepy import VideoFileClip, ImageClip, CompositeVideoClip
    positive(fps)
    if any(type(v) not in (int, float) or not math.isfinite(v)
           for v in (start, duration)) or start < 0 or duration <= 0:
        raise ValueError("Invalid overlay timing")
    if type(x) is not int or type(y) is not int:
        raise ValueError("Overlay position must be integer pixels")
    if out.suffix.lower() != ".mp4":
        raise ValueError("MoviePy overlay requires MP4 output")
    source = Path(source).resolve(strict=True)
    from contextlib import ExitStack
    with ExitStack() as stack:
        base = VideoFileClip(str(source), audio=False)
        # MoviePy 2.x terminates its reader but may leave pipe handles open.
        for pipe in (base.reader.proc.stdout, base.reader.proc.stderr):
            if pipe is not None:
                stack.callback(pipe.close)
        stack.callback(base.close)
        if start + duration > base.duration:
            raise ValueError("Overlay exceeds source duration")
        with ImageClip(str(Path(image).resolve(strict=True))) as still:
            overlay = still.with_duration(duration).with_start(start).with_position((x, y))
            with CompositeVideoClip([base, overlay], size=base.size,
                                    bg_color=(0, 0, 0)) as composite:
                visual = out.parent / "overlay-visual.mp4" if out.name != "overlay-visual.mp4" else out.parent / "overlay-intermediate.mp4"
                composite.write_videofile(str(visual), fps=fps, codec="libx264",
                                          audio=False, threads=1, logger=None)
    run("ffmpeg", "-nostdin", "-v", "error", "-n", "-i", visual, "-i", source,
        "-map", "0:v:0", "-map", "1:a?", "-c:v", "copy", "-c:a", "aac",
        "-movflags", "+faststart", out)


def pyav_frame(out, source, frame=0):
    """Extract an exact zero-based decoded video frame as PNG."""
    import av
    if type(frame) is not int or frame < 0:
        raise ValueError("Frame must be a nonnegative integer")
    if out.suffix.lower() != ".png":
        raise ValueError("PyAV frame extraction requires PNG output")
    with av.open(str(Path(source).resolve(strict=True)), mode="r") as container:
        if not container.streams.video:
            raise ValueError("No video stream")
        for index, decoded in enumerate(container.decode(video=0)):
            if index == frame:
                decoded.to_image().save(out, format="PNG")
                return
    raise ValueError("Frame index exceeds decoded video length")
