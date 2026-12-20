"""Optional local inference. Only a typed camera proposal crosses this boundary."""
import http.client
import json
import math
import os
import re
import subprocess
from .errors import PrevisError

SYSTEM = """Act as a film director. Convert the request into a minimal shot adjustment.
Output a JSON object of changed values only. Keep unspecified properties unchanged.
Allowed keys: cut (warm, lonely or tense), lens (24..85 mm, shorter shows more landscape),
yaw (-30..30 degrees), pause (0..1.5 seconds of hesitation before contact, repair action only).
For a mood, consider cut and lens. If asked to keep the camera unchanged do not change
cut, yaw or lens. No other keys. No explanation. Return {} when unsupported."""


def grammar(data, stage):
    if not isinstance(data, dict) or set(data) - {"cut", "lens", "yaw", "pause"}:
        raise ValueError("Unexpected fields")
    parts = []
    if "cut" in data:
        if data["cut"] not in ("warm", "lonely", "tense"):
            raise ValueError("Unknown cut")
        parts.append(data["cut"])
    for name, low, high, pattern in [
        ("lens", 24, 85, "{}mm"), ("yaw", -30, 30, "yaw {}"), ("pause", 0, 1.5, "pause {}s")
    ]:
        if name not in data:
            continue
        value = data[name]
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError("Value outside allowed range")
        if name == "pause" and stage.get("action", "repair") != "repair":
            raise ValueError("Requires a repair shot")
        parts.append(pattern.format(round(value) if name == "yaw" else round(value, 2)))
    return ", ".join(parts)


def respect_locks(data, text):
    """Explicit camera/performance locks override model suggestions."""
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    if re.search(r"(鏡位|鏡頭|構圖).{0,6}(不動|不變|別動|不要改)|(?:保持|保留|固定).{0,6}(鏡位|鏡頭|構圖)|(?:keep|lock|preserve|don.t change).{0,15}(camera|framing)", text, re.I):
        data = {k: v for k, v in data.items() if k not in ("cut", "lens", "yaw")}
    if re.search(r"(停頓|表演|動作).{0,5}(不動|不變)|(?:keep|lock|preserve).{0,12}(timing|pause|performance)", text, re.I):
        data = {k: v for k, v in data.items() if k != "pause"}
    return data


def interpret(stage, text):
    if stage is None:
        raise PrevisError("Select a stage shot", "AI direction requires a stage.", status=422)
    data = local_json(SYSTEM, {"stage": stage, "request": text})
    try:
        return grammar(respect_locks(data, text), stage)
    except (TypeError, ValueError, OverflowError) as exc:
        raise PrevisError("Invalid direction", "Try a simpler request", status=422) from exc


def local_json(system, payload, tokens=256):
    request = {
        "model": os.getenv("PREVIS_LOCAL_MODEL", "main"),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}
        ],
        "temperature": 0, "max_tokens": tokens,
        "response_format": {"type": "json_object"},
        "chat_template_kwargs": {"enable_thinking": False}
    }
    conn = None
    try:
        cli = os.getenv("PREVIS_LOCAL_CLI")
        if cli:
            if not os.path.isabs(cli):
                raise ValueError("Use an absolute path to the trusted local CLI")
            result = subprocess.run([cli, "-m", request["model"], "--json", "-t", str(tokens), "-s", system],
                                    input=request["messages"][1]["content"], text=True, capture_output=True,
                                    timeout=110, check=True)
            return json.loads(result.stdout)
        conn = http.client.HTTPConnection("127.0.0.1", int(os.getenv("PREVIS_LOCAL_PORT", "8800")), timeout=60)
        conn.request("POST", "/v1/chat/completions", json.dumps(request).encode(),
                     {"Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Local inference failed")
        content = json.loads(response.read(65536))["choices"][0]["message"]["content"]
        return json.loads(content)
    except (subprocess.SubprocessError, OSError, http.client.HTTPException, TypeError, KeyError, IndexError, ValueError, OverflowError) as exc:
        raise PrevisError("Local proposal unavailable",
                          "Check the local model and its response format, or remove ai: and use a shot command.",
                          status=422) from exc
    finally:
        if conn:
            conn.close()
