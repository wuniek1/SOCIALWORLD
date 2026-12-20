# AI Brand Studio 0.8.3

Aplikacja prowadzi markę przez pięć kroków: **Marka → Analiza → Tematy → Produkcja → Publikacja**.
Każda marka ma własny zespół agentów AI, skille, pamięć oraz wspólne centrum integracji.

## Uruchomienie (Windows)

1. Zainstaluj [Python 3.11+](https://www.python.org/downloads/) i zaznacz „Add Python to PATH”.
2. Pobierz program: zielony przycisk **Code → Download ZIP** albo [ten link](https://github.com/wuniek1/SOCIALWORLD/archive/refs/heads/main.zip).
3. Kliknij ZIP prawym przyciskiem → „Wyodrębnij wszystkie” do zwykłego folderu, np. `Dokumenty\AI Brand Studio`.
4. Kliknij dwukrotnie `START.cmd`. Przy pierwszym uruchomieniu program pobierze biblioteki.

Dane (baza i klucz szyfrujący) są w folderze `data`. Przy aktualizacji zachowaj ten folder.

## Co działa w 0.8.3

- Kreator marki w 6 krokach i edycja Brand DNA.
- Zespół startowy dobierany do formatów marki (katalog 18 ról, rdzeń 6 agentów).
- Ustawienia agenta: włączenie, model, sposób pracy, skille, przywrócenie domyślnych.
- Pamięć marki: zasady z Brand DNA i dodane ręcznie, z włączaniem i wyłączaniem.
- Integracje: klucze Claude, OpenAI, YouTube i Apify wpisywane w aplikacji, szyfrowane i sprawdzane u dostawcy.
- Analiza w zakładkach serwisów: YouTube, Instagram, TikTok, Facebook, LinkedIn. Własne konta i konkurencja
  osobno w każdym serwisie. Na YouTube dane pobierają się automatycznie; w pozostałych serwisach profile są
  zapisywane do obserwacji (automatyczne dane przez Apify w 0.8.4).
- Znajdź konkurencję na YouTube: frazy (do 5), kraj, język, okres, format i wielkość kanału. Wyniki ułożone według
  tego, ile razy najlepszy film przebił liczbę subskrypcji kanału. Dodaj do konkurencji albo pomiń na stałe.
- Szczegóły YouTube: własne kanały i konkurencja, statystyki i ostatnie 50 filmów, wynik filmu względem mediany kanału
  (osobno dla Shorts i dłuższych), wyświetlenia dziennie, reakcje. Każde odświeżenie zapisuje pomiary do historii.
- Kroki Tematy, Produkcja i Publikacja pokazują, co i w której wersji się pojawi.
- Studio odpowiada tylko na adres `127.0.0.1` / `localhost`.

## Struktura

```
backend/            FastAPI + SQLite (SQLModel)
  studio/catalog/   kroki procesu, agenci, skille, integracje
  studio/services/  logika: zespół, pamięć, szyfrowanie, test połączeń, postęp
  studio/api/       endpointy /api/...
  tests/            pytest
frontend/           React + TypeScript (Vite)
  src/pages/        ekrany
  src/components/   układ, sekcje marki, elementy interfejsu
START.cmd           uruchomienie na Windows
```

## Praca nad kodem

```
cd backend && pip install -e ".[dev]" && pytest
uvicorn studio.main:create_app --factory --port 8765 --reload

cd frontend && npm install && npm run dev     # http://localhost:5173, API przez proxy
npm run build                                  # buduje frontend/dist; commituj go razem ze zmianami w src
```

Zasada repozytorium: błąd poprawiamy u źródła, nie dopisujemy obejść obok starego kodu.

## Licencja

Wszelkie prawa zastrzeżone (All rights reserved). Szczegóły w pliku [LICENSE](LICENSE).
