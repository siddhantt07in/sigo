"""Frame-based editing and interchange. The project frame rate is an integer."""
import math
from fractions import Fraction
from pathlib import Path
import subprocess
import shutil
from tempfile import TemporaryDirectory

from sigo import review, check_requirements


def run(*args, text=None, env=None, cwd=None):
    subprocess.run([str(arg) for arg in args], input=text, encoding="utf-8", env=env, cwd=cwd,
                   stdout=subprocess.DEVNULL, check=True, timeout=1800)


def encode(out, *args, cwd=None):
    run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n", *args,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out, cwd=cwd)


def positive(value):
    if type(value) is not int or value <= 0:
        raise ValueError("Expected a positive integer")
    return value


def size(width, height):
    if positive(width) % 2 or positive(height) % 2:
        raise ValueError("Use even dimensions for yuv420p")
    return f"{width}:{height}"


def slate(out, frames, fps=24, width=640, height=360, color="101c30"):
    """Generate a solid background from a six-digit RGB value."""
    import re
    if not re.fullmatch("[0-9a-fA-F]{6}", color):
        raise ValueError("Expected six RGB hex digits")
    dims = size(width, height).replace(":", "x")
    encode(out, "-f", "lavfi", "-i", f"color=c=0x{color}:s={dims}:r={positive(fps)}",
           "-frames:v", positive(frames))


def timeline(clips, fps):
    positive(fps)
    if not clips:
        raise ValueError("Timeline needs at least one clip")
    for clip in clips:
        start = clip.get("start", 0)
        if type(start) is not int or start < 0:
            raise ValueError("Invalid start frame")
        yield Path(clip["source"]).resolve(strict=True), start, positive(clip["frames"])


def supports_subtitle_burn():
    filters = subprocess.check_output(["ffmpeg", "-hide_banner", "-filters"],
                                      text=True, timeout=30)
    return any(len(line.split()) >= 2 and line.split()[1] == "subtitles"
               for line in filters.splitlines())


def caption_force_style(style):
    """Translate a restricted style object to libass override fields."""
    import re
    presets = {
        "shorts": dict(font_size=32, color="FFFFFF", bold=True, outline=3,
                       outline_color="000000", shadow=0, alignment=2, margin_v=45),
        "highlight": dict(font_size=36, color="FFFF00", bold=True, outline=3,
                          outline_color="000000", shadow=0, alignment=5),
        "minimal": dict(font_size=22, color="FFFFFF", bold=False, outline=1,
                        shadow=0, alignment=2, margin_v=20),
    }
    if isinstance(style, str):
        if style not in presets:
            raise ValueError("Unknown caption preset")
        style = presets[style]
    if not isinstance(style, dict):
        raise ValueError("Caption style must be an object or preset name")
    fields = []
    for key, value in style.items():
        if key == "font":
            if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9 _-]{1,64}", value):
                raise ValueError("Invalid caption font")
            fields.append(f"FontName={value}")
        elif key in ("color", "outline_color"):
            if not isinstance(value, str) or not re.fullmatch(r"[0-9A-Fa-f]{6}", value):
                raise ValueError("Expected six RGB hex digits")
            ass = value[4:6] + value[2:4] + value[:2]
            fields.append(f"{'PrimaryColour' if key == 'color' else 'OutlineColour'}=&H00{ass.upper()}")
        elif key == "bold":
            if type(value) is not bool:
                raise ValueError("Expected boolean bold")
            fields.append(f"Bold={-1 if value else 0}")
        elif key in ("font_size", "outline", "shadow", "margin_v", "alignment"):
            name, low, high = {"font_size": ("FontSize", 1, 200),
                "outline": ("Outline", 0, 20), "shadow": ("Shadow", 0, 20),
                "margin_v": ("MarginV", 0, 200), "alignment": ("Alignment", 1, 9)}[key]
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"Invalid caption {key}")
            # libass force_style uses legacy SSA alignment values, not ASS keypad values.
            if key == "alignment":
                value = {1: 1, 2: 2, 3: 3, 4: 9, 5: 10, 6: 11,
                         7: 5, 8: 6, 9: 7}[value]
            fields.append(f"{name}={value}")
        else:
            raise ValueError(f"Unknown caption style field: {key}")
    return ",".join(fields)


