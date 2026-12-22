"""Ustawienie „Model” agenta w Zespole: kto pisze i kto ocenia (Claude albo GPT)."""

import json

import httpx
import pytest
from pydantic import BaseModel

from studio.services.openai import OpenAIClient
from tests import fake_claude, fake_openai


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/production"


@pytest.fixture(autouse=True)
def reset():
    fake_openai.forms.clear()
    fake_claude.requests.clear()


PROJECT = {"title": "Kwaśne espresso", "format": "graphics", "platform": "instagram"}


def test_quality_control_uses_gpt_with_web_search_when_connected(connect, url):
    client = connect("anthropic", "openai")
    item = client.post(url, json=PROJECT).json()
    assert item["author_model"] == "Claude"
    assert [(c["name"], c["model"]) for c in item["review"]["checks"]] == [
        ("Strażnik marki", "Claude"), ("Kontrola jakości", "GPT")]
    gpt = fake_openai.forms[0]
    assert gpt["model"] == "gpt-6.3-astra" and gpt["tools"] == [{"type": "web_search"}]
    assert "„Kontrola jakości”" in gpt["instructions"]
    assert gpt["text"]["format"]["name"] == "zapisz_ocene"
    purposes = {p["key"] for p in client.get("/api/costs").json()["providers"]}
    assert {"anthropic", "openai"} <= purposes


def test_quality_control_stays_on_claude_without_openai(connect, url):
    client = connect("anthropic")
    item = client.post(url, json=PROJECT).json()
    assert [c["model"] for c in item["review"]["checks"]] == ["Claude", "Claude"]
    assert fake_openai.forms == []


def test_author_can_write_on_gpt(connect, url, brand):
    client = connect("anthropic", "openai")
    client.patch(f"/api/brands/{brand['id']}/team/copywriter", json={"model": "gpt"})
    item = client.post(url, json=PROJECT).json()
    assert item["author_model"] == "GPT" and item["status"] == "to_approve"
    assert [f["text"]["format"]["name"] for f in fake_openai.forms] == [
        "zapisz_sposob_opowiadania", "zapisz_pomysly", "zapisz_kierunek", "zapisz_szkic", "zapisz_ocene"]
    assert "tools" not in fake_openai.forms[1]  # pisanie bez wyszukiwania


def test_claude_choice_keeps_quality_control_on_claude(connect, url, brand):
    client = connect("anthropic", "openai")
    client.patch(f"/api/brands/{brand['id']}/team/quality_control", json={"model": "claude"})
    item = client.post(url, json=PROJECT).json()
    assert [c["model"] for c in item["review"]["checks"]] == ["Claude", "Claude"]


def test_gpt_choice_without_openai_is_explained(connect, url, brand):
    client = connect("anthropic")
    client.patch(f"/api/brands/{brand['id']}/team/copywriter", json={"model": "gpt"})
    detail = client.post(url, json=PROJECT).json()["detail"]
    assert detail == "Copywriter ma ustawiony model GPT. Podłącz OpenAI w Integracjach albo zmień model w Zespole."
    client.patch(f"/api/brands/{brand['id']}/team/trend_analyst", json={"model": "gpt"})
    assert "Łowca trendów ma ustawiony model GPT" in client.post(f"/api/brands/{brand['id']}/topics/run").json()["detail"]


def test_trend_analyst_on_gpt_runs_topics(connect, brand):
    client = connect("anthropic", "openai")
    client.patch(f"/api/brands/{brand['id']}/team/trend_analyst", json={"model": "gpt"})
    client.post(f"/api/brands/{brand['id']}/topics/run")
    assert client.get(f"/api/brands/{brand['id']}/topics/runs/latest").json()["status"] == "done"
    assert fake_openai.forms[0]["text"]["format"]["name"] == "zapisz_tematy"
    assert not [r for r in fake_claude.requests if r["tools"][0]["name"] == "zapisz_tematy"]


def test_gpt_form_is_corrected_after_validation_error():
    class Form(BaseModel):
        items: list[str]

    requests = []
    answers = ['{"items": "jeden, dwa"}', '{"items": ["jeden", "dwa"]}']

    def reply(request):
        requests.append(json.loads(request.content))
        text = answers[len(requests) - 1]
        return httpx.Response(200, json={"output": [{"type": "message", "content": [
            {"type": "output_text", "text": text}]}], "usage": {"input_tokens": 10, "output_tokens": 5}})

    gpt = OpenAIClient("sk-x", httpx.Client(transport=httpx.MockTransport(reply)))
    form, completion = gpt.structured("system", "prompt", "zapisz", "opis", {"type": "object"}, Form.model_validate)
    assert form.items == ["jeden", "dwa"] and completion.input_tokens == 20 and completion.provider == "openai"
    correction = requests[1]["input"][-1]
    assert correction["role"] == "user" and "items" in correction["content"]
