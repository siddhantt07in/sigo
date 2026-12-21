import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from sigo_production import produce
from sigo_production.adapters import timestamp
from sigo_production.media import size, timeline, supports_subtitle_burn


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def step(self, action, name, **options):
        return dict(action=action, output=str(self.root / name), options=options)


class PipelineTests(Workspace):
    def test_extension_and_gate(self):
        def gate(out, content):
            out.write_text(content)
            return False

        self.assertFalse(produce([self.step("gate", "report", content="failed"),
                                  self.step("gate", "later")], {"gate": gate}))
        self.assertEqual((self.root / "report").read_text(), "failed")
        self.assertFalse((self.root / "later").exists())

    def test_plugin_failure_discards_partial_file(self):
        def broken(out):
            out.write_text("partial")
            raise ValueError("failed")
        with self.assertRaisesRegex(ValueError, "failed"):
            produce([self.step("broken", "result")], {"broken": broken})
        self.assertFalse(list(self.root.iterdir()))

    def test_existing_and_duplicate_outputs(self):
        step = self.step("slate", "result")
        with self.assertRaises(FileExistsError):
            produce([step, step])
        path = self.root / "result"
        path.write_text("original")
        with self.assertRaises(FileExistsError):
            produce([step])
        self.assertEqual(path.read_text(), "original")

    def test_invalid_jobs(self):
        for job in ([], [self.step("unknown", "x")]):
            with self.assertRaises(ValueError):
                produce(job)
        with self.assertRaises(ValueError):
            produce([self.step("slate", "x")], {"slate": print})

    def test_timing(self):
        self.assertEqual(timestamp(59.9999), "00:01:00,000")
        self.assertEqual(timestamp(3600.001), "01:00:00,001")
        for frames in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                list(timeline([dict(source=__file__, frames=frames)], 24))
        with self.assertRaises(ValueError):
            size(641, 360)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class ExportTests(Workspace):
    def test_cut_and_delivery(self):
        job = self.root / "job.json"
        steps = json.loads(Path(__file__).with_name("examples").joinpath("cut.json").read_text())
        steps[-1]["options"]["width"] = 1280
        job.write_text(json.dumps(steps))
        cli = [sys.executable, str(Path(__file__).resolve().with_name("sigo.py"))]
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent))
        result = subprocess.run([sys.executable, "-m", "sigo_production", job],
                                env=env, cwd=self.root, timeout=60)
        self.assertEqual(result.returncode, 1)
        report = json.loads((self.root / "build/review.json").read_text())
        self.assertFalse(report["requirements"]["checks"]["width"])
        self.assertAlmostEqual(float(report["format"]["duration"]), 2.25, places=2)
        subprocess.run(cli + ["build/cut.mp4", "--width", "640", "--fps", "24"],
                       cwd=self.root, check=True, capture_output=True, timeout=30)

    def test_music_and_narration(self):
        source = self.root / "picture.mp4"
        voice = self.root / "voice.wav"
        music = self.root / "music.wav"
        for target, frequency in ((voice, 440), (music, 880)):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            f"sine=frequency={frequency}:duration=0.5",
                            str(target)], check=True, timeout=30)
        output = self.root / "mixed.mp4"
        self.assertTrue(produce([
            self.step("slate", source, frames=24),
            self.step("edit", output, clips=[dict(source=str(source), frames=24)],
                      narration=str(voice), music=str(music), music_gain_db=-12)
        ]))
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-of", "json",
            str(output)], text=True, timeout=30))
        audio = next(s for s in probe["streams"] if s["codec_type"] == "audio")
        video = next(s for s in probe["streams"] if s["codec_type"] == "video")
        self.assertEqual(audio["channels"], 2)
        self.assertAlmostEqual(float(audio["duration"]), 1.0, places=1)
        self.assertEqual(int(video["nb_frames"]), 24)

    def test_short_source(self):
        source = self.root / "short.mp4"
        with self.assertRaisesRegex(ValueError, "frame count"):
            produce([self.step("slate", source, frames=3),
                     self.step("edit", "bad.mp4", clips=[dict(source=source, frames=10)])])
        self.assertFalse((self.root / "bad.mp4").exists())


@unittest.skipUnless(os.getenv("SIGO_FULL_TEST") == "1", "Requires all local integrations")
class ProductionIntegration(Workspace):
    def test_showcase(self):
        import cv2
        import opentimelineio as ot
        from examples.showcase import showcase

        folder = self.root / "showcase"
        self.assertTrue(showcase(folder))
        for name, frames in (("intro", 48), ("rings", 24), ("title", 48), ("showcase", 144)):
            video = cv2.VideoCapture(str(folder / f"{name}.mp4"))
            try:
                self.assertEqual(video.get(cv2.CAP_PROP_FRAME_COUNT), frames)
                first = video.read()[1]
                video.set(cv2.CAP_PROP_POS_FRAMES, 15)
                self.assertGreater(cv2.absdiff(first, video.read()[1]).mean(), 0.1)
            finally:
                video.release()
        project = ot.adapters.read_from_file(str(folder / "picture.otio"))
        self.assertEqual(project.duration().to_frames(), 144)
        self.assertEqual(len(project.tracks[0]), 4)
        report = json.loads((folder / "delivery.json").read_text())
        self.assertIn("mov_text", [s["codec_name"] for s in report["streams"]])
        self.assertIn("video", (folder / "voice.srt").read_text().lower())
        self.assertEqual(len(json.loads((folder / "samples.json").read_text())), 12)
        cuts = json.loads((folder / "cuts.json").read_text())
        self.assertEqual([cuts[0][0], cuts[-1][1]], [0, 144])


