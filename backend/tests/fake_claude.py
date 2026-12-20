"""Atrapa API Claude: odpowiedź Łowcy trendów z listą kont w JSON."""

import json

import httpx

ACCOUNTS = [
    {"platform": "instagram", "name": "Kawa Mistrz", "url": "https://www.instagram.com/kawa.mistrz/",
     "followers": 85000, "content_types": ["rolki", "karuzele"], "best_content_url": "https://www.instagram.com/reel/abc/",
     "reason": "Rolki z latte art regularnie przekraczają milion wyświetleń."},
    {"platform": "tiktok", "name": "Barista Ola", "url": "https://www.tiktok.com/@barista.ola",
     "followers": None, "content_types": ["shorts", "nieznany"], "best_content_url": "",
     "reason": "Codzienne krótkie porady, szybki wzrost."},
    {"platform": "youtube", "name": "Gigant", "url": "https://www.youtube.com/@gigant",
     "followers": 2000000, "content_types": ["wideo"], "reason": "Największy kanał o kawie w Polsce."},
    {"platform": "instagram", "name": "Zmyślony link", "url": "https://kawa.example.com/profil", "reason": "x"},
    {"platform": "instagram", "name": "Duplikat", "url": "instagram.com/kawa.mistrz", "reason": "x"},
]
REPLY = "Oto wyniki:\n```json\n" + json.dumps(ACCOUNTS, ensure_ascii=False) + "\n```"


def handler(request: httpx.Request) -> httpx.Response:
    if request.headers.get("x-api-key") != "sk-ant-good":
        return httpx.Response(401, json={"error": {"type": "authentication_error"}})
    return httpx.Response(200, json={"stop_reason": "end_turn", "content": [
        {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "kawa"}},
        {"type": "text", "text": REPLY},
    ]})
