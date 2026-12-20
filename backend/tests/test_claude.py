import httpx
import pytest

from studio.services.claude import ClaudeClient, StructuredError

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}}


def client_returning(body: dict) -> ClaudeClient:
    return ClaudeClient("sk-ant-x", httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body))))


def test_structured_returns_tool_input_and_usage():
    claude = client_returning({"stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5},
                               "content": [{"type": "tool_use", "name": "zapisz", "input": {"a": "b"}}]})
    data, completion = claude.structured("system", "prompt", "zapisz", "opis", SCHEMA)
    assert data == {"a": "b"}
    assert (completion.input_tokens, completion.output_tokens) == (10, 5)


@pytest.mark.parametrize("body, message", [
    ({"stop_reason": "max_tokens", "content": [{"type": "text", "text": '{"a": '}]}, "ucięta"),
    ({"stop_reason": "end_turn", "content": [{"type": "text", "text": "Nie mogę."}]}, "nie wypełnił"),
])
def test_structured_failures_keep_raw_answer(body, message):
    with pytest.raises(StructuredError, match=message) as error:
        client_returning(body).structured("system", "prompt", "zapisz", "opis", SCHEMA)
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
