"""Atrapy Higgsfield (klipy wideo), Recraft (znaki SVG) i ElevenLabs (lektor, muzyka, głosy). Pliki tworzy prawdziwy ffmpeg."""

import base64
import io
import json
import subprocess
from functools import cache

import httpx
from PIL import Image

from studio.services import montage

CLIP_HOST = "cdn.higgsfield.test"
STORAGE_HOST = "storage.higgsfield.test"
uploads: list[dict] = []
CHAR_SECONDS = 0.05
higgsfield_calls: list[dict] = []
elevenlabs_calls: list[dict] = []
recraft_calls: list[dict] = []
recraft_balance = {"credits": 1000}
clip_state = {"result": "completed"}  # completed | nsfw | broke (402)
music_state = {"paid_plan": True}
estimate_answer = {"usd": 0.36}


@cache
def clip_bytes() -> bytes:
    return subprocess.run([montage.ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i",
                           "testsrc=duration=3:size=360x640:rate=24", "-pix_fmt", "yuv420p", "-f", "mp4",
                           "-movflags", "frag_keyframe+empty_moov", "pipe:1"], capture_output=True, check=True).stdout


def photo() -> bytes:
    """Zdjęcie PNG, np. wzorzec stylu marki."""
    buffer = io.BytesIO()
    Image.new("RGB", (600, 400), (200, 150, 90)).save(buffer, "PNG")
    return buffer.getvalue()


@cache
def tone(seconds: float) -> bytes:
    return subprocess.run([montage.ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i",
                           f"sine=f=220:duration={seconds}", "-f", "mp3", "pipe:1"], capture_output=True,
                          check=True).stdout


def higgsfield(request: httpx.Request) -> httpx.Response:
    if request.url.host == CLIP_HOST:
        return httpx.Response(200, content=clip_bytes())
    if request.url.host == STORAGE_HOST:
        assert "authorization" not in request.headers  # klucz nie trafia do magazynu plików
        uploads.append({"type": request.headers["content-type"], "size": len(request.content)})
        return httpx.Response(200)
    if request.headers.get("authorization") != "Key hf-id:hf-secret":
        return httpx.Response(401, json={"detail": "Invalid credentials"})
    path = request.url.path
    if path.startswith("/estimate/"):
        return httpx.Response(200, json=estimate_answer)
    if path == "/files/generate-upload-url":
        name = f"kadr-{len(uploads) + 1}.png"
        return httpx.Response(200, json={"upload_url": f"https://{STORAGE_HOST}/up/{name}?sig=x",
                                         "public_url": f"https://{STORAGE_HOST}/{name}",
                                         "content_type": json.loads(request.content)["content_type"],
                                         "upload_headers": {"Content-Type": "image/png",
                                                            "x-amz-tagging": "retention=temporary"}})
    if path.startswith("/requests/"):
        if clip_state["result"] == "nsfw":
            return httpx.Response(200, json={"status": "nsfw", "request_id": "r1", "error": None})
        return httpx.Response(200, json={"status": "completed", "request_id": "r1",
                                         "video": {"url": f"https://{CLIP_HOST}/clip.mp4"}})
    if clip_state["result"] == "broke":
        return httpx.Response(402, json={"detail": "Insufficient balance"})
    higgsfield_calls.append({"model": path.strip("/"), "body": json.loads(request.content),
                             "idempotency": request.headers.get("idempotency-key")})
    return httpx.Response(200, json={"status": "queued", "request_id": "r1"})


def recraft(request: httpx.Request) -> httpx.Response:
    if request.headers.get("authorization") != "Bearer recraft-good":
        return httpx.Response(401, text="request unauthorized")
    if request.url.path == "/v1/users/me":
        return httpx.Response(200, json=recraft_balance)
    recraft_calls.append(order := json.loads(request.content))
    svg = ('<?xml version="1.0" encoding="UTF-8"?><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2048 2048">'
           '<path d="M0 0h2048v2048H0z" fill="rgb(255,255,255)"/><path d="M400 400h1200v1200H400z" fill="rgb(33,60,48)"/></svg>')
    return httpx.Response(200, json={"credits": 80 * order["n"],
                                     "data": [{"b64_json": base64.b64encode(svg.encode()).decode()}] * order["n"]})


def elevenlabs(request: httpx.Request) -> httpx.Response:
    key = request.headers.get("xi-api-key")
    if key == "el-no-voices":
        return httpx.Response(401, json={"detail": {"status": "missing_permissions", "message":
                                                    "The API key you used is missing the permission voices_read."}})
    if key != "el-good-key":
        return httpx.Response(400, json={"detail": {"status": "invalid_api_key", "message": "Invalid API key"}})
    path = request.url.path
    if path == "/v1/voices":
        return httpx.Response(200, json={"voices": [{"voice_id": "v-ola", "name": "Ola", "labels": {"accent": "polski"}},
                                                    {"voice_id": "v-adam", "name": "Adam", "labels": {}}]})
    body = json.loads(request.content)
    elevenlabs_calls.append({"path": path, "body": body})
    if path == "/v1/music" and not music_state["paid_plan"]:
        return httpx.Response(402, json={"detail": {"type": "payment_required", "code": "paid_plan_required",
                                                    "message": "Music API is not available for free users.",
                                                    "status": "limited_access"}})
    if path == "/v1/music":
        return httpx.Response(200, content=tone(round(body["music_length_ms"] / 1000, 1)))
    text = body["text"]
    times = [round(i * CHAR_SECONDS, 3) for i in range(len(text))]
    return httpx.Response(200, json={
        "audio_base64": base64.b64encode(tone(round(len(text) * CHAR_SECONDS, 1))).decode(),
        "alignment": {"characters": list(text), "character_start_times_seconds": times,
                      "character_end_times_seconds": [t + CHAR_SECONDS for t in times]}})
