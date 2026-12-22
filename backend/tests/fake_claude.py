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
REPORT = {
    "summary": "Konkurencja wygrywa krótkimi rolkami z latte art. Marka powinna postawić na serię porad w 20 sekund.",
    "trend_of_day": "Świąteczne prezenty kawowe mają teraz najwięcej zapytań. To dobry moment na poradnik zakupowy.",
    "topics": [
        {"title": "Raport branży kawowej 2026", "facts": "Polacy piją średnio 3 kawy dziennie, o 12% więcej niż rok temu.",
         "source": "Portal Kawowy", "url": "https://example.pl/raport-kawa", "date": "15 grudnia",
         "reach": "brak danych", "idea": "Grafika z jedną liczbą: 3 kawy dziennie."},
        {"title": "Bez linku", "facts": "x", "source": "x", "url": "http://bez-https.pl", "date": "1 grudnia",
         "idea": "x"},
    ],
    "reminders": ["Przy temacie kofeiny w ciąży odsyłaj do lekarza."],
    "findings": [{"title": "Krótkie formy rosną najszybciej", "detail": "Mały Kanał ma film z wynikiem 40× obserwujących."}],
    "trends": [{
        "name": "Latte art w zwolnionym tempie", "description": "Krótkie ujęcia nalewania mleka w slow motion.",
        "momentum": "rośnie", "evidence": ["Kawa Mistrz: rolki powyżej miliona wyświetleń"],
        "links": ["https://www.instagram.com/reel/abc/", "javascript:alert(1)"], "fit": 87,
        "how_to_use": "Seria 10-sekundowych ujęć z palarni.",
    }],
    "competitors": [{"name": "Gigant", "platform": "YouTube", "strength": "Regularność", "lesson": "Stały dzień publikacji"}],
    "gaps": ["Nikt nie tłumaczy parzenia kawy w ekspresie przelewowym"],
    "formats": [{"format": "Rolka 20 s", "why": "Najwyższe zaangażowanie w niszy"}],
    "ideas": [{"title": "Espresso w 3 krokach", "hook": "Robisz espresso codziennie i robisz je źle", "format": "rolka",
               "platform": "Instagram"}],
    "next_steps": ["Nagraj 3 rolki z serii porad", "Obserwuj @kawa.mistrz", "Sprawdź wyniki po tygodniu"],
}
scores: dict[int, int] = {}  # oceny jurora; znaki spoza listy dostają 80, a 0 to rysunek z błędem
broken_report = False
review_passed = False
quality_passed = True
video_material = None
prompt_fixes: list[dict] = []
guide: dict = {}  # odczyt materiałów marki
IDEAS = {
    "ideas": [{"idea": f"Pomysł {number}: młynek prowadzi dziennik swoich pomyłek.", "form": "Wpisy z numerem ząbka, bez wniosku.",
               "truth": "Palarnia sama psuła, zanim nauczyła innych."} for number in range(1, 5)],
}
DIRECTION = {
    "verdicts": [{"number": 1, "message": "Pomyłki przy mieleniu są normalne.", "gives": "ulgę i śmiech"},
                 {"number": 2, "message": "Trzy błędy.", "invented": "historia klienta"}],
    "chosen": 1,
    "idea": "Młynek prowadzi dziennik pomyłek i w ostatnim wpisie milczy, bo wreszcie nie ma się czego czepiać.",
    "form": "Pięć krótkich wpisów z numerem ząbka, ostatni pusty.",
    "skeleton": "narzędzie zapisuje pomyłki, a ostatni wpis zostaje pusty",
    "truth": "Sami palimy i sami psuliśmy.",
    "voice": "Zrzędliwy młynek: „Ząbek 14. Znowu piasek”.",
    "look": "Skan zeszytu warsztatowego, granat i bursztyn, bez zdjęć kawy.",
    "details": ["młynek z pękniętą pokrywką"], "avoid": "Rady dla początkujących na końcu.",
}
WAYS = {"ways": ["Głos zabierają u nich narzędzia, nie barista.", "Pomyłki pokazują z numerem partii."]}
requests: list[dict] = []
CACHE = {"read": 0}  # tokeny z pamięci podręcznej w odpowiedziach atrapy

