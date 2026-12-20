"""Łowca trendów: wyszukiwanie najaktywniejszych kont w sieci przez Claude z wyszukiwarką.

Claude zwraca listę kont w JSON. Każde konto sprawdzamy: musi mieć prawdziwy link
do profilu w obsługiwanym serwisie, inaczej je odrzucamy.
"""

import json
import re
from dataclasses import dataclass

from studio.models import Brand, DiscoveryProfile
from studio.services.social import ProfileError, detect_platform, parse_profile
from studio.services.youtube import YouTubeError, parse_channel

PLATFORM_NAMES = "YouTube, Instagram, TikTok, Facebook, LinkedIn"
CONTENT_TYPES = {"shorts", "rolki", "wideo", "grafiki", "karuzele", "zdjęcia", "posty", "live"}
JSON_LIST = re.compile(r"\[.*\]", re.DOTALL)


@dataclass(frozen=True)
class WebAccount:
    platform: str
    external_id: str
    handle: str
    url: str
    title: str
    followers: int | None
    reason: str
    best_content_url: str
    content_types: list[str]
    rank: int


def prompt_for(brand: Brand, profile: DiscoveryProfile) -> str:
    country = profile.region or "dowolny kraj"
    language = {"pl": "polski", "en": "angielski"}.get(profile.language, "dowolny")
    return f"""Jesteś Łowcą trendów w zespole marki „{brand.name}”.
Marka: {brand.niche}
Odbiorcy: {brand.audience or "nie podano"}
Szukamy kont o tematyce: {"; ".join(profile.phrases)}
Kraj: {country}. Język treści: {language}. Okres aktywności: ostatnie {profile.period_days} dni.

Przeszukaj internet i znajdź 10–20 najbardziej aktywnych kont z największym ruchem i viralowymi treściami
(shorts, rolki, grafiki, karuzele) w serwisach: {PLATFORM_NAMES}. Szukaj w różnych serwisach.
Uwzględnij tylko konta, które realnie istnieją i których link do profilu znalazłeś w wynikach wyszukiwania.
Nie zgaduj linków ani liczb. Gdy nie znasz liczby obserwujących, wpisz null.

Odpowiedz wyłącznie listą JSON, posortowaną od najaktywniejszego konta:
[{{"platform": "instagram", "name": "Nazwa konta", "url": "https://www.instagram.com/nazwa/",
  "followers": 120000, "content_types": ["rolki", "karuzele"],
  "best_content_url": "https://… albo pusty tekst",
  "reason": "Jedno zdanie po polsku: dlaczego warto obserwować to konto."}}]"""


def _int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _account(item: dict, rank: int) -> WebAccount | None:
    url = str(item.get("url", "")).strip()
    platform = detect_platform(url)
    if platform is None:
        return None
    try:
        if platform == "youtube":
            ref = parse_channel(url)
            external_id = ref.value if ref.kind == "id" else ref.value.lower()
            handle = "" if ref.kind == "id" else f"@{ref.value}"
        else:
            profile = parse_profile(platform, url)
            external_id, handle, url = profile.external_id, profile.handle, profile.url
    except (YouTubeError, ProfileError):
        return None
    best = str(item.get("best_content_url", "")).strip()
    return WebAccount(
        platform=platform,
        external_id=external_id,
        handle=handle,
        url=url,
        title=str(item.get("name", "")).strip()[:120] or handle or external_id,
        followers=_int(item.get("followers")),
        reason=str(item.get("reason", "")).strip()[:300],
        best_content_url=best if best.startswith("https://") else "",
        content_types=[t for t in item.get("content_types", []) if t in CONTENT_TYPES],
        rank=rank,
    )


def parse_accounts(text: str) -> list[WebAccount]:
    """Lista kont z odpowiedzi Claude. Błędne wpisy i duplikaty są pomijane."""
    match = JSON_LIST.search(text)
    if not match:
        return []
    try:
        items = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    accounts, seen = [], set()
    for rank, item in enumerate(items if isinstance(items, list) else []):
        account = _account(item, rank) if isinstance(item, dict) else None
        if account and (account.platform, account.external_id) not in seen:
            seen.add((account.platform, account.external_id))
            accounts.append(account)
    return accounts
