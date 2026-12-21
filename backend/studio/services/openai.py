"""Klient OpenAI: Responses API z wyszukiwaniem (GPT weryfikuje tematy) i Image API (tła grafik)."""

import base64
import binascii

import httpx

from studio.services.ai import AIError, Completion

API = "https://api.openai.com/v1/responses"
IMAGES_API = "https://api.openai.com/v1/images/generations"
MODEL = "gpt-6.3-astra"
IMAGE_MODEL = "gpt-image-2.5-flare"


class OpenAIError(AIError):
    """Błąd API OpenAI."""


def _explain(response: httpx.Response) -> str:
    try:
        message = str(response.json().get("error", {}).get("message", "")).strip()
    except ValueError:
        message = ""
    if response.status_code == 403 and "verif" in message.lower():
        return ("OpenAI wymaga weryfikacji organizacji, zanim pozwoli generować obrazy. Zrób ją w panelu "
                "platform.openai.com (Settings → Organization → General) i spróbuj ponownie.")
    if response.status_code in (401, 403):
        return "OpenAI odrzucił klucz. Sprawdź go w Integracjach."
    if response.status_code == 429:
        return "OpenAI chwilowo ogranicza zapytania albo skończyły się środki na koncie."
    if response.status_code >= 500:
        return "OpenAI jest chwilowo niedostępny. Spróbuj za chwilę."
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

    def image(self, prompt: str, size: str, quality: str = "medium") -> tuple[bytes, Completion]:
        """Jeden obraz PNG z Image API i zużycie tokenów (koszt liczony z cennika)."""
        payload = {"model": IMAGE_MODEL, "prompt": prompt, "size": size, "quality": quality, "n": 1}
        try:
            response = self._http.post(IMAGES_API, json=payload, timeout=httpx.Timeout(300.0),
                                       headers={"Authorization": f"Bearer {self._key}"})
        except httpx.HTTPError as error:
            raise OpenAIError("Brak połączenia z OpenAI. Sprawdź internet.") from error
        if not response.is_success:
            raise OpenAIError(_explain(response), f"model: {IMAGE_MODEL}\nrozmiar: {size}\n"
                                                  f"status: {response.status_code}\nodpowiedź API: {response.text[:4000]}")
        body = response.json()
        try:
            content = base64.b64decode(body["data"][0]["b64_json"], validate=True)
        except (KeyError, IndexError, TypeError, binascii.Error) as error:
            raise OpenAIError("OpenAI nie zwrócił obrazu. Spróbuj ponownie.", str(body)[:4000]) from error
        usage = body.get("usage", {})
        return content, Completion("", IMAGE_MODEL, usage.get("input_tokens", 0), usage.get("output_tokens", 0), 0,
                                   provider="openai")
