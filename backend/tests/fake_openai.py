"""Atrapa OpenAI: Responses API (weryfikacja tematów przez GPT) i Image API (tła grafik)."""

import base64
import io
import json
import re

import httpx
from PIL import Image

VERIFICATION = '[{"nr": 1, "status": "potwierdzony", "note": "Artykuł istnieje i potwierdza dane."},' \
               ' {"nr": 2, "status": "niepotwierdzony", "note": "Nie znalazłem badania pod tym adresem."}]'
calls: list[dict] = []
image_calls: list[dict] = []
needs_verification = False
review_passed = True
forms: list[dict] = []
vision: list[dict] = []  # oceny wizualne: liczba obrazów i polecenie
VISUAL_REVIEW = {"score": 72, "summary": "Spójny styl, ale napis w scenie 2 ginie na jasnym tle.", "issues": [
    {"target": 2, "problem": "Napis ginie na jasnym tle.", "fix": "Ciemniejsze tło dolnej części kadru.",
     "prompt": "Dark moody espresso bar, low key light, empty lower third"},
    {"target": None, "problem": "Brak mocnego otwarcia.", "fix": "Zacznij od zbliżenia.", "prompt": ""},
    {"target": 9, "problem": "Poza zakresem.", "fix": "", "prompt": ""}]}


logo_shaded = False  # model graficzny oddał znak z gradientem zamiast płaskich kolorów


def _png(size: str, prompt: str) -> str:
    width, height = map(int, size.split("x"))
    buffer = io.BytesIO()
    image = Image.new("RGB", (width, height), (180, 140, 100))
    if "Flat vector artwork" in prompt:
        image.paste("white", (0, 0, width, height))
        shape = Image.linear_gradient("L").resize((400, 400)).convert("RGB") if logo_shaded else "#1F3A2E"
        image.paste(shape, (300, 300, 700, 700))
    image.save(buffer, "PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def handler(request: httpx.Request) -> httpx.Response:
    if request.headers.get("authorization") != "Bearer sk-openai-good":
        return httpx.Response(401, json={"error": {"message": "Incorrect API key"}})
    if request.url.path == "/v1/images/generations":
        if needs_verification:
            return httpx.Response(403, json={"error": {"message": "Your organization must be verified to use gpt-image-2.5-flare."}})
        body = json.loads(request.content)
        image_calls.append(body)
        return httpx.Response(200, json={"data": [{"b64_json": _png(body["size"], body["prompt"])}],
                                         "usage": {"input_tokens": 60, "output_tokens": 1600}})
    if request.url.path == "/v1/images/edits":  # obraz ze wzorcami stylu marki (multipart)
        content = request.read()
        field = lambda name: re.search(rb'name="' + name + rb'"\r\n\r\n([^\r]*)', content).group(1).decode()  # noqa: E731
        body = {"model": field(b"model"), "size": field(b"size"), "prompt": field(b"prompt"),
                "references": content.count(b'name="image[]"')}
        image_calls.append(body)
        return httpx.Response(200, json={"data": [{"b64_json": _png(body["size"], body["prompt"])}],
                                         "usage": {"input_tokens": 1200, "output_tokens": 1600}})
    body = json.loads(request.content)
    form = body.get("text", {}).get("format", {})
    if form.get("type") == "json_schema":
        from tests import fake_claude

        forms.append(body)
        if form["name"] == "zapisz_ocene_wizualna":
            content = body["input"][0]["content"]
            vision.append({"images": sum(1 for part in content if part["type"] == "input_image"),
                           "prompt": content[0]["text"]})
        answers = {"zapisz_szkic": fake_claude.DRAFT, "zapisz_kierunek": fake_claude.DIRECTION,
                   "zapisz_pomysly": fake_claude.IDEAS, "zapisz_sposob_opowiadania": fake_claude.WAYS,
                   "zapisz_tematy": fake_claude.TOPICS,
                   "zapisz_ocene_wizualna": VISUAL_REVIEW,
                   "zapisz_uwagi": {"notes": ["GPT: pierwsze zdanie ma być pytaniem."]}}
        answer = answers.get(form["name"]) or (
            {"passed": True, "score": 90, "summary": "Fakty sprawdzone w sieci.", "issues": []} if review_passed
            else {"passed": False, "score": 55, "summary": "Liczba bez źródła.", "issues": ["Podaj źródło liczby 90°C"]})
        return httpx.Response(200, json={
            "output": [{"type": "web_search_call", "id": "ws1", "status": "completed"},
                       {"type": "message", "content": [{"type": "output_text", "text": json.dumps(answer)}]}],
            "usage": {"input_tokens": 2000, "output_tokens": 300}})
    calls.append(request.read().decode())
    return httpx.Response(200, json={
        "output": [
            {"type": "web_search_call", "id": "ws1", "status": "completed"},
            {"type": "message", "content": [{"type": "output_text", "text": VERIFICATION, "annotations": []}]},
        ],
        "usage": {"input_tokens": 900, "output_tokens": 120},
    })