DRAFT = {
    "hook": "Trzy błędy, przez które Twoje espresso jest kwaśne",
    "script": [{"time": "0–3 s", "visual": "Zbliżenie na kwaśną minę", "voice": "Twoje espresso jest kwaśne?",
                "on_screen": "Kwaśne espresso?"},
               {"time": "3–20 s", "visual": "Ekspres i młynek", "voice": "Zmień mielenie, temperaturę i proporcję.",
                "on_screen": "3 poprawki"}],
    "slides": [],
    "caption": "Kwaśne espresso to najczęstszy problem domowego baristy.",
    "hashtags": ["kawa", "#espresso", "domowy barista"],
    "cta": "Zapisz, zanim zaparzysz jutro.",
    "materials": [999, "1"],
    "notes": "Nagraj w naturalnym świetle.",
}
NAMES = [{"name": name, "why": "Łatwo zapamiętać."} for name in ("Ziarnik", "Poranna Para", "Mielone", "Druga Kawa")]
CREW = {
    "agents": [
        {"agent": "copywriter", "note": "Każdy opis zaczynaj od jednej czynności przy ekspresie.", "skills": ["hashtags", "hook_3s"]},
        {"agent": "scriptwriter", "note": "Pokazuj dłonie i kubek, a nie logo.", "skills": ["storytelling"]},
        {"agent": "brand_guardian", "note": "Odrzucaj obietnice zdrowotne o kawie.", "skills": []},
        {"agent": "cgi_designer", "note": "Tej roli nie ma w składzie marki.", "skills": []}],
    "skills": [{"name": "Kawa w minutę", "summary": "Stała seria.", "instructions": "Jedna czynność, trzy ujęcia, efekt w kubku.",
                "agents": ["scriptwriter", "nieznany"]},
               {"name": "Karta ziarna", "summary": "Opis ziarna.", "instructions": "Pochodzenie, smak, do czego pasuje.",
                "agents": ["copywriter"]}],
    "rules": ["Nie obiecujemy, że kawa leczy.", "Zawsze podajemy proporcje."],
    "segments": [{"name": "Domowi bariści", "persona": "Parzą codziennie.", "age_min": 45, "age_max": 25, "priority": 1},
                 {"name": "Początkujący", "persona": "Kupili pierwszy młynek."}],
    "focus": "Parzenie kawy w domu bez drogiego sprzętu.",
}


def direction(number: int) -> dict:
    return {"title": f"Kierunek {number}", "idea": "Kawa bez zadęcia, krok po kroku.", "why": "Nikt nie mówi prosto o parzeniu.",
            "tagline": "Lepsza kawa jutro rano", "headline": "Twoje espresso jest kwaśne? Zmień jedną rzecz",
            "niche": "Palarnia, która uczy parzyć kawę w domu prostym językiem.", "audience": "Osoby 25–45 z ekspresem w domu.",
            "tone": "Bezpośredni", "voice_do": ["Mówimy na Ty", "Jedna rada na raz"], "voice_avoid": ["Żargon", "Obietnice"],
            "primary": "#e07a3f", "secondary": "#FFF7EC", "accent": "#2f6f6a", "heading_font": "fraunces", "body_font": "Inter",
            "graphic_layout": "Editorial", "caption_style": "highlight", "motion_style": "calm",
            "style_note": "Poranne światło z okna, zbliżenia dłoni, bez stockowych uśmiechów."}


CUP = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="#fff"/>
<path fill="#1F3A2E" d="M10 30h60v20a30 30 0 0 1-60 0z"/><circle cx="80" cy="45" r="12" fill="#E0A84B"/></svg>"""
LETTERS = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -1000 1000 1000"><path fill="#1F3A2E" d="M0 -700h200v700h-200z"/>
<circle cx="350" cy="-350" r="150" fill="#E0A84B"/></svg>"""
MARKS = {"promise": "Dobra kawa w domu bez żargonu i bez drogiego sprzętu.", "rejected": ["filiżanka", "ziarno"],
         "drawn": [{"kind": "wordmark", "title": "Znak 1", "idea": "K otwiera drzwi.", "svg": CUP, "letters": LETTERS, "hidden": [1]},
                   {"kind": "monogram", "title": "Znak 2", "idea": "K jak kubek.", "svg": CUP, "upper": True, "tracking": 80},
                   {"kind": "symbol", "title": "Znak 3", "idea": "Kubek i słońce.", "svg": CUP}],
         "painted": [{"kind": kind, "title": f"Postać {kind}", "idea": "Ptak z ziarnem.", "prompt": "A bird holding a coffee bean"}
                     for kind in ("wordmark", "emblem", "symbol")]}
BRIEF = {"character": ["ciepła, ale bez ckliwości", "ekspercka, ale bez żargonu"], "problems": ["kwaśna kawa", "za dużo sprzętu"],
         "rejected": ["filiżanka: ma ją każdy"],
         "painted": [{"kind": kind, "title": title, "idea": "Dudek z ziarnem.", "prompt": f"A {title} hoopoe with a raised crest"}
                     for kind, title in (("symbol", "Dudek"), ("symbol", "Skrzydło"), ("emblem", "Gniazdo"), ("monogram", "Litera K"))]}


