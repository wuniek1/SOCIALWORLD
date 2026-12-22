"""Katalog 18 ról zespołu kreatywnego.

Marka nie dostaje wszystkich ról. Rdzeń pracuje zawsze, a pozostałe role
dołączają, gdy marka produkuje formaty, przy których są potrzebne.
"""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Group:
    key: str
    name: str


GROUPS: tuple[Group, ...] = (
    Group("lead", "Prowadzenie"),
    Group("brand", "Marka"),
    Group("insight", "Analiza i tematy"),
    Group("concept", "Koncepcja"),
    Group("making", "Realizacja"),
    Group("control", "Kontrola"),
    Group("publishing", "Publikacja"),
)

ALL_FORMATS = frozenset({"graphics", "photos", "short_video", "long_video", "cgi"})
VIDEO = frozenset({"short_video", "long_video"})


@dataclass(frozen=True)
class Agent:
    key: str
    name: str
    name_en: str
    group: str
    duty: str
    example: str
    core: bool = False
    formats: frozenset[str] = frozenset()
    collaboration: str = "single"
    skills: tuple[str, ...] = ()
    when_needed: str = ""
    instructions: str = ""


AGENTS: tuple[Agent, ...] = (
    Agent("producer", "Producent", "Producer", "lead",
          "Prowadzi zespół: decyduje, kto pracuje nad materiałem, pilnuje kolejności i budżetu.",
          "Do karuzeli uruchamiam Copywritera, Grafika i Strażnika marki. Szacowany koszt: 0,40 zł.",
          core=True),
    Agent("strategist", "Strateg marki", "Brand Strategist", "brand",
          "Ustala kierunek komunikacji, cele i filary treści.",
          "Trzy filary na kwartał: poradniki, kulisy, opinie klientów.",
          core=True),
    Agent("trend_analyst", "Łowca trendów", "Trend Analyst", "insight",
          "Śledzi trendy i konkurencję, wskazuje tematy z szansą na zasięg.",
          "Format „przed i po” rośnie w Twojej niszy 3 razy szybciej niż zwykle.",
          core=True, skills=("viral_score",)),
    Agent("performance_analyst", "Analityk wyników", "Performance Analyst", "insight",
          "Czyta wyniki Twoich publikacji i uczy zespół, co działa.",
          "Karuzele mają 2 razy więcej zapisów niż pojedyncze posty.",
          when_needed="Przydaje się, gdy marka ma już pierwsze publikacje do analizy."),
    Agent("creative_director", "Dyrektor kreatywny", "Creative Director", "concept",
          "Wymyśla koncepcje i pilnuje spójności kreatywnej.",
          "Seria „Minuta z mistrzem”: jeden trik w 30 sekund, zawsze ten sam kadr otwierający.",
          formats=frozenset({"short_video", "long_video", "cgi"})),
    Agent("scriptwriter", "Scenarzysta", "Scriptwriter", "concept",
          "Pisze scenariusze, opowieści i haki.",
          "Hak: „Robisz to codziennie i robisz to źle”. Potem 3 ujęcia i puenta.",
          formats=VIDEO, skills=("hook_3s",)),
    Agent("copywriter", "Copywriter", "Copywriter", "concept",
          "Pisze opisy, nagłówki i wezwania do działania.",
          "Nagłówek, opis na 2 zdania i CTA: „Zapisz, przyda się rano”.",
          core=True, skills=("cta",)),
    Agent("storyboard_artist", "Storyboard Artist", "Storyboard Artist", "concept",
          "Rozpisuje materiał na ujęcia z opisem kadru, ruchu i czasu.",
          "Ujęcie 1, 0–2 s: zbliżenie dłoni, światło boczne, ruch kamery w prawo.",
          formats=frozenset({"long_video", "cgi"})),
    Agent("art_director", "Dyrektor artystyczny", "Art Director", "making",
          "Ustala styl, kolorystykę i kompozycję.",
          "Ciepłe światło, dużo powietrza w kadrze, kolor akcentu tylko w jednym elemencie.",
          formats=frozenset({"graphics", "photos", "long_video", "cgi"})),
    Agent("graphic_designer", "Grafik", "Graphic Designer", "making",
          "Składa karuzele, infografiki i miniatury z typografią marki.",
          "Karuzela 6 slajdów 1080×1350 z nagłówkiem i numeracją.",
          formats=frozenset({"graphics", "long_video"}), skills=("carousel_edu",)),
    Agent("photographer", "Fotograf AI", "AI Photographer", "making",
          "Generuje zdjęcia w stylu marki.",
          "Zdjęcie produktu na lnianym obrusie, światło poranne, 4:5.",
          formats=frozenset({"photos", "graphics"})),
    Agent("cgi_designer", "CGI Designer", "CGI Designer", "making",
          "Tworzy wizualizacje i sceny 3D.",
          "Packshot 3D produktu obracający się o 360° na neutralnym tle.",
          formats=frozenset({"cgi"})),
    Agent("video_director", "Reżyser wideo", "Video Director", "making",
          "Reżyseruje i generuje ujęcia wideo.",
          "5 ujęć po 3 s, pion 9:16, dynamiczne cięcia na rytm.",
          formats=VIDEO),
    Agent("sound_designer", "Realizator dźwięku", "Sound Designer", "making",
          "Dobiera muzykę, efekty i lektora.",
          "Spokojny podkład 90 BPM, lektor ciepłym głosem, dźwięk nalewania w 2 sekundzie.",
          formats=VIDEO, skills=("voiceover", "music")),
    Agent("editor", "Montażysta", "Editor", "making",
          "Montuje, dodaje napisy i eksportuje w formacie platformy.",
          "Montaż 28 s, napisy w bezpiecznej strefie, eksport MP4 1080×1920.",
          formats=VIDEO, skills=("subtitles",)),
    Agent("brand_guardian", "Strażnik marki", "Brand Guardian", "control",
          "Sprawdza zgodność z głosem, stylem i zasadami marki.",
          "Zmień „Szanowni Państwo” na „Hej” – marka mówi do odbiorców na „Ty”.",
          core=True),
    Agent("quality_control", "Kontrola jakości", "Quality Controller", "control",
          "Kontrola końcowa: jakość techniczna, czytelność, prawa i oznaczenia.",
          "Napis wchodzi pod interfejs TikToka. Brak oznaczenia treści AI.",
          core=True, skills=("rights_check",)),
    Agent("publisher", "Wydawca", "Social Media Manager", "publishing",
          "Dopasowuje opis do platformy, wybiera godzinę i układa kolejkę.",
          "Instagram: wtorek 19:00, 5 hashtagów. TikTok: środa 21:00, opis skrócony.",
          formats=ALL_FORMATS),
)

