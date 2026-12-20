# AI Brand Studio 0.8.0

Aplikacja prowadzi markę przez pięć kroków: **Marka → Analiza → Tematy → Produkcja → Publikacja**.
Każda marka ma własny zespół agentów AI, skille, pamięć oraz wspólne centrum integracji.

## Uruchomienie (Windows)

1. Zainstaluj [Python 3.11+](https://www.python.org/downloads/) i zaznacz „Add Python to PATH”.
2. Pobierz `AI-Brand-Studio-*.zip` z [Releases](https://github.com/wuniek1/SOCIALWORLD/releases).
   Przycisk „Code → Download ZIP” daje sam kod, bez zbudowanego interfejsu.
3. Kliknij ZIP prawym przyciskiem → „Wyodrębnij wszystkie” do zwykłego folderu, np. `Dokumenty\AI Brand Studio`.
4. Kliknij dwukrotnie `START.cmd`. Przy pierwszym uruchomieniu program pobierze biblioteki.

Jeśli masz zainstalowany Node.js, `START.cmd` zbuduje interfejs sam, także z kodu pobranego z GitHuba.

Nowa paczka powstaje automatycznie po opublikowaniu wydania: Releases → Draft a new release → tag np. `v0.8.1` → Publish release. Po około 2 minutach ZIP pojawia się w wydaniu.

Dane (baza i klucz szyfrujący) są w folderze `data`. Przy aktualizacji zachowaj ten folder.

## Co działa w 0.8.0

- Kreator marki w 6 krokach i edycja Brand DNA.
- Zespół startowy dobierany do formatów marki (katalog 18 ról, rdzeń 6 agentów).
- Ustawienia agenta: włączenie, model, sposób pracy, skille, przywrócenie domyślnych.
- Pamięć marki: zasady z Brand DNA i dodane ręcznie, z włączaniem i wyłączaniem.
- Integracje: klucze Claude, OpenAI, YouTube i Apify wpisywane w aplikacji, szyfrowane i sprawdzane u dostawcy.
- Kroki Analiza, Tematy, Produkcja i Publikacja pokazują, co i w której wersji się pojawi.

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
npm run build                                  # buduje frontend/dist serwowany przez backend
```

Zasada repozytorium: błąd poprawiamy u źródła, nie dopisujemy obejść obok starego kodu.

## Licencja

Wszelkie prawa zastrzeżone (All rights reserved). Szczegóły w pliku [LICENSE](LICENSE).
