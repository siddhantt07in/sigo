"""Windows CDP smoke test; not a production sandbox verifier."""
import ipaddress
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler

def main():
    browser = Path(sys.argv[1]).resolve(strict=True)
    # Keep evidence in a fresh profile; never reuse a personal profile.
    profile = Path(tempfile.mkdtemp(prefix="sigo-cdp-"))
    child = subprocess.Popen([str(browser), "--headless=new",
        "--user-data-dir=" + str(profile), "--remote-debugging-address=127.0.0.1",
        "--remote-debugging-port=0", "about:blank"])
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                lines = (profile / "DevToolsActivePort").read_text().splitlines()
                port = int(lines[0])
                if not 1 <= port <= 65535:
                    raise ValueError("invalid port")
                opener = build_opener(ProxyHandler({}))
                with opener.open(f"http://127.0.0.1:{port}/json/version", timeout=2) as response:
                    info = json.load(response)
                endpoint = urlsplit(info["webSocketDebuggerUrl"])
                if (endpoint.scheme != "ws" or not ipaddress.ip_address(endpoint.hostname).is_loopback
                    or endpoint.port != port or endpoint.path != lines[1]):
                    raise RuntimeError("endpoint mismatch")
                print("CDP DISCOVERY PASS:", info["Browser"])
                print("PROFILE:", profile)
                return
            except (OSError, IndexError, ValueError):
                time.sleep(0.2)
        raise RuntimeError("CDP discovery timed out")
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=10)

if __name__ == "__main__":
    main()
