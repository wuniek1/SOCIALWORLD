# DËNËGA – wskazówki dla Claude

Studio kreatywne AI (dawniej AI Brand Studio). Repozytorium: https://github.com/wuniek1/SOCIALWORLD (gałąź `main`).
Użytkownik pisze po polsku – odpowiadaj po polsku. Nazwa w tekstach: **DËNËGA** (oba Ë), w adresach i plikach: `denega`.

## Zasady pracy

- Czysty, schludny i przejrzysty kod. Błędy usuwamy u źródła albo nadpisujemy; nie dobudowujemy warstw poprawek.
  Po każdej zmianie przejrzyj kod i usuń to, co niepotrzebne.
- Grafika i wideo: najlepsze narzędzia i modele (jakość i powtarzalność ważniejsze niż cena). Oszczędzamy na tekstach
  i formularzach (pamięć podręczna promptów, tańszy model do prostych formularzy).
- Nie zmieniamy działających funkcji bez prośby. Workflow 5 kroków zostaje.
- Każda płatna albo publiczna akcja wymaga zatwierdzenia przez człowieka (wycena przed zleceniem wideo, plan Steru).
- Bezpieczeństwo:
  - klucze API wpisuje się tylko w aplikacji, nigdy w czacie,
  - klucze szyfruje Fernet (`data/secret.key`); nie trafiają do eksportu ZIP ani do logów,
  - diagnostyka bez treści promptów,
  - Studio odpowiada tylko na localhost.
  - Zasady i plan pod SaaS: `SECURITY.md`.
- Nie używaj nieoficjalnych serwerów MCP Higgsfield (biorą ciasteczka logowania). Nie wypychaj tagów.

## Bramka przed każdym commitem (wszystko musi przejść)

```bash
cd backend && ruff check . && vulture studio tests --min-confidence 70
set -o pipefail; python3 -m pytest -q > /tmp/pytest.txt 2>&1; echo $?   # wynik z pliku, nie przez | tail
cd ../frontend && npx tsc --noEmit --noUnusedLocals --noUnusedParameters -p . && npm run build   # dist jest w repo
pip-audit; npm audit   # przy zmianie zależności
```

Wersja w 3 miejscach: `backend/studio/__init__.py` (stąd czyta ją `pyproject.toml`), `frontend/package.json`,
`frontend/package-lock.json`; opis zmian na górze `README.md`. Commit `X.Y.Z: opis po polsku`, push do `main`.

## Uruchomienie

- Windows: `START.cmd` (venv, `pip install -e backend` tylko po zmianie `backend/pyproject.toml`, `python -m studio`
  na 127.0.0.1:8765, potem przeglądarka).
- Ręcznie: `cd backend && python -m uvicorn studio.main:create_app --factory --host 127.0.0.1 --port 8765`.
- Interfejs w trybie deweloperskim: `cd frontend && npm run dev` (proxy `/api` na 8765).
- Dane: folder `data` (SQLite w trybie WAL, pliki marek, logi w `data/logs`). Przy aktualizacji zostaje.

## Architektura

**Backend** (`backend/studio`, FastAPI + SQLModel + SQLite):
- `main.py` – składanie aplikacji, middleware (`TrustedHost`, `security.Guard`), harmonogram zadań
  (`topic_jobs`, `refresh_jobs`, `lessons`, `publishing.check_due`).
- `models.py` – tabele; `migrations.py` – kroki jednorazowe i automatyczne dodawanie brakujących kolumn.
- `api/` – endpointy (jeden plik na obszar). `services/` – logika.
- `catalog/` – dane stałe: proces (5 kroków i nazwy modułów), agenci, skille, ceny, układy, style, głosy.
- Zadania w tle: `services/jobs.py` (`JobContext`, `launch`; w testach inline). Zamykanie: `__main__.py` (Ctrl+C czeka tylko
  na zadania w toku; długie połączenia muszą kończyć się po `app.state.stopping`).
- Modele: `services/llm.py` (`brain_for`, `light=True` → tańszy Claude), `claude.py`, `openai.py`;
  wideo `higgsfield.py` (Kling), głos i muzyka `elevenlabs.py`, montaż `montage.py` (ffmpeg), grafiki `graphics.py`.