@unittest.skipUnless(shutil.which("auto-editor") and shutil.which("ffmpeg") and
                     shutil.which("ffprobe"), "Auto-Editor and FFmpeg required")
class AutoEditorIntegration(Workspace):
    def test_remove_silence(self):
        source = self.root / "source.mp4"
        output = self.root / "edited.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=s=320x240:r=24:d=6", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=2", "-af", "apad",
                        "-t", "6", "-c:v", "libx264", "-c:a", "aac",
                        str(source)], check=True, timeout=60)
        self.assertTrue(produce([self.step("auto_editor", output,
                                          source=str(source), threshold=0.04,
                                          margin=0.1)]))
        duration = float(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "csv=p=0", str(output)], text=True, timeout=30))
        self.assertGreater(duration, 1)
        self.assertLess(duration, 4)


@unittest.skipUnless(__import__("importlib.util", fromlist=["find_spec"]).find_spec("moviepy")
                     and shutil.which("ffmpeg"), "MoviePy and FFmpeg required")
class MoviePyIntegration(Workspace):
    def test_timed_overlay(self):
        from PIL import Image
        source = self.root / "source.mp4"
        image = self.root / "overlay.png"
        output = self.root / "overlay.mp4"
        Image.new("RGB", (32, 32), (255, 0, 0)).save(image)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=black:s=320x240:r=24:d=2", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=2", "-c:a", "aac", "-c:v", "libx264",
                        str(source)], check=True, timeout=60)
        self.assertTrue(produce([self.step("moviepy_overlay", output,
                                           source=str(source), image=str(image),
                                           start=0.5, duration=1, x=10, y=10)]))
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
            str(output)], timeout=30))
        self.assertAlmostEqual(float(probe["format"]["duration"]), 2, places=1)
        self.assertTrue(any(v["codec_type"] == "audio" for v in probe["streams"]))
        import array
        def amplitude(path):
            pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path),
                                           "-vn", "-ac", "1", "-ar", "16000",
                                           "-f", "s16le", "-"], timeout=30)
            samples = array.array("h", pcm)
            return sum(abs(v) for v in samples) / len(samples)
        original = amplitude(source)
        self.assertGreater(original, 300)
        self.assertAlmostEqual(amplitude(output) / original, 1, delta=0.05)
        for t, active in ((0.25, False), (1, True), (1.75, False)):
            pixel = subprocess.check_output([
                "ffmpeg", "-v", "error", "-ss", str(t), "-i", str(output),
                "-frames:v", "1", "-vf", "crop=2:2:20:20", "-pix_fmt", "rgb24",
                "-f", "rawvideo", "-"], timeout=30)
            self.assertEqual(len(pixel), 12)
            if active:
                self.assertGreater(pixel[0], 200)
            else:
                self.assertLess(pixel[0], 30)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class ScriptPlanIntegration(Workspace):
    def test_script_to_video(self):
        self.assertTrue(produce([self.step("slate", "a.mp4", frames=24),
                                 self.step("slate", "b.mp4", frames=24, color="ff0000")]))
        scenes = [dict(text="Opening", source=str(self.root / "a.mp4"), frames=24),
                  dict(text="Ending", source=str(self.root / "b.mp4"), frames=24)]
        self.assertTrue(produce([self.step("script_plan", "plan.json", scenes=scenes,
                                           video_output=str(self.root / "final.mp4"),
                                           width=320, height=480)]))
        job = json.loads((self.root / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(job[0]["script"], ["Opening", "Ending"])
        self.assertTrue(produce(job))
        self.assertTrue((self.root / "final.mp4").is_file())
        scenes[0]["frames"] = 0
        with self.assertRaises(ValueError):
            produce([self.step("script_plan", "invalid.json", scenes=scenes,
                               video_output=str(self.root / "other.mp4"))])
        self.assertFalse((self.root / "invalid.json").exists())


@unittest.skipUnless(__import__("importlib.util", fromlist=["find_spec"]).find_spec("av")
                     and __import__("importlib.util", fromlist=["find_spec"]).find_spec("PIL")
                     and shutil.which("ffmpeg"), "PyAV, Pillow and FFmpeg required")
class PyAVIntegration(Workspace):
    def test_exact_frame(self):
        from PIL import Image
        source = self.root / "source.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=black:s=64x64:r=24:d=1", "-f", "lavfi", "-i",
                        "color=red:s=64x64:r=24:d=1", "-filter_complex",
                        "[0:v][1:v]concat=n=2:v=1:a=0", "-c:v", "libx264",
                        str(source)], check=True, timeout=30)
        for index, red in ((23, False), (24, True)):
            name = f"frame{index}.png"
            self.assertTrue(produce([self.step("pyav_frame", name,
                                               source=str(source), frame=index)]))
            with Image.open(self.root / name) as picture:
                self.assertEqual(picture.size, (64, 64))
                self.assertEqual(picture.getpixel((32, 32))[0] > 200, red)
        for index in (-1, True, 48):
            with self.assertRaises(ValueError):
                produce([self.step("pyav_frame", "invalid.png",
                                   source=str(source), frame=index)])
            self.assertFalse((self.root / "invalid.png").exists())


@unittest.skipUnless(__import__("importlib.util", fromlist=["find_spec"]).find_spec("scenedetect")
                     and shutil.which("ffmpeg"), "PySceneDetect and FFmpeg required")
