"""Run reviewed local renderer projects with normal Chromium protections."""
from contextlib import contextmanager
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def chrome_args(args, profile):
    # The supported renderers supply flags that relax Chromium defaults.
    # Forward only the transport and rendering options needed for local capture.
    allowed = {"--remote-debugging-pipe", "--remote-debugging-port=0", "--no-first-run",
               "--mute-audio", "--hide-scrollbars", "--force-color-profile=srgb",
               "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
               "--disable-backgrounding-occluded-windows", "--enable-automation",
               "--disable-dev-shm-usage", "--disable-gpu", "--version"}
    return ["--headless=new", f"--user-data-dir={profile}",
            *(arg for arg in args if arg in allowed)]


@contextmanager
def guarded_browser(browser):
    if sys.platform not in ("linux", "darwin"):
        raise RuntimeError("Guarded browser rendering requires Linux or macOS")
    executable = browser or shutil.which("chromium") or shutil.which("google-chrome")
    if not executable:
        raise RuntimeError("Specify a local sandbox-capable Chromium executable")
    binary = Path(executable).resolve(strict=True)
    with TemporaryDirectory() as directory:
        root = Path(directory)
        try:
            check = subprocess.run([binary, *chrome_args([], root / "probe"),
                                    "--dump-dom", "about:blank"], capture_output=True,
                                   timeout=30, check=True)
            if b"<html" not in check.stdout:
                raise RuntimeError("Chromium preflight returned no document")
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError("Sandboxed Chromium unavailable, rendering stopped") from exc
        launch = root / "chrome"
        command = shlex.join([sys.executable, "-I", str(Path(__file__).resolve()),
                              str(binary), directory])
        launch.write_text(f'#!/bin/sh\nexec {command} "$@"\n', encoding="utf-8")
        launch.chmod(0o700)
        yield launch


if __name__ == "__main__":
    import tempfile
    binary, root, *args = sys.argv[1:]
    profile = tempfile.mkdtemp(dir=root)
    os.execv(binary, [binary, *chrome_args(args, profile)])
