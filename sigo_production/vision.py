"""Explicit local Ollama vision requests for footage metadata."""
import base64
import hashlib
import sqlite3
from contextlib import closing
import json
from pathlib import Path
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def describe(payload):
    request = urllib.request.Request("http://127.0.0.1:11434/api/generate",
                data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=180) as response:
        result = json.load(response)
    description = result.get("response")
    if not isinstance(description, str) or not description.strip():
        raise ValueError("Empty vision response")
    return description.strip()


def cached_description(payload, cache):
    key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    if cache is None:
        return describe(payload)
    with closing(sqlite3.connect(str(cache))) as db:
        db.execute("CREATE TABLE IF NOT EXISTS vision_cache (key TEXT PRIMARY KEY, description TEXT NOT NULL)")
        row = db.execute("SELECT description FROM vision_cache WHERE key=?", (key,)).fetchone()
        if row:
            return row[0]
        description = describe(payload)
        db.execute("INSERT OR REPLACE INTO vision_cache VALUES (?,?)", (key, description))
        db.commit()
        return description


def vision_tags(out, samples, model="qwen3.5:4b", cache=None, fallback=False):
    import cv2
    if model not in ("qwen3.5:4b", "gemma3:4b"):
        raise ValueError("Expected qualified local vision model candidate")
    if not isinstance(samples, list) or not samples:
        raise ValueError("Expected nonempty samples")
    records = []
    for sample in samples:
        source = Path(sample["source"]).resolve(strict=True)
        index = sample["frame"]
        if type(index) is not int or index < 0:
            raise ValueError("Invalid frame index")
        cap = cv2.VideoCapture(str(source))
        try:
            cap.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = cap.read()
            if not ok:
                raise ValueError("Cannot read sample")
        finally:
            cap.release()
        h, w = frame.shape[:2]
        scale = min(1, 768 / max(h, w))
        frame = cv2.resize(frame, (max(1, round(w*scale)), max(1, round(h*scale))))
        ok, jpg = cv2.imencode(".jpg", frame)
        if not ok:
            raise ValueError("Cannot encode sample")
        payload = dict(model=model, stream=False, keep_alive="2m",
                       prompt="Describe only visible subjects and objects concisely. Do not invent details.",
                       images=[base64.b64encode(jpg.tobytes()).decode("ascii")],
                       options=dict(temperature=0, num_ctx=4096, num_predict=160))
        if model.startswith("qwen"):
            payload["think"] = False
        actual_model = model
        try:
            description = cached_description(payload, cache)
        except (OSError, ValueError):
            if not fallback or model != "qwen3.5:4b":
                raise
            actual_model = "gemma3:4b"
            payload["model"] = actual_model
            payload.pop("think", None)
            description = cached_description(payload, cache)
        record = dict(source=str(source), frame=index, model=actual_model,
                      description=description.strip())
        if "scene_start" in sample or "scene_end" in sample:
            a, b = sample["scene_start"], sample["scene_end"]
            if type(a) is not int or type(b) is not int or not 0 <= a <= index < b:
                raise ValueError("Invalid scene boundaries")
            record.update(scene_start=a, scene_end=b)
        records.append(record)
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