class SceneDetectionIntegration(Workspace):
    def test_hard_cut(self):
        source = self.root / "source.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=black:s=320x240:r=24:d=2", "-f", "lavfi", "-i",
                        "color=white:s=320x240:r=24:d=2", "-filter_complex",
                        "[0:v][1:v]concat=n=2:v=1:a=0", "-c:v", "libx264",
                        str(source)], check=True, timeout=30)
        for name, options in (("default.json", {}), ("custom.json", dict(threshold=10, min_scene_len=12))):
            self.assertTrue(produce([self.step("scenes", name, source=str(source), **options)]))
            self.assertEqual(json.loads((self.root / name).read_text()), [[0, 48], [48, 96]])
        for options in (dict(threshold=0), dict(min_scene_len=0), dict(threshold=True)):
            with self.assertRaises(ValueError):
                produce([self.step("scenes", "invalid.json", source=str(source), **options)])
            self.assertFalse((self.root / "invalid.json").exists())


@unittest.skipUnless(__import__("importlib.util", fromlist=["find_spec"]).find_spec("opentimelineio")
                     and shutil.which("ffmpeg"), "OpenTimelineIO and FFmpeg required")
class OTIOIntegration(Workspace):
    def test_timeline_round_trip(self):
        import opentimelineio as ot
        source = self.root / "source clip.mp4"
        self.assertTrue(produce([self.step("slate", source, frames=48)]))
        clips = [dict(source=str(source), start=5, frames=12),
                 dict(source=str(source), start=20, frames=8)]
        self.assertTrue(produce([self.step("otio", "timeline.otio", clips=clips, fps=24)]))
        project = ot.adapters.read_from_file(str(self.root / "timeline.otio"))
        self.assertEqual(len(project.tracks), 1)
        track = project.tracks[0]
        self.assertEqual(track.kind, ot.schema.TrackKind.Video)
        self.assertEqual(len(track), 2)
        self.assertEqual(project.duration().to_frames(), 20)
        for clip, expected in zip(track, clips):
            self.assertEqual(clip.source_range.start_time.value, expected["start"])
            self.assertEqual(clip.source_range.duration.value, expected["frames"])
            self.assertEqual(clip.source_range.duration.rate, 24)
            self.assertEqual(clip.media_reference.target_url, source.as_uri())
        with self.assertRaises(ValueError):
            produce([self.step("otio", "invalid.otio", clips=[], fps=24)])
        self.assertFalse((self.root / "invalid.otio").exists())


@unittest.skipUnless(__import__("importlib.util", fromlist=["find_spec"]).find_spec("cv2")
                     and shutil.which("ffmpeg"), "OpenCV and FFmpeg required")
class OpenCVIntegration(Workspace):
    def test_quality_samples(self):
        source = self.root / "source.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=black:s=320x240:r=24:d=1", "-f", "lavfi", "-i",
                        "color=white:s=320x240:r=24:d=1", "-filter_complex",
                        "[0:v][1:v]concat=n=2:v=1:a=0", "-c:v", "libx264",
                        str(source)], check=True, timeout=30)
        self.assertTrue(produce([self.step("opencv", "samples.json",
                                           source=str(source), every=12)]))
        samples = json.loads((self.root / "samples.json").read_text())
        self.assertEqual([s["frame"] for s in samples], [0, 12, 24, 36])
        for sample in samples[:2]:
            self.assertLess(sample["brightness"], 5)
        for sample in samples[2:]:
            self.assertGreater(sample["brightness"], 250)
        for sample in samples:
            self.assertAlmostEqual(sample["laplacian_variance"], 0)
        with self.assertRaises(ValueError):
            produce([self.step("opencv", "invalid.json", source=str(source), every=0)])
        self.assertFalse((self.root / "invalid.json").exists())


@unittest.skipUnless(shutil.which("blender") and shutil.which("ffmpeg") and
                     shutil.which("ffprobe"), "Local Blender and FFmpeg required")
class BlenderIntegration(Workspace):
    def test_animated_render(self):
        script = self.root / "scene.py"
        script.write_text("""import bpy
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.render.resolution_x = 320
scene.render.resolution_y = 180
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 12
cube = bpy.data.objects['Cube']
cube.rotation_euler.z = 0
cube.keyframe_insert(data_path='rotation_euler', frame=1)
cube.rotation_euler.z = 1.57
cube.keyframe_insert(data_path='rotation_euler', frame=12)
""", encoding="utf-8")
        output = self.root / "animation.mp4"
        self.assertTrue(produce([self.step("blender", output, script=str(script), fps=24)]))
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
            "-show_streams", "-of", "json", str(output)], timeout=30))
        stream = probe["streams"][0]
        self.assertEqual((stream["width"], stream["height"]), (320, 180))
        self.assertEqual(int(stream["nb_read_frames"]), 12)
        self.assertEqual(stream["avg_frame_rate"], "24/1")


@unittest.skipUnless(sys.platform == "win32" and shutil.which("powershell.exe")
                     and os.getenv("SIGO_WHISPER_MODEL")
                     and __import__("importlib.util", fromlist=["find_spec"]).find_spec("faster_whisper"),
                     "Windows speech and explicit local Whisper model required")