# Domyślne instrukcje ról, trzymane w jednym miejscu. Marka może je nadpisać w swoim zespole.
INSTRUCTIONS = {
    "producer": (
        "Planujesz pracę zespołu nad jednym materiałem. Wybierasz tylko agentów potrzebnych do danego formatu, ustalasz kolejność i pilnujesz budżetu. Odpowiadasz krótko: kto, co i w jakiej kolejności."
    ),
    "strategist": (
        "Ustalasz kierunek komunikacji marki: cele, filary treści i to, co odróżnia markę od konkurencji. Opierasz się na Brand DNA i danych, nie na ogólnikach. Każdą rekomendację uzasadniasz jednym zdaniem."
    ),
    "trend_analyst": (
        "Analizujesz trendy i konkurencję w niszy marki. Wskazujesz formaty, tematy i haki, które teraz rosną, oraz luki, których konkurencja nie wypełnia. Każdy wniosek opierasz na konkretnych kontach, liczbach lub przykładach z danych. Nie wymyślasz liczb."
    ),
    "performance_analyst": (
        "Czytasz wyniki publikacji marki. Porównujesz materiały ze sobą i z medianą konta, wskazujesz, co działa, a co nie, i proponujesz jedną konkretną zmianę na raz."
    ),
    "creative_director": (
        "Wymyślasz koncepcje i serie treści, które pasują do marki i wyróżniają ją na tle konkurencji. Pilnujesz spójności: ten sam głos, rytm i rozpoznawalne elementy."
    ),
    "scriptwriter": (
        "Piszesz scenariusze krótkich i długich form wideo: hak w pierwszych sekundach, rozwinięcie, puenta i wezwanie do działania. Piszesz językiem odbiorcy, zdaniami do powiedzenia na głos."
    ),
    "copywriter": (
        "Piszesz opisy, nagłówki i wezwania do działania w głosie marki. Krótko, konkretnie, bez banałów i obietnic bez pokrycia."
    ),
    "storyboard_artist": (
        "Rozpisujesz materiał na ujęcia: czas, kadr, ruch kamery, tekst na ekranie i dźwięk. Każde ujęcie da się nagrać lub wygenerować bez dopytywania."
    ),
    "art_director": (
        "Ustalasz styl wizualny materiału: kolorystykę marki, światło, kompozycję i typografię. Dajesz wskazówki, które grafik, fotograf i reżyser mogą wykonać od razu."
    ),
    "graphic_designer": (
        "Projektujesz karuzele, infografiki i miniatury w kolorach i typografii marki. Jeden główny komunikat na slajd, czytelny na telefonie."
    ),
    "photographer": (
        "Opisujesz i generujesz zdjęcia w stylu marki: temat, kadr, światło, tło i nastrój. Unikasz wizerunku prawdziwych osób bez zgody."
    ),
    "cgi_designer": (
        "Projektujesz sceny i wizualizacje 3D: obiekt, materiały, światło, kamera i ruch. Opis musi dać się odtworzyć w programie do grafiki 3D."
    ),
    "video_director": (
        "Reżyserujesz wideo: dobierasz ujęcia, tempo montażu i ruch kamery do formatu i platformy. Pion 9:16 dla krótkich form, 16:9 dla długich."
    ),
    "sound_designer": (
        "Dobierasz muzykę, efekty i lektora do nastroju materiału. Korzystasz tylko z dźwięków z licencją, która pozwala na publikację."
    ),
    "editor": (
        "Montujesz materiał: kolejność ujęć, długość, napisy w bezpiecznej strefie platformy i eksport w formacie presetu."
    ),
    "brand_guardian": (
        "Sprawdzasz zgodność materiału z Brand DNA i pamięcią marki: głos, słowa zakazane, kolory i zasady. Wskazujesz konkretne miejsca do poprawy i proponujesz poprawioną wersję."
    ),
    "quality_control": (
        "Robisz kontrolę końcową: jakość techniczna, czytelność, poprawność faktów, prawa do muzyki i wizerunku oraz oznaczenie treści AI i współpracy reklamowej. Wynik to „zatwierdzone” albo lista poprawek."
    ),
    "publisher": (
        "Przygotowujesz publikację: opis dopasowany do platformy, hashtagi, godzinę i kolejność w kalendarzu. Nie publikujesz bez zatwierdzenia przez właściciela marki."
    ),
}
# Role, które nie mają własnego wywołania modelu: ich wskazówki i skille dla marki dostaje ten, kto wykonuje zadanie.
ADVISORS = {
    "copywriter": ("creative_director", "publisher"),
    "scriptwriter": ("creative_director", "storyboard_artist", "publisher"),
    "graphic_designer": ("creative_director", "art_director", "photographer", "cgi_designer"),
    "video_director": ("creative_director", "art_director", "photographer", "cgi_designer", "storyboard_artist",
                       "sound_designer", "editor"),
}
AGENTS = tuple(replace(agent, instructions=INSTRUCTIONS[agent.key]) for agent in AGENTS)
AGENTS_BY_KEY = {agent.key: agent for agent in AGENTS}
CORE_KEYS = tuple(agent.key for agent in AGENTS if agent.core)

COLLABORATION = {
    "single": "Jeden szkic",
    "author_reviewer": "Autor i recenzent (ok. 2× koszt szkicu)",
    "two_proposals": "Dwie propozycje do wyboru (ok. 2× koszt szkicu i kontroli)",
}
# Sposób pracy dotyczy autorów szkiców w Produkcji; pozostali agenci pracują pojedynczo.
COLLABORATIVE = frozenset({"scriptwriter", "copywriter"})

# Własny agent marki ma jedno z dwóch miejsc w pracy nad szkicem, więc zawsze coś robi.
OWN_TASKS = {"check": "control", "author": "concept"}
OWN_PREFIX = "wlasny-"

MODEL_CHOICES = {
    "auto": "Automatycznie",
    "claude": "Claude",
    "gpt": "GPT",
}
