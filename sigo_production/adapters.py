"""Optional adapters. No model or tool installation at import time."""
import json
import os
from pathlib import Path
import tempfile

from .media import encode, positive, run


def blender(out, script, fps=24):
    """A trusted scene script sets the camera, frame range, fps and animation."""
    with tempfile.TemporaryDirectory() as tmp:
        run("blender", "-b", "--factory-startup", "--python-exit-code", "1",
            "-P", Path(script).resolve(strict=True), "-o", Path(tmp) / "frame####",
            "-F", "PNG", "-a")
        encode(out, "-framerate", positive(fps), "-i", Path(tmp) / "frame%04d.png")


def hyperframes(out, project, fps=24, browser=None):
    env = dict(os.environ, HYPERFRAMES_NO_TELEMETRY="1")
    if browser:
        env["HYPERFRAMES_BROWSER_PATH"] = str(Path(browser).resolve(strict=True))
    run("hyperframes", "render", Path(project).resolve(strict=True), "--fps", positive(fps),
        "--output", out, "--workers", "1", env=env)


def remotion(out, entry, composition, browser=None):
    options = [f"--browser-executable={Path(browser).resolve(strict=True)}"] if browser else []
    run("remotion", "render", Path(entry).resolve(strict=True), composition, out,
        "--concurrency=1", *options, env=dict(os.environ, REMOTION_DISABLE_TELEMETRY="1"))


def piper(out, model, text):
    if not text.strip():
        raise ValueError("Missing narration text")
    run("piper", "-m", Path(model).resolve(strict=True), "-f", out, text=text + "\n")


def timestamp(seconds):
    minutes, ms = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{ms // 1000:02},{ms % 1000:03}"


def whisper(out, source, model, language=None):
    from faster_whisper import WhisperModel
    engine = WhisperModel(str(Path(model).resolve(strict=True)), device="cpu",
                          compute_type="int8", local_files_only=True)
    segments, _ = engine.transcribe(str(source), language=language)
    with out.open("w", encoding="utf-8") as stream:
        for i, seg in enumerate(segments, 1):
            stream.write(f"{i}\n{timestamp(seg.start)} --> {timestamp(seg.end)}\n"
                         f"{seg.text.strip()}\n\n")


def scenes(out, source):
    from scenedetect import ContentDetector, detect
    cuts = detect(str(source), ContentDetector(), start_in_scene=True)
    out.write_text(json.dumps([[a.get_frames(), b.get_frames()] for a, b in cuts]),
                   encoding="utf-8")


def opencv(out, source, every=24):
    """Sample grayscale brightness and Laplacian variance without retaining frames."""
    import cv2
    positive(every)
    video = cv2.VideoCapture(str(source))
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