PLAN_DATE = "2099-01-02T18:00"
TOPICS = {
    "market_summary": "Rynek kawy speciality rośnie, a w sieci dominują krótkie porady i świąteczne prezenty.",
    "topics": [
        {"title": "Kawa na prezent świąteczny", "summary": "Rośnie liczba zapytań o zestawy kawowe.",
         "why_now": "Ostatni tydzień przed świętami.", "category": "trend",
         "sources": [{"title": "Prezenty 2026", "publisher": "Portal Kawowy", "url": "https://example.pl/prezenty",
                      "date": "18 grudnia"}],
         "scores": {"momentum": 90, "reach": 70, "fit": 95, "freshness": 100},
         "idea": {"format": "karuzela", "platform": "Instagram", "hook": "5 prezentów dla kawosza poniżej 100 zł"}},
        {"title": "Nowe badanie o kofeinie", "summary": "Badanie o umiarkowanym spożyciu kawy.",
         "why_now": "Publikacja z 16 grudnia.", "category": "badanie",
         "sources": [{"title": "Badanie", "publisher": "Nauka", "url": "https://example.org/badanie", "date": "16 grudnia"}],
         "scores": {"momentum": 50, "reach": 60, "fit": 70, "freshness": 80},
         "idea": {"format": "rolka", "platform": "TikTok", "hook": "Ile kawy dziennie to za dużo?"}},
        {"title": "Temat bez źródła", "summary": "x", "why_now": "x", "category": "trend",
         "sources": [{"title": "x", "publisher": "x", "url": "http://bez-https.pl", "date": "x"}],
         "scores": {"momentum": 99, "reach": 99, "fit": 99, "freshness": 99},
         "idea": {"format": "x", "platform": "x", "hook": "x"}},
    ],
}


