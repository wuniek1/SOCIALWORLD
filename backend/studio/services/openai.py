"""Klient OpenAI (Responses API) z wyszukiwaniem w sieci. GPT weryfikuje to, co znalazł Claude."""

import httpx

from studio.services.ai import AIError, Completion

API = "https://api.openai.com/v1/responses"
MODEL = "gpt-6-astra"


class OpenAIError(AIError):
    """Błąd API OpenAI."""


def _explain(response: httpx.Response) -> str:
    if response.status_code in (401, 403):
        return "OpenAI odrzucił klucz. Sprawdź go w Integracjach."
    if response.status_code == 429:
        return "OpenAI chwilowo ogranicza zapytania albo skończyły się środki na koncie."
    if response.status_code >= 500:
        return "OpenAI jest chwilowo niedostępny. Spróbuj za chwilę."
    try:
        message = str(response.json().get("error", {}).get("message", "")).strip()
    except ValueError:
        message = ""
    return f"OpenAI odrzucił zapytanie (kod {response.status_code}){': ' + message if message else '.'}"


class OpenAIClient:
    def __init__(self, api_key: str, http: httpx.Client, model: str = MODEL):
        self._key = api_key
        self._http = http
        self._model = model

    def research(self, instructions: str, prompt: str, web_search: bool = True) -> Completion:
        payload = {"model": self._model, "instructions": instructions, "input": prompt}
        if web_search:
            payload["tools"] = [{"type": "web_search"}]
        try:
            response = self._http.post(API, json=payload, timeout=httpx.Timeout(300.0),
                                       headers={"Authorization": f"Bearer {self._key}"})
        except httpx.HTTPError as error:
            raise OpenAIError("Brak połączenia z OpenAI. Sprawdź internet.") from error
        if not response.is_success:
            raise OpenAIError(_explain(response), f"model: {self._model}\nstatus: {response.status_code}\n"
                                                  f"odpowiedź API: {response.text[:4000]}")
        body = response.json()
        output = body.get("output", [])
        text = "".join(part.get("text", "") for item in output if item.get("type") == "message"
                       for part in item.get("content", []) if part.get("type") == "output_text")
        usage = body.get("usage", {})
        searches = sum(1 for item in output if item.get("type") == "web_search_call")
        return Completion(text, self._model, usage.get("input_tokens", 0), usage.get("output_tokens", 0),
                          searches, provider="openai")
