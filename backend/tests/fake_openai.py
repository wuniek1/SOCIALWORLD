"""Atrapa OpenAI Responses API: weryfikacja tematów przez GPT."""

import httpx

VERIFICATION = '[{"nr": 1, "status": "potwierdzony", "note": "Artykuł istnieje i potwierdza dane."},' \
               ' {"nr": 2, "status": "niepotwierdzony", "note": "Nie znalazłem badania pod tym adresem."}]'
calls: list[dict] = []


def handler(request: httpx.Request) -> httpx.Response:
    if request.headers.get("authorization") != "Bearer sk-openai-good":
        return httpx.Response(401, json={"error": {"message": "Incorrect API key"}})
    calls.append(request.read().decode())
    return httpx.Response(200, json={
        "output": [
            {"type": "web_search_call", "id": "ws1", "status": "completed"},
            {"type": "message", "content": [{"type": "output_text", "text": VERIFICATION, "annotations": []}]},
        ],
        "usage": {"input_tokens": 900, "output_tokens": 120},
    })