def handler(request: httpx.Request) -> httpx.Response:
    if request.headers.get("x-api-key") != "sk-ant-good":
        return httpx.Response(401, json={"error": {"type": "authentication_error"}})
    body = json.loads(request.content)
    usage = {"input_tokens": 1200, "output_tokens": 800, "server_tool_use": {"web_search_requests": 2},
             "cache_read_input_tokens": CACHE["read"]}
    tool_names = [tool.get("name") for tool in body.get("tools", []) if "input_schema" in tool]
    if tool_names:
        assert "tool_choice" not in body, "ten model nie obsługuje wymuszania narzędzia"
        tool = tool_names[0]
        requests.append(body)
        if tool == "zapisz_szkic":
            report = DRAFT
        elif tool == "zapisz_sposob_opowiadania":
            report = WAYS
        elif tool == "zapisz_pomysly":
            report = IDEAS
        elif tool == "zapisz_kierunek":
            report = DIRECTION
        elif tool == "zapisz_poprawki_promptow":
            report = {"fixes": prompt_fixes}
        elif tool == "zapisz_dopasowanie":
            report = {"score": "82%", "reason": "Ton i odbiorcy zbliżeni do marki.", "segment_ids": ["1", 99],
                      "ideas": ["Wspólna rolka o porannej kawie", "Recenzja młynka"]}
        elif tool == "zapisz_segmenty":
            report = {"segments": [
                {"name": "Młodzi tatusiowie", "persona": "Ojciec 25–35 lat, pierwsze dziecko, mało czasu.",
                 "age_min": "35", "age_max": 25, "genders": "mężczyźni", "locations": ["Polska"],
                 "interests": "rodzicielstwo; kawa; sport", "pains": ["brak czasu"], "platforms": ["instagram", "tiktok"],
                 "angles": ["szybkie triki"], "exclusions": ["osoby poniżej 18 lat"], "priority": 1},
                {"name": "Kawowi pasjonaci", "persona": "Lubi testować sprzęt.", "interests": ["espresso"],
                 "priority": 2}]}
        elif tool == "zapisz_kierunki":
            report = {"directions": [direction(n) for n in range(1, 5)], "names": NAMES, "formats": ["Grafiki i karuzele", "short_video"],
                      "platforms": ["Instagram", "tiktok"], "channels_why": "Kawa żyje w obrazie i krótkim filmie.",
                      "trends": [{"text": "Rosną rolki z parzeniem w domu.", "url": "https://www.instagram.com/kawa.mistrz/"},
                                 {"text": "Zmyślone źródło.", "url": "https://example.com/zmyslone"}]}
        elif tool == "zapisz_materialy_marki":
            report = guide
        elif tool == "zapisz_nazwy":
            report = {"names": [{"name": name, "why": "Krótko i konkretnie."} for name in ("Zaparz", "Ziarnik", "Kubek", "Cicha Para")]}
        elif tool == "zapisz_zaloge":
            report = CREW
        elif tool == "zapisz_znaki":
            report = MARKS
        elif tool == "zapisz_brief":
            report = BRIEF
        elif tool == "ocen_znaki":
            count = sum(part["type"] == "image" for part in body["messages"][0]["content"])
            report = {"verdicts": [{"number": n, **dict.fromkeys(("brand", "original", "mature", "craft", "small"), scores.get(n, 80)),
                                    "unusable": scores.get(n) == 0, "reason": f"Uwaga {n}."} for n in range(1, count + 1)]}
            report["verdicts"][1]["svg"] = CUP.replace("circle", "ellipse").replace('r="12"', 'rx="9" ry="14"')
        elif tool == "zapisz_znak":
            report = {"svg": CUP.replace('r="12"', 'r="6"'), "letters": LETTERS.replace('r="150"', 'r="90"')}
        elif tool == "zapisz_plan":
            report = {"title": "Pierwsza kawa z młynka ręcznego", "brief": "Pokaż krok po kroku mielenie i parzenie.",
                      "format": "short_video", "platform": "myspace", "segment": "nie ma takiego",
                      "publish_at": PLAN_DATE}
        elif tool == "zapisz_wnioski":
            report = {"insights": [{"text": "Karuzele z liczbą w haku mają 3 razy więcej wyświetleń niż mediana konta.",
                                    "supports": [1, 2, 3, 99]},
                                   {"text": "TikTok daje mniej zasięgu niż Instagram przy tym samym temacie.",
                                    "supports": [1], "against": [2], "replaces": 1}]}
        elif tool == "zapisz_uwagi":
            report = {"notes": ["Hak jest za długi: skróć do 6 słów.", "CTA na końcu jest za słabe."]}
        elif tool == "zapisz_styl_marki":
            report = {"graphic_layout": "Editorial", "caption_style": "dynamic", "motion_style": "dynamic",
                      "tuning": {"text_scale": 2.5, "caption_case": "upper", "shade": "mocno"},
                      "reason": "Marka mówi odważnie do młodych miłośników kawy, więc mocne nagłówki i szybkie tempo."}
        elif tool == "zapisz_plan_wideo":
            report = {"style": "35mm photograph, low side window light, deep green and amber, fine grain",
                      "shots": [{"visual": "Close-up of sour espresso face, warm light", "motion": "He winces. Slow push-in.",
                                 "material_id": None},
                                {"visual": "Grinder and espresso machine, slow dolly", "material_id": video_material}],
                      "music": "Warm lo-fi beat, soft piano, 85 bpm"}
        elif tool == "zapisz_obrazy":
            report = {"style": "35mm photograph, low side window light, fine grain", "images": [{"visual": f"Warm coffee scene {n}, no text"} for n in range(1, 4)]}
        elif tool == "zapisz_ocene" and "„Kontrola jakości”" in system_text(body):
            report = ({"passed": True, "score": 88, "summary": "Bez ryzyk.", "issues": []} if quality_passed
                      else {"passed": False, "score": 60, "summary": "Brak oznaczenia.",
                            "issues": ["Oznacz współpracę reklamową"]})
        elif tool == "zapisz_ocene":
            report = ({"passed": True, "score": 92, "summary": "Gotowe do publikacji.", "issues": []} if review_passed
                      else {"passed": False, "score": "71%", "summary": "Dobry hak, za długi opis.",
                            "issues": "Skróć opis do 2 zdań\nDodaj napis w 1. sekundzie"})
        else:
            report = TOPICS if tool == "zapisz_tematy" else ({"summary": "za krótko"} if broken_report else REPORT)
        return httpx.Response(200, json={"stop_reason": "tool_use", "usage": usage, "content": [
            {"type": "tool_use", "id": "t1", "name": tool, "input": report}]})
    is_research = "Przygotuj materiał do raportu" in body["messages"][0]["content"]
    text = "Notatki: 1. Raport branży kawowej, https://example.pl/raport-kawa" if is_research else REPLY
    return httpx.Response(200, json={
        "stop_reason": "end_turn",
        "usage": usage,
        "content": [
            {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "kawa"}},
            {"type": "text", "text": text},
        ],
    })


def system_text(body: dict) -> str:
    """Instrukcje z zapytania: tekst albo bloki (z oznaczeniem pamięci podręcznej)."""
    system = body.get("system", "")
    return system if isinstance(system, str) else "".join(block.get("text", "") for block in system)