def edit(out, clips, fps=24, width=640, height=360, narration=None, subtitles=None,
         gain_db=0, music=None, music_gain_db=-18, burn_subtitles=False, caption_style=None, caption_animation=None):
    """Conform to the project clock before applying half-open frame ranges."""
    if type(burn_subtitles) is not bool or (burn_subtitles and not subtitles):
        raise ValueError("Burn-in requires a subtitle file and boolean option")
    if caption_style is not None and not burn_subtitles:
        raise ValueError("Caption style requires burn-in")
    if caption_animation not in (None, "pop", "fade"):
        raise ValueError("Unknown caption animation")
    if caption_animation is not None and not burn_subtitles:
        raise ValueError("Caption animation requires burn-in")
    style = caption_force_style(caption_style) if caption_style is not None else ""
    dims = size(width, height)
    args, filters, labels = [], [], []
    total = 0
    for i, (source, start, frames) in enumerate(timeline(clips, fps)):
        args.extend(["-i", source])
        filters.append(
            f"[{i}:V:0]fps={fps},trim=start_frame={start}:end_frame={start+frames},"
            f"setpts=PTS-STARTPTS,scale={dims}:force_original_aspect_ratio=decrease,"
            f"pad={dims}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{i}]")
        labels.append(f"[v{i}]")
        total += frames
    n = len(labels)
    filters.append("".join(labels) + f"concat=n={n}:v=1:a=0[cut]")
    mapping = ["-map", "[cut]"]
    if type(gain_db) not in (int, float) or not math.isfinite(gain_db):
        raise ValueError("Expected a finite narration gain in dB")
    if gain_db and not narration:
        raise ValueError("Narration gain needs an audio source")
    if type(music_gain_db) not in (int, float) or not math.isfinite(music_gain_db):
        raise ValueError("Expected a finite music gain in dB")
    if music:
        audio_labels = []
        for source, gain in ((narration, gain_db), (music, music_gain_db)):
            if source:
                args.extend(["-i", Path(source).resolve(strict=True)])
                label = f"a{n}"
                filters.append(f"[{n}:a:0]aresample=48000,aformat=channel_layouts=stereo,"
                               f"asetpts=PTS-STARTPTS,volume={gain}dB,apad,"
                               f"atrim=duration={total / fps}[{label}]")
                audio_labels.append(f"[{label}]")
                n += 1
        filters.append("".join(audio_labels) +
                       f"amix=inputs={len(audio_labels)}:normalize=0,"
                       "alimiter=limit=0.95:level=0:latency=1[mix]")
        mapping.extend(["-map", "[mix]", "-c:a", "aac"])
    elif narration:
        args.extend(["-i", Path(narration).resolve(strict=True)])
        mapping.extend(["-map", f"{n}:a:0", "-af", f"volume={gain_db}dB,apad", "-c:a", "aac"])
        n += 1
    if subtitles and not burn_subtitles:
        args.extend(["-i", Path(subtitles).resolve(strict=True)])
        mapping.extend(["-map", f"{n}:s:0", "-c:s", "mov_text"])
    if burn_subtitles:
        if not supports_subtitle_burn():
            raise RuntimeError("Caption burn-in requires FFmpeg with the subtitles (libass) filter")
        source = Path(subtitles).resolve(strict=True)
        if source.suffix.lower() != ".srt":
            raise ValueError("Burn-in requires an SRT file")
        # Use a fixed relative filename to avoid FFmpeg filter path escaping.
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "captions.srt"
            if caption_animation is None:
                shutil.copyfile(source, target)
            else:
                import re
                content = source.read_text(encoding="utf-8-sig")
                tag = (r"{\fscx75\fscy75\t(0,120,\fscx100\fscy100)}"
                       if caption_animation == "pop" else r"{\fad(100,100)}")
                # Reject existing override markup in animated input.
                if "{" in content or "}" in content or "\\" in content or "<" in content:
                    raise ValueError("Animated captions require plain SRT text")
                blocks = re.split(r"\n\s*\n", content.strip())
                events = []
                def timestamp(value):
                    h, m, s, ms = map(int, re.split("[:,]", value.strip()))
                    return f"{h}:{m:02d}:{s:02d}.{ms // 10:02d}"
                for i, block in enumerate(blocks):
                    lines = block.splitlines()
                    if len(lines) < 3 or not lines[0].isdigit() or "-->" not in lines[1]:
                        raise ValueError("Invalid SRT cue")
                    start, end = map(timestamp, lines[1].split("-->"))
                    # Conservative portrait font cap; actual glyph bounds require render QA.
                    cue_tag = tag
                    if width < height:
                        longest = max(len(line) for line in lines[2:])
                        font_size = next((int(v.split("=")[1]) for v in style.split(",") if v.startswith("FontSize=")), 20)
                        available = 288 * width / height * 0.80 - 8
                        cap = max(1, int(available / max(1, longest)))
                        try:
                            from PIL import ImageFont
                            fields = dict(v.split("=", 1) for v in style.split(",") if "=" in v)
                            if fields.get("FontName", "Arial").lower() == "arial":
                                name = "arialbd.ttf" if fields.get("Bold") == "-1" else "arial.ttf"
                                font = ImageFont.truetype(name, font_size * 4)
                                measured = max(
                                    max(font.getlength(line), font.getbbox(line)[2] - font.getbbox(line)[0])
                                    for line in lines[2:]
                                ) / 4
                                cap = max(1, int(font_size * available / max(1, measured)))
                        except (ImportError, OSError):
                            pass
                        cue_tag = r"{\fs" + str(min(font_size, cap)) + "}" + tag
                    events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,," + cue_tag + r"\N".join(lines[2:]))
                target = Path(tmp) / "captions.ass"
                # Match the script canvas to the output aspect ratio.
                play_x = max(1, round(288 * width / height))
                margin = max(1, round(play_x * 0.08))
                header = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {play_x}\nPlayResY: 288\nWrapStyle: 0\n"
                          "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                          f"Style: Default,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,{margin},{margin},10,1\n"
                          "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
                target.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
            override = f":force_style='{style}'" if style else ""
            filters.append(f"[cut]subtitles=filename={target.name}{override}[captioned]")
            mapping[1] = "[captioned]"
            encode(out.resolve(), *args, "-filter_complex", ";".join(filters),
                   *mapping, "-t", total / fps, "-r", fps, cwd=tmp)
    else:
        encode(out, *args, "-filter_complex", ";".join(filters), *mapping,
               "-t", total / fps, "-r", fps)
    count = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "V:0", "-show_entries",
        "stream=nb_frames", "-of", "csv=p=0", out], text=True, timeout=30)
    if int(count) != total:
        raise ValueError("Rendered frame count differs from timeline. Check source ranges.")


def otio(out, clips, fps=24):
    import opentimelineio as ot
    track = ot.schema.Track(kind=ot.schema.TrackKind.Video)
    for source, start, frames in timeline(clips, fps):
        track.append(ot.schema.Clip(
            name=source.name, media_reference=ot.schema.ExternalReference(target_url=source.as_uri()),
            source_range=ot.opentime.range_from_start_end_time(
                ot.opentime.RationalTime(start, fps), ot.opentime.RationalTime(start + frames, fps))))
    project = ot.schema.Timeline(name=out.stem)
    project.tracks.append(track)
    ot.adapters.write_to_file(project, str(out), adapter_name="otio_json")


def inspect(out, source, **requirements):
    import json
    if "fps" in requirements:
        requirements["fps"] = Fraction(str(requirements["fps"]))
    report = review(source)
    report["requirements"] = check_requirements(report, **requirements)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report["requirements"]["passed"]
