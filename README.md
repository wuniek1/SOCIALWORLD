# AI Brand Studio 0.8.5

Aplikacja prowadzi markę przez pięć kroków: **Marka → Analiza → Tematy → Produkcja → Publikacja**.
Każda marka ma własny zespół agentów AI, skille, pamięć oraz wspólne centrum integracji.

## Uruchomienie (Windows)

1. Zainstaluj [Python 3.11+](https://www.python.org/downloads/) i zaznacz „Add Python to PATH”.
2. Pobierz program: zielony przycisk **Code → Download ZIP** albo [ten link](https://github.com/wuniek1/SOCIALWORLD/archive/refs/heads/main.zip).
3. Kliknij ZIP prawym przyciskiem → „Wyodrębnij wszystkie” do zwykłego folderu, np. `Dokumenty\AI Brand Studio`.
4. Kliknij dwukrotnie `START.cmd`. Przy pierwszym uruchomieniu program pobierze biblioteki.

Dane (baza i klucz szyfrujący) są w folderze `data`. Przy aktualizacji zachowaj ten folder.

## Co działa w 0.8.5

- Kreator marki w 7 krokach (z opcjonalnymi linkami do własnych kont) i edycja Brand DNA.
- Moje konta: konta marki w każdym serwisie, potrzebne do publikacji (połączenie do publikacji w 0.9.2).
  Kanał YouTube dodany bez klucza zapisuje się i pobiera dane po podłączeniu klucza.
- Zespół startowy dobierany do formatów marki (katalog 18 ról, rdzeń 6 agentów).
- Ustawienia agenta: włączenie, model, sposób pracy, skille, przywrócenie domyślnych.
- Pamięć marki: zasady z Brand DNA i dodane ręcznie, z włączaniem i wyłączaniem.
- Integracje: klucze Claude, OpenAI, YouTube i Apify wpisywane w aplikacji, szyfrowane i sprawdzane u dostawcy.
- Analiza: jedna wyszukiwarka konkurencji dla całego internetu. Łowca trendów (Claude z wyszukiwaniem w sieci)
  znajduje najaktywniejsze konta na YouTube, Instagramie, TikToku, Facebooku i LinkedInie, z uzasadnieniem.
  YouTube API dokłada liczby i ocenę viralowości kanałów. Wyniki i obserwowane konta filtrujesz listą „Serwis”.
  Przyciski „Obserwuj” i „Pomiń”; pominięte konta nie wracają. Ręczne dodanie: link, serwis rozpoznaje się sam.
  Analiza dotyczy tylko konkurencji; krok jest zaliczony, gdy obserwujesz co najmniej jedno konto.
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
