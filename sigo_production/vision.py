"""Explicit local Ollama vision requests for footage metadata."""
import base64
import json
from pathlib import Path
import urllib.request


def vision_tags(out, samples, model="qwen3.5:4b"):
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
        request = urllib.request.Request("http://127.0.0.1:11434/api/generate",
                    data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=180) as response:
            result = json.load(response)
        description = result.get("response")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Empty vision response")
        records.append(dict(source=str(source), frame=index, model=model,
                            description=description.strip()))
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