- Prompty: `catalog/standards.py` (standard pracy na rodzaj zadania, dołącza go `prompts.system_prompt`),
  `services/visual_prompts.py` (budowa promptów obrazu i wideo; zakaz napisów i miejsce na tekst dopisuje kod). Nowy prompt:
  materiał, wynik, kryteria i przykład, bez powtarzania standardu.
  Najpierw pomysł, potem prompt: `services/direction.py` (raz na projekt) wymyśla pomysły o różnej budowie, a wybrany
  decyduje o formie tekstu, obrazu i ruchu. Kolejność oceny: jasny, prawdziwy, przydatny, dopiero potem inny. Nie dodawaj do
  poleceń stałych układów (hak, kroki, puenta, zbliżenie). Wzorce tekstów właściciela („tak”, „nie”, powód):
  `services/samples.py`; uczą zasad, nie motywów.
  Sposób opowiadania marki: `services/storytelling.py` (raz na markę, w Pamięci). Potem `services/prompt_check.py`
  przepisuje słabe prompty przed płatnym generowaniem. Żaden prompt ani przykład (`catalog/prompt_examples.py`) nie może
  narzucać estetyki jednej marki. Opis marki to pomoc w zrozumieniu, obowiązują tylko zakazy i zasady z pamięci marki.
  Role bez własnego wywołania modelu doradzają wykonawcom (`ADVISORS` w `catalog/agents.py`).
- First Wave (kreator nowej marki, krok przed falą, nie szósty moduł): `services/first_wave.py` + `api/first_wave.py` na szkicu
  `BrandDraft`; marka powstaje przez `portable.create_brand`. Nazwa, hasło i widełki kosztu: tylko `catalog/first_wave.py`.
- Logo: `services/logo.py` (projekt, model graficzny, ocena jurora i poprawki, wspólne dla marki i szkicu; polecenia na górze pliku)
  i `services/logo_art.py` (SVG w rolach główny/akcent/tło, obrys obrazu, litery nazwy, złożenie `Design`, trzy wersje).
  Z kluczem Recraft (`services/recraft.py`) Claude pisze tylko brief (`VECTOR_CRAFT`), a znaki rysuje Recraft w wybranym stylu, bez jurora. Rodzaje, próg oceny i ceny: `catalog/logo.py`.
- Fonty: `catalog/fonts.py` (pliki w `assets/fonts`); do grafik i napisów zawsze przez `branding.font_path`.
- Zdjęcia do zachowania (`services/subjects.py`, `ProductionItem.subjects`): prawdziwy produkt, osoba albo miejsce. Rolę każdego
  obrazu wysłanego do generatora nazywa `visual_prompts.References`; wzorce stylu z Brandingu niosą tylko smak.
- Własne nagrania w rolce (`services/recordings.py`): fragment w sekundach źródła w `ProductionItem.recordings`, a po planie
  w `scenes[].recording`. Długość sceny w rolce liczy `recordings.length`; `scene["duration"]` to zawsze czas zdania lektora.
- Montaż rolki: jeden zapis `Edit` (`services/editing.py`) dla rolki Załogi (`crew`) i poprawionej w edytorze (`plan["edit"]`,
  `api/editor.py`), jeden montaż w `montage.render`. Podgląd w przeglądarce (`frontend/src/editor/Stage.tsx`) używa tych samych
  obrazów z serwera i liczb z `catalog/editing.py`: zmiana wyglądu w montażu wymaga tej samej zmiany w podglądzie.
- Załoga: `services/team.py`; własny agent marki to `TeamMember` z `task` (`check` ocenia każdy szkic, `author` pisze na zlecenie).
- Publikacja: `services/publishing.py` (plan, pakiet, wyniki) i `services/delivery.py` (zgoda, wysyłka i stan przez Zernio;
  klient w `zernio.py`, łączenie kont w `api/connect.py`). Jeden klucz obsługuje wiele marek: konta każdej leżą w jej
  profilu Zernio i serwer sprawdza ten profil przed każdą publikacją. Adres powrotu z logowania: `STUDIO_PUBLIC_URL`.
- Pętla uczenia: `services/results.py` (wyniki publikacji i ich siła), `services/lessons.py` (cotygodniowe propozycje wniosków).
  Do agentów trafia tylko wniosek zatwierdzony (`MemoryEntry.status`), a liczbę dowodów liczy kod, nie model.
