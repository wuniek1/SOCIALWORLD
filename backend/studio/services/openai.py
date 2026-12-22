"""Klient OpenAI: Responses API z wyszukiwaniem (GPT weryfikuje tematy) i Image API (tła grafik)."""

import base64
import binascii
import json
from collections.abc import Callable
from typing import TypeVar

import httpx
from pydantic import ValidationError

from studio.services.ai import MAX_FORM_ATTEMPTS, AIError, Completion, StructuredError, first_json, short_errors

T = TypeVar("T")

API = "https://api.openai.com/v1/responses"
IMAGES_API = "https://api.openai.com/v1/images/generations"
IMAGE_EDITS_API = "https://api.openai.com/v1/images/edits"
STYLE_HINT = ("The attached images are brand style references only. Use them to understand the brand's taste, finish and "
              "level of craft. Where the description below asks for different light, colors or technique, follow the "
              "description. Do not copy their subjects, layout, text or logos.\n\n")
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


def _cached_tokens(usage: dict) -> int:
    """OpenAI sam trzyma w pamięci podręcznej powtarzany początek zapytania (instrukcje agenta); te tokeny są
    wliczone w input_tokens, ale tańsze, więc liczymy je osobno."""
    return (usage.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0


class OpenAIClient:
    def __init__(self, api_key: str, http: httpx.Client, model: str = MODEL):
        self._key = api_key
        self._http = http
        self._model = model

    def _respond(self, instructions: str, messages: list[dict], extra: dict) -> dict:
        payload = {"model": self._model, "instructions": instructions, "input": messages, **extra}
        try:
            response = self._http.post(API, json=payload, timeout=httpx.Timeout(300.0),
                                       headers={"Authorization": f"Bearer {self._key}"})
        except httpx.HTTPError as error:
            raise OpenAIError("Brak połączenia z OpenAI. Sprawdź internet.") from error
        if not response.is_success:
            raise OpenAIError(_explain(response), f"model: {self._model}\nstatus: {response.status_code}\n"
                                                  f"odpowiedź API: {response.text[:4000]}")
        return response.json()

    @staticmethod
    def _text(body: dict) -> str:
        return "".join(part.get("text", "") for item in body.get("output", []) if item.get("type") == "message"
                       for part in item.get("content", []) if part.get("type") == "output_text")

    @staticmethod
    def _searches(body: dict) -> int:
        return sum(1 for item in body.get("output", []) if item.get("type") == "web_search_call")

    def research(self, instructions: str, prompt: str, web_search: bool = True,
                 search_context: str = "medium") -> Completion:
        """search_context "low" bierze z wyszukiwania mniej tekstu: taniej, wystarcza do sprawdzenia źródeł."""
        body = self._respond(instructions, [{"role": "user", "content": prompt}],
                             {"tools": [{"type": "web_search", "search_context_size": search_context}]}
                             if web_search else {})
        usage = body.get("usage", {})
        cached = _cached_tokens(usage)
        return Completion(self._text(body), self._model, usage.get("input_tokens", 0) - cached,
                          usage.get("output_tokens", 0), self._searches(body), provider="openai", cache_read=cached)

    def complete(self, system: str, prompt: str, max_searches: int = 0, country: str = "") -> Completion:
        """Ten sam kształt co ClaudeClient.complete: agent może pracować na GPT albo na Claude."""
        return self.research(system, prompt, web_search=max_searches > 0)

    def structured(self, system: str, prompt: str, tool_name: str, description: str, schema: dict,
                   parse: Callable[[dict], T], web_search: bool = False,
                   images: list[bytes] | None = None) -> tuple[T, Completion]:
        """Formularz jako odpowiedź w schemacie JSON (Responses API). Błędny formularz wraca do GPT z opisem
        błędu, najwyżej MAX_FORM_ATTEMPTS razy, tak jak u Claude. Z web_search GPT sprawdza fakty w sieci,
        a z images ogląda obrazy JPEG (np. gotowe grafiki i klatki rolki) w podanej kolejności."""
        extra = {"text": {"format": {"type": "json_schema", "name": tool_name, "description": description,
                                     "schema": schema, "strict": False}}}
        if web_search:
            extra["tools"] = [{"type": "web_search"}]
        content: str | list[dict] = prompt
        if images:
            content = [{"type": "input_text", "text": prompt}, *(
                {"type": "input_image", "image_url": f"data:image/jpeg;base64,{base64.b64encode(image).decode()}"}
                for image in images)]
        messages = [{"role": "user", "content": content}]
        input_tokens = output_tokens = searches = cached = 0
        raw = []
        problem = "GPT nie wypełnił formularza."
        for _ in range(MAX_FORM_ATTEMPTS):
            body = self._respond(system, messages, extra)
            usage = body.get("usage", {})
            cached += _cached_tokens(usage)
            input_tokens += usage.get("input_tokens", 0) - _cached_tokens(usage)
            output_tokens += usage.get("output_tokens", 0)
            searches += self._searches(body)
            text = self._text(body)
            raw.append(text)
            completion = Completion(json.dumps(raw, ensure_ascii=False, indent=1), self._model, input_tokens,
                                    output_tokens, searches, provider="openai", cache_read=cached)
            data = first_json(text)
            if data is not None:
                try:
                    return parse(data), completion
                except (ValidationError, ValueError) as error:
                    problem = short_errors(error)
            messages = [*messages, {"role": "assistant", "content": text or "…"},
                        {"role": "user", "content": f"Formularz nie przeszedł sprawdzenia: {problem} "
                                                    "Odpowiedz ponownie samym poprawnym obiektem JSON zgodnym ze schematem."}]
        raise StructuredError(f"GPT nie wypełnił poprawnie formularza: {problem}", completion)

    def image(self, prompt: str, size: str, quality: str = "medium",
              references: list[bytes] | None = None) -> tuple[bytes, Completion]:
        """Jeden obraz PNG z Image API i zużycie tokenów (koszt liczony z cennika). Z wzorcami stylu marki
        obraz powstaje przez /images/edits: wzorce są wskazówką stylu, nie kadrem do przerobienia."""
        payload = {"model": IMAGE_MODEL, "prompt": prompt, "size": size, "quality": quality}
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            if references:
                payload["prompt"] = STYLE_HINT + prompt
                files = [("image[]", (f"wzorzec-{index}.jpg", content, "image/jpeg"))
                         for index, content in enumerate(references, 1)]
                response = self._http.post(IMAGE_EDITS_API, data={**payload, "n": "1"}, files=files,
                                           timeout=httpx.Timeout(300.0), headers=headers)
            else:
                response = self._http.post(IMAGES_API, json={**payload, "n": 1}, timeout=httpx.Timeout(300.0),
                                           headers=headers)
        except httpx.HTTPError as error:
            raise OpenAIError("Brak połączenia z OpenAI. Sprawdź internet.") from error
        if not response.is_success:
            raise OpenAIError(_explain(response), f"model: {IMAGE_MODEL}\nrozmiar: {size}\nwzorce: {len(references or [])}\n"
                                                  f"status: {response.status_code}\nodpowiedź API: {response.text[:4000]}")
        body = response.json()
        try:
            content = base64.b64decode(body["data"][0]["b64_json"], validate=True)
        except (KeyError, IndexError, TypeError, binascii.Error) as error:
            raise OpenAIError("OpenAI nie zwrócił obrazu. Spróbuj ponownie.", str(body)[:4000]) from error
        usage = body.get("usage", {})
        return content, Completion("", IMAGE_MODEL, usage.get("input_tokens", 0), usage.get("output_tokens", 0), 0,
                                   provider="openai")