class WhisperIntegration(Workspace):
    def test_offline_transcription(self):
        from unittest.mock import patch
        audio = self.root / "speech.wav"
        command = ("Add-Type -AssemblyName System.Speech; "
                   "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                   "$s.SetOutputToWaveFile($env:SIGO_TEST_WAV); "
                   "$s.Speak('This is a video production test.'); $s.Dispose()")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                       env=dict(os.environ, SIGO_TEST_WAV=str(audio)), check=True, timeout=60)
        with patch.dict(os.environ, {"HF_HUB_OFFLINE": "1"}):
            self.assertTrue(produce([self.step("whisper", "speech.srt", source=str(audio),
                model=os.environ["SIGO_WHISPER_MODEL"], language="en")]))
        result = (self.root / "speech.srt").read_text(encoding="utf-8").lower()
        self.assertIn("this is a video production test", result)
        self.assertRegex(result, r"\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class CaptionIntegration(Workspace):
    def check_captions(self, burn):
        source = self.root / "source.mp4"
        captions = self.root / "captions with spaces.srt"
        captions.write_text("1\n00:00:00,500 --> 00:00:01,500\nSIGO CAPTION\n\n", encoding="utf-8")
        self.assertTrue(produce([self.step("slate", source, frames=48, color="000000")]))
        clips = [dict(source=str(source), frames=48)]
        for name in ("captioned.mp4",):
            self.assertTrue(produce([self.step("edit", name, clips=clips,
                subtitles=str(captions), burn_subtitles=burn)]))
            output = self.root / name
            streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error",
                "-show_streams", "-of", "json", str(output)], timeout=30))["streams"]
            self.assertEqual(any(s["codec_type"] == "subtitle" for s in streams), not burn)
            for t, visible in ((0.25, False), (1, burn), (1.75, False)):
                pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(t),
                    "-i", str(output), "-frames:v", "1", "-pix_fmt", "gray",
                    "-f", "rawvideo", "-"], timeout=30)
                self.assertEqual(len(pixels), 640 * 360)
                self.assertEqual(max(pixels) > 150, visible)
        with self.assertRaises(ValueError):
            produce([self.step("edit", "invalid.mp4", clips=clips, burn_subtitles=True)])
        self.assertFalse((self.root / "invalid.mp4").exists())

    def test_soft_subtitles(self):
        self.check_captions(False)

    def test_burn_subtitles(self):
        if not supports_subtitle_burn():
            source = self.root / "source.mp4"
            captions = self.root / "captions.srt"
            captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nCaption\n")
            self.assertTrue(produce([self.step("slate", source, frames=24)]))
            with self.assertRaisesRegex(RuntimeError, "libass"):
                produce([self.step("edit", "unsupported.mp4",
                    clips=[dict(source=str(source), frames=24)],
                    subtitles=str(captions), burn_subtitles=True)])
            self.assertFalse((self.root / "unsupported.mp4").exists())
            self.skipTest("Burn-in unavailable: FFmpeg lacks subtitles/libass; rejection verified")
        self.check_captions(True)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class AutomaticCaptionPlanTests(Workspace):
    def test_plan(self):
        source = self.root / "source.mp4"
        voice = self.root / "voice.wav"
        model = self.root / "model"
        model.mkdir()
        source.touch()
        voice.touch()
        options = dict(scenes=[dict(text="Opening", source=str(source), frames=48)],
                       video_output=str(self.root / "final.mp4"), narration=str(voice),
                       whisper_model=str(model), captions_output=str(self.root / "captions.srt"),
                       burn_subtitles=True)
        self.assertTrue(produce([self.step("script_plan", "plan.json", **options)]))
        steps = json.loads((self.root / "plan.json").read_text())
        self.assertEqual([s["action"] for s in steps], ["whisper", "edit"])
        self.assertEqual(steps[0]["options"]["source"], str(voice.resolve(strict=True)))
        self.assertEqual(steps[1]["options"]["subtitles"], steps[0]["output"])
        self.assertTrue(steps[1]["options"]["burn_subtitles"])
        style = dict(color="FFFF00", bold=True, alignment=5)
        self.assertTrue(produce([self.step("script_plan", "styled.json", **dict(options, caption_style=style))]))
        self.assertEqual(json.loads((self.root / "styled.json").read_text())[1]["options"]["caption_style"], style)
        self.assertTrue(produce([self.step("script_plan", "animated.json", **dict(options, caption_animation="pop"))]))
        self.assertEqual(json.loads((self.root / "animated.json").read_text())[1]["options"]["caption_animation"], "pop")
        with self.assertRaises(ValueError):
            produce([self.step("script_plan", "bad-effect.json", **dict(options, caption_animation="unknown"))])
        self.assertFalse(steps[0]["options"]["word_level"])
        self.assertTrue(produce([self.step("script_plan", "words.json", **dict(options, word_level=True))]))
        self.assertTrue(json.loads((self.root / "words.json").read_text())[0]["options"]["word_level"])
        with self.assertRaises(ValueError):
            produce([self.step("script_plan", "invalid.json", **dict(options, narration=None))])
        self.assertFalse((self.root / "invalid.json").exists())


@unittest.skipUnless(sys.platform == "win32" and shutil.which("powershell.exe")
                     and shutil.which("ffmpeg") and shutil.which("ffprobe")
                     and os.getenv("SIGO_WHISPER_MODEL")
                     and __import__("importlib.util", fromlist=["find_spec"]).find_spec("faster_whisper"),
                     "Windows speech, FFmpeg and explicit local Whisper model required")
