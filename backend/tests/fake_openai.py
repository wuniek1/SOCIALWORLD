"""Atrapa OpenAI: Responses API (weryfikacja tematów przez GPT) i Image API (tła grafik)."""

import base64
import io
import json

import httpx
from PIL import Image

VERIFICATION = '[{"nr": 1, "status": "potwierdzony", "note": "Artykuł istnieje i potwierdza dane."},' \
               ' {"nr": 2, "status": "niepotwierdzony", "note": "Nie znalazłem badania pod tym adresem."}]'
calls: list[dict] = []
image_calls: list[dict] = []
needs_verification = False


def _png(size: str) -> str:
    width, height = map(int, size.split("x"))
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (180, 140, 100)).save(buffer, "PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def handler(request: httpx.Request) -> httpx.Response:
    if request.headers.get("authorization") != "Bearer sk-openai-good":
        return httpx.Response(401, json={"error": {"message": "Incorrect API key"}})
    if request.url.path == "/v1/images/generations":
        if needs_verification:
            return httpx.Response(403, json={"error": {"message": "Your organization must be verified to use gpt-image-2.5-flare."}})
        body = json.loads(request.content)
        image_calls.append(body)
        return httpx.Response(200, json={"data": [{"b64_json": _png(body["size"])}],
                                         "usage": {"input_tokens": 60, "output_tokens": 1600}})
    calls.append(request.read().decode())
    return httpx.Response(200, json={
        "output": [
            {"type": "web_search_call", "id": "ws1", "status": "completed"},
            {"type": "message", "content": [{"type": "output_text", "text": VERIFICATION, "annotations": []}]},
        ],
        "usage": {"input_tokens": 900, "output_tokens": 120},
    })
