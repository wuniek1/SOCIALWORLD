# Bezpieczeństwo DËNËGA

Stan po audycie z 21.12.2026 (wersja 0.36.1).

## Wersja lokalna – co chroni Studio

- **Tylko ten komputer.** Serwer słucha na 127.0.0.1, a TrustedHost odrzuca inne nazwy hosta (ochrona przed DNS rebinding).
- **Obce strony nie zmienią danych.** Żądanie zmieniające dane z przeglądarki musi przyjść ze Studio. Decydują nagłówki
  `Origin` i `Sec-Fetch-Site`; obce żądanie dostaje 403. Zamyka to CSRF, czyli formularz albo `fetch` z otwartej obcej
  strony, który próbowałby np. zaimportować markę albo zlecić płatną pracę.
- **Nagłówki przeglądarki:**
  - CSP: skrypty, fonty i połączenia tylko ze Studio; obrazy także z `https:` (miniatury kont),
  - zakaz osadzania w ramce,
  - `nosniff`, `no-referrer`, wyłączone kamera, mikrofon i lokalizacja.
- **Bez publicznej dokumentacji API.** Nie ma `/docs` ani `/openapi.json`.
- **Klucze API:**
  - zaszyfrowane Fernetem,
  - plik klucza `data/secret.key` powstaje od razu z prawami tylko dla właściciela,
  - klucze nie trafiają do eksportu ZIP,
  - w logach diagnostycznych klucze, tokeny i podpisy adresów są zamazywane (zostają 4 ostatnie znaki).
- **Pliki:**
  - wysyłane pliki mają listę dozwolonych rozszerzeń (bez SVG i HTML) i limity rozmiaru,
  - pliki serwujemy z `nosniff`,
  - ścieżki pochodzą z bazy albo są sprawdzane wzorcem,
  - import ZIP czyta tylko wpisy z dozwolonych folderów i w granicy rozmiaru.
- **Materiały nowej marki (ZIP, PDF, SVG, fonty, dokumenty):**
  - najwyżej 300 plików i 1 GB, liczone w trakcie rozpakowywania; paczka w paczce tylko jeden poziom w głąb,
  - nazwy na dysku nadaje Studio, a nazwa z paczki służy tylko do pokazania; rodzaj pliku sprawdzamy po zawartości,
  - SVG traci skrypty, animacje, odnośniki i pliki z zewnątrz, a encje poza prostymi podstawieniami są odrzucane,
  - oryginałów nie serwujemy: na ekran trafia strona albo obraz narysowany od nowa,
  - treść plików idzie do modelu jako dane, a wynik zatwierdza człowiek; po utworzeniu marki albo porzuceniu pliki są usuwane.
- **Pliki od dostawców (SSRF).** Klipy pobieramy tylko z publicznych adresów `https`, także po przekierowaniach (nie z sieci lokalnej), z limitem 500 MB.
- **Publikacja na konta (Zernio):**
  - hasło do serwisu podaje się tylko na jego stronie, a tokeny kont przechowuje Zernio; Studio zna identyfikatory kont,
  - nic nie wychodzi bez kliknięcia zgody, a zgoda dotyczy jednego materiału, konta i terminu,
  - jeden klucz może obsługiwać wiele marek: serwer pokazuje tylko konta z profilu danej marki i sprawdza go ponownie
    przed każdą publikacją, bo samo Zernio przyjęłoby post na każde konto pod tym kluczem,
  - pliki idą na podpisany adres magazynu bez klucza API; w wersji SaaS klucz Zernio jest kluczem platformy.
- **ffmpeg** dostaje listę argumentów, bez powłoki; kolory marki są sprawdzane (`#RRGGBB`).
- **Zależności:**
  - `pip-audit` i `npm audit`: 0 znanych podatności,
  - dolne granice wersji w `pyproject.toml` wykluczają podatne wydania,
  - React Router 7.18.8, Vite 8.

## Przed wersją SaaS (wymagane)

1. **Konta i logowanie.** Hasła w Argon2id, logowanie dwuskładnikowe, reset hasła przez e-mail z krótkim tokenem,
   blokada po kilku nieudanych próbach.
2. **Sesje.** Ciasteczko `HttpOnly`, `Secure`, `SameSite=Lax`, rotacja po logowaniu, token CSRF dla żądań zmieniających
   dane. Obecny strażnik pochodzenia zostaje jako dodatkowa warstwa.
3. **Rozdzielenie klientów (tenant isolation).** Każda marka należy do organizacji. Każde zapytanie filtruje po
   organizacji zalogowanej osoby, na poziomie zależności FastAPI, nie w pojedynczych endpointach. Testy na próby
   dostępu do cudzej marki.
4. **Klucze API klientów:**
   - szyfrowane kluczem z menedżera sekretów (KMS / Vault), osobnym dla każdej organizacji,
   - nigdy w bazie razem z kluczem szyfrującym,
   - rotacja kluczy.
5. **Baza i pliki.** PostgreSQL zamiast SQLite. Pliki w magazynie obiektowym z podpisanymi, krótko ważnymi adresami. Kopie zapasowe szyfrowane.
6. **HTTPS wszędzie.** HSTS i TLS 1.2+. Serwer za reverse proxy.
7. **Limity.** Rate limiting logowania i kosztownych akcji (AI, wideo), limity rozmiaru żądań, kolejka zadań w tle
   z limitem na organizację (zamiast wątków w procesie serwera).
8. **Wysyłane pliki.** Skanowanie antywirusowe. PDF, SVG i fonty otwierane w osobnym, odizolowanym procesie z limitem czasu
   i pamięci (dziś w procesie Studia). Limit rozmiaru żądania na reverse proxy. Obrazy zawsze przepisane przez Pillow (bez metadanych). Pliki dla
   klientów z osobnej domeny.
9. **Dziennik zdarzeń (audit log).** Logowania, zmiany kluczy, eksporty i usunięcia marek. Logi bez danych osobowych
   i bez treści promptów.
10. **RODO:**
    - umowy powierzenia z dostawcami AI,
    - eksport i usunięcie danych na żądanie,
    - okres przechowywania danych,
    - zgody dla e-maili partnerów w CRM.
11. **Treści z sieci w promptach (prompt injection).** Agenci czytają strony i opisy kont. Agenci nie mają dziś
    narzędzi wykonujących akcje, a każda płatna lub publiczna akcja wymaga zatwierdzenia przez człowieka – tak ma zostać.
12. **Proces.**
    - `pip-audit` i `npm audit` w CI przy każdym wydaniu,
    - Dependabot,
    - test penetracyjny przed startem.