class AutomaticCaptionIntegration(Workspace):
    def test_narration_to_video(self):
        from unittest.mock import patch
        if not supports_subtitle_burn():
            self.skipTest("FFmpeg subtitles filter required")
        voice = self.root / "voice.wav"
        command = ("Add-Type -AssemblyName System.Speech; "
                   "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                   "$s.SetOutputToWaveFile($env:SIGO_TEST_WAV); "
                   "$s.Speak('This is a video production test.'); $s.Dispose()")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                       env=dict(os.environ, SIGO_TEST_WAV=str(voice)), check=True, timeout=60)
        source = self.root / "source.mp4"
        self.assertTrue(produce([self.step("slate", source, frames=240, color="000000")]))
        final = self.root / "final.mp4"
        captions = self.root / "captions.srt"
        self.assertTrue(produce([self.step("script_plan", "plan.json",
            scenes=[dict(text="Opening", source=str(source), frames=240)],
            video_output=str(final), width=640, height=360, narration=str(voice),
            whisper_model=os.environ["SIGO_WHISPER_MODEL"], captions_output=str(captions),
            burn_subtitles=True)]))
        with patch.dict(os.environ, {"HF_HUB_OFFLINE": "1"}):
            self.assertTrue(produce(json.loads((self.root / "plan.json").read_text())))
        self.assertIn("this is a video production test", captions.read_text(encoding="utf-8").lower())
        streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error",
            "-show_streams", "-of", "json", str(final)], timeout=30))["streams"]
        self.assertEqual({s["codec_type"] for s in streams}, {"video", "audio"})
        video = next(s for s in streams if s["codec_type"] == "video")
        self.assertEqual(int(video["nb_frames"]), 240)
        pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(final),
            "-vf", "fps=2", "-pix_fmt", "gray", "-f", "rawvideo", "-"], timeout=30)
        self.assertGreater(max(pixels), 150)


    def test_complete_animated_workflow(self):
        from unittest.mock import patch
        if not supports_subtitle_burn():
            self.skipTest("FFmpeg subtitles filter required")
        voice = self.root / "voice.wav"
        command = ("Add-Type -AssemblyName System.Speech; "
                   "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                   "$s.SetOutputToWaveFile($env:SIGO_TEST_WAV); "
                   "$s.Speak('This is a video production test.'); $s.Dispose()")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                       env=dict(os.environ, SIGO_TEST_WAV=str(voice)), check=True, timeout=60)
        music = self.root / "music.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=10", str(music)], check=True, timeout=30)
        first, second = self.root / "first.mp4", self.root / "second.mp4"
        self.assertTrue(produce([self.step("slate", first, frames=120, color="000000"),
                                 self.step("slate", second, frames=120, color="202020")]))
        final, captions = self.root / "final.mp4", self.root / "words.srt"
        self.assertTrue(produce([self.step("script_plan", "complete.json",
            scenes=[dict(text="Opening", source=str(first), frames=120),
                    dict(text="Closing", source=str(second), frames=120)],
            video_output=str(final), width=640, height=360, narration=str(voice),
            music=str(music), whisper_model=os.environ["SIGO_WHISPER_MODEL"],
            captions_output=str(captions), burn_subtitles=True, word_level=True,
            caption_style="highlight", caption_animation="pop")]))
        with patch.dict(os.environ, {"HF_HUB_OFFLINE": "1"}):
            self.assertTrue(produce(json.loads((self.root / "complete.json").read_text())))
        words = [block.splitlines()[-1] for block in captions.read_text(encoding="utf-8").strip().split("\n\n")]
        self.assertIn("this is a video production test", " ".join(words).lower())
        streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error",
            "-show_streams", "-of", "json", str(final)], timeout=30))["streams"]
        self.assertEqual({s["codec_type"] for s in streams}, {"video", "audio"})
        video = next(s for s in streams if s["codec_type"] == "video")
        audio = next(s for s in streams if s["codec_type"] == "audio")
        self.assertEqual(int(video["nb_frames"]), 240)
        self.assertEqual(audio["channels"], 2)
        pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(final),
            "-vf", "fps=12", "-pix_fmt", "gray", "-f", "rawvideo", "-"], timeout=30)
        self.assertGreater(max(pixels), 150)
        self.assertEqual(len(pixels), 120 * 640 * 360)

    def test_word_captions(self):
        import re
        from unittest.mock import patch
        voice = self.root / "words.wav"
        command = ("Add-Type -AssemblyName System.Speech; "
                   "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                   "$s.SetOutputToWaveFile($env:SIGO_TEST_WAV); "
                   "$s.Speak('This is a video production test.'); $s.Dispose()")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                       env=dict(os.environ, SIGO_TEST_WAV=str(voice)), check=True, timeout=60)
        with patch.dict(os.environ, {"HF_HUB_OFFLINE": "1"}):
            self.assertTrue(produce([self.step("whisper", "words.srt", source=str(voice),
                model=os.environ["SIGO_WHISPER_MODEL"], language="en", word_level=True)]))
        blocks = (self.root / "words.srt").read_text(encoding="utf-8").strip().split("\n\n")
        words = []
        previous = 0
        def milliseconds(value):
            h, m, s, ms = map(int, re.split("[:,]", value))
            return ((h * 60 + m) * 60 + s) * 1000 + ms
        for i, block in enumerate(blocks, 1):
            number, timing, word = block.splitlines()
            self.assertEqual(int(number), i)
            start, end = map(milliseconds, timing.split(" --> "))
            self.assertGreaterEqual(start, previous)
            self.assertGreater(end, start)
            previous = start
            self.assertEqual(len(word.split()), 1)
            words.append(word.lower())
        self.assertIn("this is a video production test", " ".join(words))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class StyledCaptionIntegration(Workspace):

    def test_portrait_caption_boundaries(self):
        import subprocess
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from sigo_production.media import supports_subtitle_burn

        if not supports_subtitle_burn():
            self.skipTest("FFmpeg libass unavailable")

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "black.mp4"
            captions = root / "captions.srt"
            output = root / "portrait.mp4"

            words = ["communicate", "sensations", "movements",
                     "WWWWWWWWWWWW", "Hi"]

            captions.write_text("\n\n".join(
                f"{i+1}\n00:00:0{i},000 --> 00:00:0{i+1},000\n{word}"
                for i, word in enumerate(words)
            ) + "\n", encoding="utf-8")

            self.assertTrue(produce([
                dict(action="slate", output=str(source),
                     options=dict(frames=120, fps=24,
                                  width=360, height=640, color="000000")),
                dict(action="edit", output=str(output),
                     options=dict(clips=[dict(source=str(source), frames=120)],
                                  fps=24, width=360, height=640,
                                  subtitles=str(captions),
                                  burn_subtitles=True,
                                  caption_style="shorts",
                                  caption_animation="pop"))
            ]))

            for i, word in enumerate(words):
                pixels = subprocess.check_output([
                    "ffmpeg", "-v", "error", "-ss", str(i+0.5),
                    "-i", str(output), "-frames:v", "1",
                    "-pix_fmt", "gray", "-f", "rawvideo", "-"
                ])
                self.assertEqual(len(pixels), 360*640)
                xs = [j % 360 for j, v in enumerate(pixels) if v > 150]
                self.assertTrue(xs, word)
                self.assertGreaterEqual(min(xs), 28, word)
                self.assertLess(max(xs), 332, word)
    def test_style_validation(self):
        from sigo_production.media import caption_force_style
        self.assertEqual(caption_force_style(dict(color="FF0000", bold=True)),
                         "PrimaryColour=&H000000FF,Bold=-1")
        for style in ({"font": "Arial':x"}, {"font_size": True}, {"alignment": 10},
                      {"color": "red"}, {"unknown": 1}):
            with self.assertRaises(ValueError):
                caption_force_style(style)

    def test_render_style(self):
        if not supports_subtitle_burn():
            self.skipTest("FFmpeg subtitles filter required")
        source = self.root / "black.mp4"
        captions = self.root / "caption.srt"
        captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nSIGO\n", encoding="utf-8")
        self.assertTrue(produce([self.step("slate", source, frames=24, color="000000")]))
        clips = [dict(source=str(source), frames=24)]
        style = dict(color="FF0000", font_size=40, bold=True, alignment=5, outline=0, shadow=0)
        self.assertTrue(produce([self.step("edit", "styled.mp4", clips=clips,
            subtitles=str(captions), burn_subtitles=True, caption_style=style)]))
        pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", "0.5",
            "-i", str(self.root / "styled.mp4"), "-frames:v", "1",
            "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], timeout=30)
        red = [i // 3 for i in range(0, len(pixels), 3)
               if pixels[i] > 150 and pixels[i+1] < 80 and pixels[i+2] < 80]
        self.assertGreater(len(red), 100)
        rows = [i // 640 for i in red]
        self.assertTrue(all(90 <= y < 270 for y in rows),
                        f'Red caption bounds: y={min(rows)}..{max(rows)}; centroid={sum(rows)/len(rows):.1f}; bytes={len(pixels)}')
        with self.assertRaises(ValueError):
            produce([self.step("edit", "invalid.mp4", clips=clips,
                subtitles=str(captions), caption_style=style)])
        self.assertFalse((self.root / "invalid.mp4").exists())


    def test_presets(self):
        from sigo_production.media import caption_force_style
        self.assertIn("Bold=-1", caption_force_style("shorts"))
        self.assertIn("PrimaryColour=&H0000FFFF", caption_force_style("highlight"))
        self.assertIn("Bold=0", caption_force_style("minimal"))
        with self.assertRaises(ValueError):
            caption_force_style("unknown")
        if not supports_subtitle_burn():
            self.skipTest("FFmpeg subtitles filter required")
        source = self.root / "black.mp4"
        captions = self.root / "caption.srt"
        captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nSIGO\n", encoding="utf-8")
        self.assertTrue(produce([self.step("slate", source, frames=24, color="000000")]))
        clips = [dict(source=str(source), frames=24)]
        results = {}
        for preset in ("shorts", "highlight", "minimal"):
            name = preset + ".mp4"
            self.assertTrue(produce([self.step("edit", name, clips=clips,
                subtitles=str(captions), burn_subtitles=True, caption_style=preset)]))
            pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", "0.5",
                "-i", str(self.root / name), "-frames:v", "1", "-pix_fmt", "rgb24",
                "-f", "rawvideo", "-"], timeout=30)
            self.assertEqual(len(pixels), 640 * 360 * 3)
            bright = [i // 3 for i in range(0, len(pixels), 3)
                      if pixels[i] > 150 and pixels[i+1] > 150]
            self.assertGreater(len(bright), 100)
            rows = [i // 640 for i in bright]
            if preset == "highlight":
                self.assertTrue(all(90 <= y < 270 for y in rows))
                self.assertGreater(sum(pixels[i*3+2] < 80 for i in bright), 100)
            else:
                self.assertGreater(sum(rows) / len(rows), 180)
            results[preset] = pixels
        self.assertNotEqual(results["shorts"], results["minimal"])


    def test_animation(self):
        if not supports_subtitle_burn():
            self.skipTest("FFmpeg subtitles filter required")
        source = self.root / "black.mp4"
        captions = self.root / "caption.srt"
        captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nSIGO\n", encoding="utf-8")
        self.assertTrue(produce([self.step("slate", source, frames=24, color="000000")]))
        clips = [dict(source=str(source), frames=24)]
        for effect in ("pop", "fade"):
            name = effect + ".mp4"
            self.assertTrue(produce([self.step("edit", name, clips=clips,
                subtitles=str(captions), burn_subtitles=True,
                caption_style="highlight", caption_animation=effect)]))
            def brightness(t):
                pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(t),
                    "-i", str(self.root / name), "-frames:v", "1", "-pix_fmt", "gray",
                    "-f", "rawvideo", "-"], timeout=30)
                self.assertEqual(len(pixels), 640 * 360)
                return sum(max(0, p-16) for p in pixels)
            early, middle, late = map(brightness, (0, 0.5, 0.95))
            self.assertGreater(middle, 10000)
            self.assertLess(early, middle * 0.85, (effect, early, middle))
            if effect == "fade":
                self.assertLess(late, middle * 0.85)
        with self.assertRaises(ValueError):
            produce([self.step("edit", "invalid.mp4", clips=clips,
                subtitles=str(captions), caption_animation="pop")])
        self.assertFalse((self.root / "invalid.mp4").exists())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class IntelligentEditingIntegration(Workspace):
    def test_selection_and_render(self):
        import importlib.util
        if not all(importlib.util.find_spec(m) for m in ("cv2", "scenedetect")):
            self.skipTest("Optional scene analysis dependencies required")
        good = self.root / "good.mp4"
        dark = self.root / "dark.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=320x180:rate=24:duration=2",
                        "-pix_fmt", "yuv420p", str(good)], check=True, timeout=30)
        produce([self.step("slate", dark, frames=48, color="000000")])
        output = self.root / "selected.mp4"
        options = dict(sources=[str(dark), str(good)], video_output=str(output),
                       target_frames=24, width=320, height=180)
        self.assertTrue(produce([self.step("select_plan", "selection.json", **options)]))
        plan = json.loads((self.root / "selection.json").read_text())
        clips = plan[-1]["options"]["clips"]
        self.assertEqual(sum(c["frames"] for c in clips), 24)
        self.assertTrue(all(Path(c["source"]) == good.resolve() for c in clips))
        self.assertTrue(produce(plan))
        count = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-count_frames", "-show_entries", "stream=nb_read_frames",
                    "-of", "csv=p=0", str(output)], text=True, timeout=30)
        self.assertEqual(int(count.strip()), 24)
        options.update(sources=[str(dark)], video_output=str(self.root / "bad.mp4"))
        with self.assertRaisesRegex(ValueError, "Insufficient qualified footage"):
            produce([self.step("select_plan", "bad.json", **options)])
        self.assertFalse((self.root / "bad.json").exists())



    def test_duplicate_and_duration_cap(self):
        import importlib.util
        if not all(importlib.util.find_spec(m) for m in ("cv2", "scenedetect")):
            self.skipTest("Optional scene analysis dependencies required")
        good = self.root / "original.mp4"
        duplicate = self.root / "duplicate.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=320x180:rate=24:duration=2",
                        "-pix_fmt", "yuv420p", str(good)], check=True, timeout=30)
        shutil.copyfile(good, duplicate)
        options = dict(sources=[str(good), str(duplicate)],
                       video_output=str(self.root / "result.mp4"),
                       target_frames=24, max_shot_frames=12, width=320, height=180)
        self.assertTrue(produce([self.step("select_plan", "baseline.json", **options)]))
        clips = json.loads((self.root / "baseline.json").read_text())[-1]["options"]["clips"]
        self.assertEqual([c["frames"] for c in clips], [12, 12])
        options["duplicate_distance"] = 8
        with self.assertRaisesRegex(ValueError, "Insufficient qualified footage"):
            produce([self.step("select_plan", "rejected.json", **options)])
        self.assertFalse((self.root / "rejected.json").exists())
        options["target_frames"] = 12
        self.assertTrue(produce([self.step("select_plan", "unique.json", **options)]))
        plan = json.loads((self.root / "unique.json").read_text())
        self.assertEqual(len(plan[-1]["options"]["clips"]), 1)
        self.assertTrue(produce(plan))



