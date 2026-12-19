"""Local, sequential production jobs with explicitly registered adapters."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from . import adapters, media, planner, selection, vision, semantic, workflow, discovery


def builtins():
    return {
        "discover_samples": discovery.discover_samples, "semantic_video": workflow.semantic_video, "semantic_plan": semantic.semantic_plan, "vision_tags": vision.vision_tags, "select_plan": selection.select_plan, "script_plan": planner.script_plan, "slate": media.slate, "edit": media.edit, "inspect": media.inspect,
        "pyav_frame": adapters.pyav_frame, "moviepy_overlay": adapters.moviepy_overlay, "auto_editor": adapters.auto_editor, "otio": media.otio, "opencv": adapters.opencv, "scenes": adapters.scenes,
        "blender": adapters.blender, "hyperframes": adapters.hyperframes,
        "remotion": adapters.remotion, "piper": adapters.piper, "whisper": adapters.whisper,
    }


def produce(steps, plugins=None):
    """Run a list of trusted steps. False means an inspection failed its requirements."""
    registry = builtins()
    if plugins:
        if registry.keys() & plugins.keys():
            raise ValueError("Plugin name conflicts with a built-in")
        registry.update(plugins)
    if not isinstance(steps, list) or not steps:
        raise ValueError("Expected a nonempty array of steps")
    jobs = []
    paths = set()
    for step in steps:
        action, path = step["action"], Path(step["output"]).absolute()
        if action not in registry:
            raise ValueError(f"Unknown action: {action}")
        if path.exists() or path.is_symlink() or path.resolve() in paths:
            raise FileExistsError(f"Output already exists or is repeated: {path}")
        paths.add(path.resolve())
        jobs.append((registry[action], path, step.get("options", {})))

    for adapter, path, options in jobs:
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp) / path.name
            passed = adapter(staged, **options)
            if staged.is_symlink() or not staged.is_file() or not staged.stat().st_size:
                raise ValueError(f"No data produced for {path}")
            # Publish only complete files, without replacing a concurrent writer.
            path.hardlink_to(staged)
        if passed is False:
            return False
    return True


def main():
    parser = argparse.ArgumentParser(description="Run a trusted local SIGO JSON job")
    parser.add_argument("job", type=Path)
    args = parser.parse_args()
    try:
        return 0 if produce(json.loads(args.job.read_text(encoding="utf-8"))) else 1
    except Exception as exc:
        print(f"SIGO production: {exc}", file=sys.stderr)
        return 2
