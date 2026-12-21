import httpx
import pytest

from studio.services.claude import ClaudeClient, ClaudeError, StructuredError

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}}


def client_returning(*bodies: dict) -> ClaudeClient:
    """Klient, który na kolejne zapytania zwraca kolejne odpowiedzi (ostatnia się powtarza)."""
    queue = list(bodies)

    def reply(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=queue.pop(0) if len(queue) > 1 else queue[0])

    return ClaudeClient("sk-ant-x", httpx.Client(transport=httpx.MockTransport(reply)))


def test_structured_returns_tool_input_and_usage():
    claude = client_returning({"stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5},
                               "content": [{"type": "tool_use", "name": "zapisz", "input": {"a": "b"}}]})
    data, completion = claude.structured("system", "prompt", "zapisz", "opis", SCHEMA, dict)
    assert data == {"a": "b"}
    assert (completion.input_tokens, completion.output_tokens) == (10, 5)


def test_structured_asks_again_when_model_answers_with_text():
    text = {"stop_reason": "end_turn", "usage": {"input_tokens": 3}, "content": [{"type": "text", "text": "Oto raport."}]}
    tool = {"stop_reason": "tool_use", "usage": {"input_tokens": 4},
            "content": [{"type": "tool_use", "name": "zapisz", "input": {"a": "b"}}]}
    data, completion = client_returning(text, tool).structured("system", "prompt", "zapisz", "opis", SCHEMA, dict)
    assert data == {"a": "b"}
    assert completion.input_tokens == 7


def test_structured_accepts_complete_json_in_text():
    body = {"stop_reason": "end_turn", "content": [{"type": "text", "text": 'Raport: {"a": "b"} gotowe.'}]}
    data, _ = client_returning(body).structured("system", "prompt", "zapisz", "opis", SCHEMA, dict)
    assert data == {"a": "b"}


@pytest.mark.parametrize("body, message", [
    ({"stop_reason": "max_tokens", "content": [{"type": "text", "text": '{"a": '}]}, "ucięta"),
    ({"stop_reason": "end_turn", "content": [{"type": "text", "text": "Nie mogę."}]}, "nie wypełnił"),
])
def test_structured_failures_keep_raw_answer(body, message):
    with pytest.raises(StructuredError, match=message) as error:
        client_returning(body).structured("system", "prompt", "zapisz", "opis", SCHEMA, dict)
    assert "type" in error.value.completion.text


def test_complete_joins_text_split_by_citations():
    body = {"stop_reason": "end_turn", "usage": {"server_tool_use": {"web_search_requests": 3}}, "content": [
        {"type": "text", "text": "Pierwsza część "},
        {"type": "web_search_tool_result", "content": []},
        {"type": "text", "text": "i druga.", "citations": [{"type": "web_search_result_location"}]},
    ]}
    completion = client_returning(body).complete("system", "prompt", max_searches=3)
    assert completion.text == "Pierwsza część i druga."
    assert completion.web_searches == 3


def test_bad_request_shows_api_message_and_keeps_diagnostics_without_key():
    error_body = {"type": "error", "error": {"type": "invalid_request_error", "message": "web search is not enabled"}}
    claude = ClaudeClient("sk-ant-secret", httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(400, json=error_body))))
    with pytest.raises(ClaudeError, match="kod 400\\): web search is not enabled") as error:
        claude.complete("system", "prompt", max_searches=2)
    assert "web_search_20250305" in error.value.diagnostics
    assert "sk-ant-secret" not in error.value.diagnostics


def test_invalid_form_is_sent_back_as_tool_error_and_corrected():
    from pydantic import BaseModel

    class Form(BaseModel):
        items: list[str]

    requests = []
    replies = [
        {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": "c1", "name": "zapisz",
                                                 "input": {"items": "<invoke>…</invoke>"}}]},
        {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": "c2", "name": "zapisz",
                                                 "input": {"items": ["a", "b"]}}]},
    ]

    def reply(request):
        import json as _json
        requests.append(_json.loads(request.content))
        return httpx.Response(200, json=replies[len(requests) - 1])

    claude = ClaudeClient("sk-ant-x", httpx.Client(transport=httpx.MockTransport(reply)))
    form, _ = claude.structured("system", "prompt", "zapisz", "opis", SCHEMA, Form.model_validate)
    assert form.items == ["a", "b"]
    correction = requests[1]["messages"][-1]["content"][0]
    assert correction["type"] == "tool_result" and correction["tool_use_id"] == "c1" and correction["is_error"]
    assert "items" in correction["content"]