- Koszty: `services/usage.py` + `services/costs.py` (cele w `PURPOSES`, budżet marki).
- Przypływ i Ster: `services/overview.py` (fala, praca w tle, decyzje, błędy, kalendarz), `api/overview.py` (SSE
  `/api/brands/{id}/stream`), `services/ster.py` (polecenie → plan projektu).

**Frontend** (`frontend/src`, React 18 + React Router 7 + Vite 8, bez biblioteki UI):
- `main.tsx` – trasy; `components/Layout.tsx` – menu marki i pasek (Koszty, Integracje i Przenieś markę działają w marce i poza nią, więc w marce linkuj względnie: `../ustawienia`); `live.ts` – strumień zmian (SSE) z zapasowym odpytywaniem.
- Ekrany: `pages/Home.tsx` (powitanie), `pages/NewBrandPage.tsx` (trzy drogi do marki), `pages/FirstWavePage.tsx` (kreator), `pages/FlowPage.tsx` (Przypływ), `pages/EditorPage.tsx` (edytor wideo na całym ekranie; części w `editor/`, zmiany montażu w czystym `edit.ts`), moduły w `pages/*Page.tsx`.
- Wspólne: `components/Ster.tsx` (Ctrl K), `Notifications.tsx`, `Wave.tsx`, `WeekCalendar.tsx`, `CrewPlan.tsx`, `Icon.tsx`,
  `charts.tsx` (`Sparkline`, `Bar`, `ScoreRing`), `ui.tsx` (przyciski, pola i układ ekranu).
- Układ ekranu: `PageHeader` (małe ustawienia modułu w `meta`), `Tabs`, `Sections` (ustawienia zamiast przewijania),
  lista albo tabela, a szczegóły w `Drawer`; drobne ustawienia w `Popover`, wyjaśnienia w `Hint`, usuwanie przez `ConfirmButton`.
- Nazwa marki na ekranie zawsze przez `components/BrandName.tsx` (logo z `branding.emblem` albo kropka).
- Styl: `styles.css` z tokenami księgi marki, skala 15 px, kontrolki 36 px; fonty i logo w `src/assets`.
  Tekstu użytkownika nie ucinamy w polach edycji (`Field` rośnie z treścią).

**Testy** (`backend/tests`, pytest): atrapy dostawców `fake_claude.py`, `fake_openai.py`, `fake_media.py`, `fake_zernio.py`, `fake_youtube.py`, `fake_apify.py`.

## Moduły (5 kroków fali)

| Krok | Moduł | Ścieżka | Co robi |
|---|---|---|---|
| 01 | Brand Compass | `marka` | Brand DNA, styl wizualny, głos |
| 02 | Virtual Hunter | `analiza` | konta, konkurencja, raporty PDF |
| 03 | Amber Finder | `tematy` | cotygodniowe tematy z wynikiem 0–100 |
| 04 | Wave Studio | `produkcja` | szkice, kontrole, grafiki, rolki wideo |
| 05 | High Tide | `publikacja` | kalendarz, publikacja na połączone konta, pakiet, wyniki, wnioski |
| – | Harbor | `odbiorcy` | segmenty, targetowanie, partnerzy |

Start marki: Przypływ (`przyplyw`). Ekran główny: powitanie z imieniem (`/api/profile`, `/api/welcome`).

## Marka DËNËGA (księga marki)

- Kolory:
  - Słońce `#FFDB26` – główne działanie i bieżący wybór,
  - Bursztyn `#FFB300` – akcenty i najechanie,
  - Poświata `#FFF1A8` – zaznaczenie,
  - Papier `#FFFCF3` – tło,
  - Grafit `#1B1B18` – tekst,
  - Popiół `#58584F` – opisy,
  - Piasek `#DFDED5` – podziały.
- Fonty: Space Grotesk 700 (nagłówki), DM Sans 400/700 (tekst).
- Logo z pliku SVG, nigdy z fontu: na jasnym tle wersja Kolor, na żółtym Grafit, na ciemnym Jasne.
- Hasło: „Twórz kolejną falę.” / „Create the next wave.”
- Język: „Mów jak redaktor” – zacznij od konkretu, wyjaśnij dlaczego, zostaw decyzję i pokaż następny krok.
- Kontrast WCAG AA; kolor zawsze z podpisem lub znakiem.