class SemanticPlanningTests(Workspace):
    def test_automatic_matching_and_duration(self):
        import wave
        sources = [self.root / name for name in ("moon.mp4", "rock.mp4", "neuron.mp4")]
        for source in sources:
            source.write_bytes(b"fixture")
        tags = self.root / "tags.json"
        tags.write_text(json.dumps([
            dict(source=str(source), frame=10, description=description)
            for source, description in zip(sources, ("moon craters", "rocks desert landscape", "neuron axon"))
        ]), encoding="utf-8")
        voice = self.root / "voice.wav"
        with wave.open(str(voice), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(8000)
            audio.writeframes(b"\x00\x00" * 24000)
        options = dict(tags=str(tags), beats=[dict(text=t) for t in
            ("The moon has craters.", "Rocks cover the desert landscape.", "A neuron has an axon.")],
            narration=str(voice), video_output=str(self.root / "out.mp4"), fps=30)
        self.assertTrue(produce([self.step("semantic_plan", "plan.json", **options)]))
        clips = json.loads((self.root / "plan.json").read_text())[-1]["options"]["clips"]
        self.assertEqual([Path(c["source"]) for c in clips], [p.resolve() for p in sources])
        self.assertEqual(sum(c["frames"] for c in clips), 90)
        options["beats"] = [dict(text="An elephant eats grass.")]
        with self.assertRaisesRegex(ValueError, "No unused matching footage"):
            produce([self.step("semantic_plan", "bad.json", **options)])
        self.assertFalse((self.root / "bad.json").exists())



    def test_speech_alignment(self):
        from sigo_production.semantic import aligned_beats
        captions = self.root / "words.srt"
        cues = "1\n00:00:00,100 --> 00:00:00,500\nMoon\n\n2\n00:00:01,200 --> 00:00:01,800\nRocks\n"
        captions.write_text(cues, encoding="utf-8")
        beats = [dict(text="Moon"), dict(text="Rocks")]
        self.assertEqual([b["frames"] for b in aligned_beats(beats, captions, 60, 30)], [36, 24])
        with self.assertRaisesRegex(ValueError, "transcript does not match"):
            aligned_beats([dict(text="Moon"), dict(text="Ocean")], captions, 60, 30)
        captions.write_text(cues.replace("00:00:01,200", "00:00:00,400"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "overlapping"):
            aligned_beats(beats, captions, 60, 30)
        captions.write_text(cues.replace("00:00:01,800", "00:00:03,000"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "outside narration"):
            aligned_beats(beats, captions, 60, 30)



class SemanticWorkflowTests(Workspace):
    def test_orchestration_and_failure(self):
        from unittest.mock import patch
        from sigo_production import workflow
        calls = []
        def tags(out, samples, model):
            calls.append("vision")
            out.write_text("[]")
        def whisper(out, *args, **kwargs):
            calls.append("whisper")
            out.write_text("captions")
        def plan(out, tags, beats, video_output, **kwargs):
            calls.append("plan")
            self.assertTrue(Path(tags).is_file())
            self.assertTrue(Path(kwargs["alignment_srt"]).is_file())
            out.write_text(json.dumps([dict(options=dict(clips=[]))]))
        def edit(out, **kwargs):
            calls.append("edit")
            self.assertTrue(Path(kwargs["subtitles"]).is_file())
            self.assertTrue(kwargs["burn_subtitles"])
            out.write_bytes(b"fixture")
        job = self.step("semantic_video", "final.mp4", samples=[], beats=[],
                        narration="voice.wav", whisper_model="model")
        with patch.object(workflow.media, "supports_subtitle_burn", return_value=True), \
             patch.object(workflow.vision, "vision_tags", side_effect=tags), \
             patch.object(workflow.adapters, "whisper", side_effect=whisper), \
             patch.object(workflow.semantic, "semantic_plan", side_effect=plan), \
             patch.object(workflow.media, "edit", side_effect=edit):
            self.assertTrue(produce([job]))
        self.assertEqual(calls, ["vision", "whisper", "plan", "edit"])
        self.assertEqual(list(self.root.iterdir()), [self.root / "final.mp4"])
        job["output"] = str(self.root / "failed.mp4")
        with patch.object(workflow.media, "supports_subtitle_burn", return_value=True), \
             patch.object(workflow.vision, "vision_tags", side_effect=ValueError("vision failed")), \
             patch.object(workflow.media, "edit") as render:
            with self.assertRaisesRegex(ValueError, "vision failed"):
                produce([job])
            render.assert_not_called()
        self.assertFalse((self.root / "failed.mp4").exists())



class FootageDiscoveryTests(unittest.TestCase):
    def test_scene_bounds(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from sigo_production.semantic import semantic_plan
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "source.mp4"
            source.touch()
            tags = root / "tags.json"
            tags.write_text(json.dumps([dict(source=str(source), frame=95,
                scene_start=50, scene_end=100, description="moon craters")]))
            plan = root / "plan.json"
            semantic_plan(plan, tags, [dict(text="Moon craters", frames=40)],
                          str(root / "final.mp4"), fps=30)
            clip = json.loads(plan.read_text())[-1]["options"]["clips"][0]
            self.assertEqual(clip["start"], 60)
            self.assertEqual(clip["frames"], 40)
            with self.assertRaises(ValueError):
                semantic_plan(root / "bad.json", tags,
                    [dict(text="Moon craters", frames=51)],
                    str(root / "bad.mp4"), fps=30)


class VisionCacheTests(unittest.TestCase):
    def test_cache_reuse_and_invalidation(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from sigo_production.vision import cached_description
        with TemporaryDirectory() as d:
            cache = Path(d) / "cache.sqlite"
            payload = dict(model="qwen3.5:4b", images=["first"])
            with patch("sigo_production.vision.describe", return_value="moon") as call:
                self.assertEqual(cached_description(payload, cache), "moon")
                self.assertEqual(cached_description(payload, cache), "moon")
                self.assertEqual(call.call_count, 1)
                cached_description(dict(payload, images=["changed"]), cache)
                cached_description(dict(payload, model="gemma3:4b"), cache)
                self.assertEqual(call.call_count, 3)


    def test_fallback(self):
        import json
        import importlib.util
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from sigo_production.vision import vision_tags
        if importlib.util.find_spec("cv2") is None:
            self.skipTest("Requires OpenCV")
        import cv2
        import numpy as np
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "source.png"
            cv2.imwrite(str(source), np.zeros((32, 32, 3), dtype=np.uint8))
            samples = [dict(source=str(source), frame=0)]
            models = []
            def fake(payload, cache):
                models.append(payload["model"])
                if payload["model"] == "qwen3.5:4b":
                    raise OSError("Simulated primary failure")
                self.assertNotIn("think", payload)
                return "fallback description"
            with patch("sigo_production.vision.cached_description", side_effect=fake):
                vision_tags(root / "tags.json", samples, fallback=True)
                self.assertEqual(models, ["qwen3.5:4b", "gemma3:4b"])
                self.assertEqual(json.loads((root / "tags.json").read_text())[0]["model"], "gemma3:4b")
                with self.assertRaises(OSError):
                    vision_tags(root / "bad.json", samples)
                self.assertFalse((root / "bad.json").exists())

