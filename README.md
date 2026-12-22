# DËNËGA 0.51.0

Studio kreatywne AI (dawniej AI Brand Studio). Prowadzi markę przez pięć modułów fali:
**Brand Compass → Virtual Hunter → Amber Finder → Wave Studio → High Tide** (marka, analiza, tematy, produkcja, publikacja).
Każda marka ma własny zespół agentów AI, skille, pamięć oraz wspólne centrum integracji.

## Uruchomienie (Windows)

1. Zainstaluj [Python 3.11+](https://www.python.org/downloads/) i zaznacz „Add Python to PATH”.
2. Pobierz program: zielony przycisk **Code → Download ZIP** albo [ten link](https://github.com/wuniek1/SOCIALWORLD/archive/refs/heads/main.zip).
3. Kliknij ZIP prawym przyciskiem → „Wyodrębnij wszystkie” do zwykłego folderu, np. `Dokumenty\Denega`.
4. Kliknij dwukrotnie `START.cmd`. Przy pierwszym uruchomieniu program pobierze biblioteki.

Dane (baza i klucz szyfrujący) są w folderze `data`. Przy aktualizacji zachowaj ten folder.

## Co działa w 0.51.0

- **Edytor wideo.** Gotową rolkę otwierasz w Wave Studio przyciskiem „Otwórz w edytorze”. Tniesz, skracasz, przestawiasz
  i zamieniasz ujęcia na osi czasu, a lektor, napisy i teksty jadą razem ze swoim ujęciem.
- **Warstwy.** Na ujęcia kładziesz tekst, zdjęcia, grafiki, logo i filmy: z ramką, kryciem, efektem koloru i sposobem wejścia.
  Przezroczyste PNG zostaje przezroczyste. Do ujęć są przejścia, przybliżenie i ruch kadru.
- **Dźwięk.** Osobna głośność lektora, muzyki i każdego nagrania, własna muzyka z Materiałów. Napisy można poprawić albo wyłączyć.
- **Bez kosztów i bez ryzyka.** Zmiany zapisują się same i nic nie kosztują, a „Cofnij” działa krok po kroku. Nowy plik powstaje
  dopiero po „Zapisz nową wersję”, a wersja Załogi czeka obok.

## Co działało w 0.50.0

- **Własne nagranie w rolce.** Do każdej sceny możesz wstawić film z Materiałów, od wybranej do wybranej sekundy, z oryginalnym
  dźwiękiem albo pod lektorem. Wybrane przed zleceniem oszczędza klip AI, a w gotowej rolce nic nie kosztuje. Napisy powstają
  tylko ze słów lektora.

## Co działało w 0.49.0

- **Mniej „obrazu z AI”.** Wykończenie wynika z tego, co pokazujemy: rozmowa i praca wyglądają jak nagrane na miejscu, a filmowy
  obraz zostaje dla tematów, które go potrzebują. Ludzie są czymś zajęci, zamiast pozować.
- **Ocena wizualna** wyłapuje obrazy zbyt idealne i proponuje zwyczajniejszą wersję tej samej sceny.
- **Materiał o faktach** zaczyna się od czegoś znanego, dzieli role między sceny i podaje liczby tylko ze źródłem. Studio nie
  wymyśla ekspertów: pokazuje ich wyłącznie z nagrań marki.

## Co działało w 0.48.0

- Wersja testowa: łączenie kont i publikacja przez Zernio (0.41.0), kreator logo (0.42.0) i nowe prompty z pętlą nauki
  (0.43.0–0.47.0) działają razem. Wyniki pobrane z Zernio trafiają też do pętli nauki.

## Co działało w 0.47.0

- **Prosty pomysł może wygrać.** Załoga ocenia pomysły po kolei: czy są jasne, prawdziwe i przydatne. Dopiero wśród takich
  wybiera ten, który nie powtarza ostatnich materiałów. Zmyślony albo niejasny odpada, choćby był oryginalny.
- **Naturalny język.** Autor pisze tak, jak człowiek z tej firmy powiedziałby to na głos. Strażnik marki wskazuje zdania,
  które brzmią jak hasło albo automat, i nie wygładza tych osobistych.
- **Wzorce tekstów.** W Pamięci marki dodajesz prawdziwe teksty z oceną „tak” albo „nie” i powodem. Załoga uczy się z nich sposobu
  mówienia, bez przepisywania zdań. Uczą też opisy, które sam poprawisz i zatwierdzisz.

## Co działało w 0.46.1

- **Opis obrazu.** Pod każdą grafiką widać opis, z którego powstała. Możesz go poprawić albo wkleić własny: Studio go nie
  przepisuje, dodaje tylko kadrowanie, zasady (bez napisów, naturalni ludzie) i rolę dołączonych zdjęć.
- Przy takim obrazie wybierasz jakość: średnią albo wysoką.

## Co działało w 0.46.0

- **Zdjęcia do zachowania.** W projekcie wybierasz do 4 zdjęć z Materiałów: produkt, osobę albo miejsce, które mają wyglądać
  jak naprawdę. To co innego niż wzorce stylu z Brandingu. Może to być sam trudny detal, a resztę zbuduje opis.
- **Jedna sesja zamiast przypadkowych kadrów.** Przy takich zdjęciach kolejne grafiki i kadry rolki powstają w tym samym
  miejscu i świetle, a ocena wizualna porównuje wynik ze zdjęciami.
- Rolka ze zdjęciami do zachowania wymaga podłączonego OpenAI, bo to ono rysuje pierwszy kadr.

## Co działało w 0.45.0

- **Najpierw pomysł, potem prompt.** Do każdego materiału powstaje kilka pomysłów o różnej budowie. Studio odrzuca te, które po
  wymianie rekwizytów podpisałaby inna marka, i te, które powtarzają budowę ostatnich materiałów. Wybrany pomysł decyduje
  o formie tekstu, obrazu i ruchu. Widać go w projekcie w „Pomysł”.
- **Każda marka opowiada po swojemu.** Przy pierwszym materiale Załoga znajduje sposób opowiadania, który wynika z jej pracy.
  Zobaczysz go w Pamięci marki, w „Jak opowiadamy”, i możesz go wyłączyć.
- Polecenia dla autora, Grafika i Reżysera nie narzucają już haka, kroków, puenty ani zbliżeń przedmiotów. Kontrola nie
  poprawia nietypowej formy w stronę zwykłego posta.
- **Rolka bez słów:** gdy pomysł obywa się bez lektora, powstaje sam obraz z muzyką.

## Co działało w 0.44.0

- **Wyniki uczą kolejną falę.** Raz w tygodniu Analityk wyników sam proponuje, co powtórzyć, a czego unikać. Działa, gdy włączony
  jest cotygodniowy przegląd tematów, a przerwę w pracy Studia nadrabia po starcie. Nie rusza, gdy nie ma nowych wyników.
- **Ty decydujesz.** Propozycje czekają w Przypływie i High Tide. Do pamięci marki trafiają dopiero zatwierdzone, a nowy
  wniosek może zastąpić nieaktualny. Odrzucone nie wracają.
- **Mała próba to nie reguła.** Wniosek z mniej niż 3 publikacji ma znak „Do sprawdzenia” i tak widzą go agenci. Publikacje
  młodsze niż 3 dni i bez punktu odniesienia niczego nie potwierdzają.
- **Prawdziwe wyniki trafiają do przeglądu tematów i do kierunku materiału,** czyli do tekstu, obrazu i ruchu. Przegląd tematów
  dostaje też luki konkurencji z ostatniego raportu.
- Przypływ przypomina o publikacjach bez wyników.

## Co działało w 0.43.0

- **Kierunek materiału:** zanim powstanie szkic, Studio ustala dla kogo on jest, w jakiej chwili trafia do odbiorcy, co ma
  on poczuć i jak ma wyglądać ten jeden materiał. Ten sam kierunek dostają autor, Strażnik marki, Grafik i Reżyser wideo.
  Uczy się na Twoich uwagach i hakach przyjętych bez poprawek, a wyglądu ostatnich materiałów nie powtarza.
- **Kontrola promptów przed płatnym generowaniem:** słabe opisy obrazów i ujęć są pisane od nowa, zanim za nie zapłacisz.
- **Opis marki pomaga ją zrozumieć, a nie narzuca wzoru.** Zawsze obowiązują prawda, zakazy, zasady z pamięci marki, jej nazwa
  i logo. Zalecenia głosu, styl obrazów i kolory to punkt wyjścia.
- **Cała Załoga ma wpływ na wynik:** wskazówki i własne skille Dyrektora kreatywnego, Fotografa, Storyboard Artist
  i pozostałych doradców trafiają do tego, kto wykonuje zadanie. Wcześniej nie działały.
- **Standardy promptów według zadania:** strategia i nazwy, teksty, analiza, ocena, obraz i wideo. Każdy agent dostaje
  standard swojej pracy, także własny agent marki. Są w `backend/studio/catalog/standards.py`.
- **Nazwy w First Wave** przechodzą przez sześć kryteriów, a przy każdej widać też jej słabą stronę. Załoga dostaje opis
  właściciela: wyróżnik, odbiorców i charakter marki.
- **Grafiki:** jeden styl na całą serię. Nowe tło pojedynczego slajdu pasuje do pozostałych.
- **Wideo:** osobny opis wyglądu kadru i osobny opis ruchu dla Kling. Postacie są opisane tak samo w każdej scenie, a muzyka
  ma tempo, tonację i przebieg.
- **Autor szkicu** zna źródła tematu i ich weryfikację, a bez wybranego segmentu pisze do jednego z głównych odbiorców marki.
- Oceny mają opisaną skalę: od 85 do publikacji, 70–84 drobne poprawki, poniżej 70 wymaga pracy.

## Co działało w 0.42.0

- **Kreator logo** w First Wave (krok przed Załogą) i w Brandingu istniejących marek. Najmocniejszy Claude zaczyna od jednej
  prawdy o marce i projektuje różne rodzaje: logotyp z przerobioną literą, monogram, emblemat i symbol. Znak ma grubość liter
  nazwy. Po podłączeniu OpenAI część logo maluje ChatGPT w wysokiej jakości, a Studio zamienia obraz na wektor z ostrymi rogami.
- Juror ocenia każde logo: związek z marką, oryginalność, dojrzałość, wykonanie i czytelność na awatarze. Od razu
  widać najwyżej cztery najlepsze, a słabsze czekają w zwiniętej liście, każde z oceną i powodem. W logotypie sprawdź
  pisownię nazwy przed zapisem.
- Opisujesz poprawkę własnymi słowami i widzisz logo na jasnym i ciemnym tle, na awatarze i grafice. Cena jest przy każdym
  przycisku.
- **Recraft** w Integracjach jest nieobowiązkowy. Z jego kluczem wybierasz styl, Claude pisze brief (charakter, problemy
  odbiorców, konkretny motyw), a Recraft rysuje cztery znaki. Oceniasz je sam, ok. 0,60 USD za rundę. Bez środków na saldzie
  Recraft runda nie startuje i nic nie kosztuje.
- Nowa runda jest na górze listy, a wcześniejsze propozycje są zwinięte pod nią.
- Wybrane logo zapisuje trzy wersje: PNG z przezroczystym tłem i SVG do druku. Studio nie sprawdza podobieństwa do cudzych znaków.
- Logo widać przy nazwie marki w menu, na ekranie powitania, w przycisku powrotu i w Sterze. Poziome logo wgrane z pliku
  zastępuje nazwę. Bez logo zostaje kropka w kolorze marki.

## Co działało w 0.41.0

- **Łączenie własnych kont** (Moje konta → konto → „Połącz konto”): Instagram, TikTok, YouTube, Facebook i LinkedIn.
  Logujesz się na stronie serwisu, a Studio nie widzi hasła. Potrzebny jest klucz Zernio w Integracjach.
- **Publikacja z High Tide:** podgląd materiału, opisu i konta, wybór „od razu” albo „w terminie”, oznaczenie treści AI
  i ustawienia wymagane przez serwis. Bez Twojego kliknięcia nic nie wychodzi, a zlecenie można wycofać przed terminem.
- Ponowienie po błędzie albo zerwanym połączeniu najpierw sprawdza, czy post już powstał, więc nie publikuje go dwa razy.
- Grafiki oznaczone jako AI trafiają na TikToka jako szkic: TikTok pozwala je opublikować tylko w swojej aplikacji.
- Adres posta i wyniki z Zernio wracają same do High Tide. Publikacja z pakietu (ZIP) działa jak dotąd.
- Sprawdzone na atrapie Zernio, jeszcze nie na prawdziwym kluczu i kontach.

## Co działało w 0.40.0

- **First Wave: nowa marka z pomocą DËNËGA.** „Dodaj markę” ma trzy drogi: tworzysz z nami, wpisujesz własną albo przenosisz.
  Opisujesz pomysł, a Strateg sprawdza rynek i proponuje trzy kierunki (opis, głos, kolory, fonty, układ grafik) oraz nazwy.
  Wybierasz i poprawiasz, a Załoga dostaje wskazówki, skille, zasady i segmenty odbiorców. Marka powstaje po zatwierdzeniu.
- Praca trwa w tle, a do rozpoczętej marki można wrócić. Koszt widać w kreatorze i w Kosztach, także dla porzuconych szkiców.
- Logo na start to nazwa złożona fontem marki, bez kosztów. Studio nie sprawdza, czy nazwa, domena i znak towarowy są wolne.
- **Font wybrany z listy w Brandingu trafia do grafik i napisów w rolkach.** Wcześniej działał tylko wgrany plik, a font z listy
  zastępował DM Sans. Lista ma 19 krojów na licencji OFL z polskimi znakami, a ich pliki są w programie.

## Co działało w 0.38.4

- **Ctrl+C zamyka Studio od razu**, także przy otwartej karcie przeglądarki. Gdy Załoga pracuje, Studio najpierw kończy
  zlecone zadania (często już opłacone) i samo się zamyka. Drugie Ctrl+C przerywa je natychmiast.
- Zadanie przerwane zamknięciem Studia można zlecić ponownie zaraz po starcie, a nie dopiero po 20 minutach.
  Dotyczy to też animacji grafik, które wcześniej zostawały „w toku” na zawsze.

## Co działało w 0.38.3

- **Szybszy start:** `START.cmd` instaluje biblioteki tylko wtedy, gdy zmieni się ich lista (`backend/pyproject.toml`),
  a nie przy każdym uruchomieniu. Kolejne starty działają też bez internetu. Pomiar na Windows w GitHub Actions: 5,3 s → 1,2 s.

## Co działało w 0.38.2

- **Koszty, Integracje i Przenieś markę** otwarte z marki zostają w jej menu, więc wracasz do pracy jednym kliknięciem.
  Poza marką (także po wejściu prosto z adresu) na pasku jest przycisk powrotu do ostatnio otwartej marki.

## Co działało w 0.38.1

- **Pamięć marki** pokazuje zasady w grupach: „Tak mówimy”, „Tego unikamy”, „Co działa” i „Dodane zasady”.
  Źródło, wyłącznik i usuwanie są po kliknięciu zasady, a nową dodajesz przyciskiem w nagłówku.

## Co działało w 0.38.0

- Moje konta: dowolna liczba kont w każdym serwisie i „Inne konto” (nazwa i link, np. blog, Threads, newsletter).
  Inne konto wybierzesz w High Tide, a wyniki jego publikacji wpiszesz ręcznie.
- High Tide i ekran powitalny pokazują, na które konto idzie materiał.
- Załoga: „Dodaj agenta” tworzy własnego agenta marki. Agent sprawdza każdy nowy szkic albo pisze szkice, które mu zlecisz.
  Ma instrukcję, model i skille, można go wyłączyć i usunąć, a do 10 własnych agentów przenosi się z marką w pliku ZIP.

## Co działało w 0.37.6

- Zdjęcia profilowe przy kontach: Virtual Hunter, wyniki wyszukiwania, Moje Konta, partnerzy w Harbor i panele szczegółów.
  Bez zdjęcia widać inicjał, a znaczek serwisu jest w rogu.
- Studio trzyma małe kopie zdjęć w folderze marki, bo adresy z Instagrama i TikToka wygasają po kilku dniach.
  Kopie powstają przy odświeżaniu kont albo przy pierwszym wyświetleniu i nic nie kosztują.
- Strony na Facebooku też dostają zdjęcie, z tego samego płatnego odświeżenia co posty.

## Co działało w 0.37.5

- Przycisk Steru ma ikonę koła sterowego zamiast napisu. Nazwa i skrót są w podpowiedzi.
- Harbor: nazwa segmentu ma całą szerokość kafelka. Długie treści nie rozciągają listy w Sterze ani powiadomień.

## Co działało w 0.37.4

- Ster: przechodzenie po liście ekranów i zadań strzałkami albo myszą nie gasi już ekranu.

## Co działało w 0.37.3

- Podmenu modułów widać od razu: zakładki i boczna lista sekcji leżą na pasie z delikatną poświatą, a wybrana część
  to biała karta z żółtą krawędzią.

## Co działało w 0.37.2

- Amber Finder: serwis, kategoria i format stoją w jednej linijce pod tematem, więc wiersze są równe. Cały opis formatu
  jest w panelu tematu.
- Długie teksty od Załogi nie rozciągają list ani kafelków (Przypływ, ekran główny, konta, segmenty, tematy do napisania).

## Co działało w 0.37.1

- `START.cmd` otwiera przeglądarkę dopiero wtedy, gdy Studio odpowiada. Gdy Studio się zatrzyma, okno zostaje otwarte
  i pokazuje powód. Drugie uruchomienie obok działającego Studia mówi wprost, że trzeba zamknąć tamto okno.
- Komunikat o braku połączenia znika, gdy dane znów się wczytają. Ekran zawsze pochodzi z bieżącej wersji programu.

## Co działało w 0.37.0

- Nowy wygląd modułów: mniejszy tekst i kontrolki, zwarte kafelki, więcej wykresów. Szczegóły otwierają się w panelu
  z prawej strony, a lista zostaje na miejscu. Dłuższe wyjaśnienia są pod znakiem „?”.
- Pola tekstowe rosną razem z treścią, więc nic nie jest ucięte.
- Ster (Ctrl K) na pełnym ekranie: polecenie dla Załogi, gotowe podpowiedzi i pięć modułów z zaznaczeniem tego, co
  czeka na Ciebie. Polecenie może odwołać się do ostatniego raportu. Strzałka w dół pokazuje wszystkie ekrany i zadania.
- Virtual Hunter: obserwowane konta w tabeli z szukaniem, filtrami, sortowaniem, zmianą z 30 dni i przebiegiem z 90 dni,
  po 50 na stronie (sprawdzone na 1240 kontach). Zaznaczone konta odświeżysz albo usuniesz razem. Samoczynne
  odświeżanie to mały przycisk pod tytułem. Raport przeczytasz w aplikacji („Zobacz”) albo pobierzesz jako PDF.
- Amber Finder: temat dnia, tabela z wynikiem, tempem i dopasowaniem oraz mapa tematów. Decyzję podejmiesz z listy albo z panelu.
- Brand Compass i Branding: ustawienia w sekcjach zamiast jednej długiej strony; Branding zaczyna się od tablicy marki.
- Wave Studio, High Tide, Harbor, Załoga i Moje konta: karty z miniaturą i oceną, zwarte wiersze, szczegóły po kliknięciu.
- Przypływ: wiele kont bez nowych danych to jeden wpis z listą do przejrzenia. Kalendarz pokazuje też publikacje tuż
  przed północą, a obok siebie stawia tylko zdarzenia, które się nakładają.

## Co działało w 0.36.1

- Audyt bezpieczeństwa (szczegóły i plan pod SaaS w `SECURITY.md`): blokada żądań zmieniających dane z obcych stron
  (CSRF), nagłówki bezpieczeństwa (CSP, zakaz ramek), wyłączona publiczna dokumentacja API, bezpieczne pobieranie
  klipów od dostawcy (tylko publiczne https, limit 500 MB), plik klucza szyfrującego od razu prywatny, zamazywanie
  kluczy i podpisów w logach, zależności bez znanych podatności (React Router 7, Vite 8).

## Co działało w 0.36.0

- Ekran powitalny: „Witaj, Adam.” z hasłem marki i zdjęciem fali. Przy pierwszym uruchomieniu Studio pyta o imię
  (zapisane tylko na tym komputerze, bez hasła; zmienisz je przyciskiem „Zmień imię”). Pod powitaniem: decyzje,
  które czekają we wszystkich markach, najbliższe zaplanowane publikacje i karty marek z falą (gotowe, w toku,
  czeka na Ciebie, błąd). Logowanie z hasłem przyjdzie razem z wersją SaaS.

## Co działało w 0.35.0

- Ster pod Ctrl K przyjmuje polecenia dla Załogi, np. „zrób rolkę o pierwszym rowerze córki na piątek”. Producent
  (tańszy model Claude, koszt zapisany jako „Ster: plan dla Załogi”) układa plan: tytuł, brief, format i serwis
  z tych, które ma marka, segment odbiorców i termin publikacji. Pokazuje kolejne kroki Załogi. Nic nie jest
  zlecane, dopóki nie klikniesz „Zatwierdź i zleć” – wtedy powstaje zwykły projekt w Wave Studio.
- Plan Załogi obok projektu w Wave Studio: autor, kontrole, Twoja akceptacja, grafiki albo wideo, ocena wizualna
  i publikacja – każdy krok ze stanem (gotowe, w toku, czeka na Ciebie, błąd, później) i przyciskiem do następnej decyzji.
- Kalendarz fali: zaplanowaną publikację przeciągasz na inny dzień i godzinę (co 15 minut, nie w przeszłość).
- Ikony w menu, menu chowane na telefonie, karty marek z mini-falą, grafitowe logo na żółtym pasku (zgodnie
  z księgą marki) i numer modułu nad tytułem każdego ekranu.

## Co działało w 0.34.0

- Nowy wygląd według księgi marki DËNËGA: kolory Słońce, Bursztyn, Papier i Grafit, fonty Space Grotesk i DM Sans
  (dołączone do programu), logo i ikona karty. Moduły mają nowe nazwy, funkcje zostały bez zmian.
- Przypływ – ekran startowy marki:
  - Fala tygodnia: każdy z 5 modułów ma własny stan (gotowe, w toku z licznikiem zadań, czeka na Ciebie, błąd,
    do zrobienia). Kilka modułów może pracować naraz.
  - „Czeka na Ciebie”: najważniejsza decyzja (temat do wyboru, szkic do akceptacji, publikacja po terminie),
    a gdy nic nie czeka – błąd do naprawy albo następny krok.
  - „W tle pracuje”: szkice, grafiki, etapy wideo, oceny wizualne, przeglądy tematów i raporty w toku.
  - Kalendarz fali (tydzień, poprzedni i następny): publikacje ▲, produkcja ◆, automaty ↻ (przegląd tematów,
    odświeżanie kont) i Twoje decyzje ●, każde o swojej godzinie. Kliknięcie otwiera właściwy moduł.
- Odświeżanie na żywo: serwer wysyła zmianę stanu marki strumieniem (SSE), więc fala, kalendarz, menu i dzwonek
  aktualizują się bez przeładowania. Gdy strumień się zerwie, aplikacja sprawdza co 5 s przy pracy w tle
  i co minutę, gdy nic nie pracuje.
- Ster pod Ctrl K: przejście do modułu, decyzji, zadania w toku albo błędu bez szukania w menu.
- Powiadomienia: dzwonek z licznikiem, panel pogrupowany według modułów, nowe wpisy wyróżnione. Dymki znikają
  same po 8 s, błędy zostają do zamknięcia, kilka naraz łączy się w jeden dymek.

## Co działało w 0.33.0

- Kreator marki w 7 krokach (z opcjonalnymi linkami do własnych kont) i edycja Brand DNA.
- Branding (Marka → Branding): logo w trzech wersjach (główne, na ciemne tło, sygnet), kolory i fonty.
  Logo przyjmuje PNG, JPG i WebP do 15 MB; aplikacja zapisuje je jako PNG (najdłuższy bok do 2000 px).
  Fonty: lista darmowych fontów z polskimi znakami albo własny plik TTF/OTF. Pliki leżą w data/brands/<marka>/branding.
  Agenci dostają kolory i fonty razem z Brand DNA, a logo główne trafia na raporty PDF.
- Produkcja tekstów (Produkcja → Projekty): projekt z tematu „Do produkcji” albo ręczny (temat, brief, format,
  serwis). Szkic pisze w tle Scenarzysta (wideo, jeśli jest w zespole) albo Copywriter: hak, scenariusz w scenach
  albo slajdy, opis posta, CTA, hashtagi, wskazówki realizacyjne i materiały z biblioteki marki (po opisach).
  Dwie kontrole (każda 0–100 z uwagami): Strażnik marki (Brand DNA, ton, pamięć marki) i Kontrola jakości
  (prawa do muzyki i wizerunku, oznaczenie AI i reklam, fakty bez źródła, wymogi formatu). Potem: Zatwierdź, popraw tekst sam albo poproś agentów o poprawkę
  z uwagą (poprzednia wersja i uwagi trafiają do agenta). Przycisk kopiowania opisu, CTA i hashtagów.
  Akceptacja: domyślnie ręczna; tryb automatyczny zatwierdza materiał tylko wtedy, gdy obie kontrole nie mają uwag. Ekran pokazuje,
  ile zatwierdzonych materiałów przeszło bez poprawek. Powiadomienie, gdy szkic jest gotowy. Kilka szkiców może
  powstawać naraz: każdy temat zlecasz osobno, bez czekania na poprzedni. Budżet marki obowiązuje.
- Styl wizualny marki (Marka → Branding → Styl wizualny): opis stylu (światło, nastrój, kadry, czego unikać) i do 8
  wzorców (JPG, PNG, WebP; zapisywane jako JPG do 1536 px). Opis trafia do agentów razem z Brand DNA, a pierwsze 4
  wzorce dostaje generator obrazów OpenAI jako wskazówkę stylu (światło, kolory, nastrój, bez kopiowania treści)
  przy tłach grafik i kadrach wideo. Wzorce i opis są w kopii marki (ZIP).
- Lektor marki (Branding → Głos lektora): głos z konta ElevenLabs i charakter lektora: Naturalny, Ekspresyjny,
  Energiczny, Spokojny albo własne ustawienia (stabilność, ekspresja, tempo 0,7–1,2, wierność głosowi, wzmocnienie
  podobieństwa). „Odsłuchaj próbkę” nagrywa jedno zdanie z tymi ustawieniami (koszt w Kosztach). Ustawienia
  działają przy każdym nagraniu lektora i są w kopii marki (ZIP).
- Sposób pracy autorów szkiców (Zespół → Scenarzysta i Copywriter → Ustawienia): Jeden szkic (domyślnie), Autor
  i recenzent (redaktor – GPT, gdy jest podłączony, inaczej ten sam model – wypisuje poprawki, a autor pisze szkic od
  nowa; ok. 2× koszt szkicu) albo Dwie propozycje (inny hak i budowa, obie po kontroli; lepiej oceniona jest bieżąca,
  „Wybierz tę propozycję” zamienia je miejscami). Po aktualizacji wszyscy agenci zaczynają od jednego szkicu.
- Styl dopasowany do marki (Branding): Grafik proponuje układ grafik, styl napisów, animację i dostrojenie na podstawie
  Brand DNA, kolorów i opisu stylu, z uzasadnieniem; zmiana dopiero po „Zastosuj”. Dostrojenie stylu: wielkość
  nagłówków i napisów, wersaliki, siła przyciemnienia tła i krycia pola, tempo animacji; wspólne dla materiałów
  marki i w kopii marki (ZIP).
- Układ grafik (Marka → Branding → Układ grafik): Panel (tekst na pasie w kolorze marki u dołu), Magazyn (duży
  nagłówek u góry na przyciemnionym obrazie), Hasło (wielki nagłówek na środku, obraz w kolorze marki), Podział
  (obraz u góry, pole marki z tekstem pod nim; w miniaturze obok). Podgląd fontem, kolorami i logo marki. Tekst
  omija strefy zasłaniane przez aplikacje (w pionie 9:16: zakładki u góry, opis u dołu, przyciski po prawej), a Grafik
  zostawia na obrazie spokojne miejsce tam, gdzie układ stawia tekst. „Zastosuj układ marki” w projekcie składa
  gotowe grafiki na nowo bez nowych obrazów.
- Grafiki projektu (widok projektu → Grafiki): Grafik (Claude) opisuje obrazy, OpenAI gpt-image-2.5-flare generuje
  tła bez napisów, a Studio nakłada tekst slajdów fontem marki (własny plik TTF/OTF z Brandingu, inaczej DM Sans),
  panel w kolorze marki, akcent, logo i numer slajdu. Rozmiary: karuzela 1080×1350, pion 9:16 1080×1920 (tekst nad
  strefą zasłanianą przez aplikację), miniatura YouTube 1280×720. Poprawka tekstu przenosi się na grafiki bez
  nowych kosztów; „Nowy obraz” generuje jedno tło od nowa, „Przygotuj brakujące” tylko brakujące slajdy.
  Pobieranie pojedynczo albo ZIP. Koszt z tokenów API (ok. 0,05 USD za obraz), budżet marki obowiązuje.
  OpenAI może wymagać weryfikacji organizacji przed generowaniem obrazów (Studio to wyjaśnia).
- Wideo projektu (widok projektu krótkiego lub długiego wideo → Wideo): pełna rolka z klipami AI. Reżyser wideo
  planuje jedno ujęcie na scenę scenariusza (opis dla generatora albo nagranie lub zdjęcie z Materiałów), ElevenLabs
  nagrywa lektora (głos wybierasz w Brandingu, inaczej pierwszy głos z konta) i instrumentalną muzykę, z podłączonym
  OpenAI każda scena dostaje najpierw kadr w stylu marki (miniatury przy scenach), który Higgsfield (Kling 3.0
  image-to-video, Standard albo Pro) ożywia; bez OpenAI klipy powstają z opisu. Klipy są bez dźwięku, a Studio
  montuje MP4: długość scen według lektora, napisy słowo po słowie zgrane z głosem, fontem i kolorami marki, w stylu
  wybranym w Brandingu → Napisy w rolkach (Wyróżnienie, Dynamiczny, Spokojny, Panel; podgląd stylów; zapas na
  przyciski serwisu po prawej; zmiana stylu w gotowej rolce: „Zmontuj ponownie”), logo, muzyka pod lektorem,
  głośność -14 LUFS. Rozmiar: 1080×1920 (9:16), długie wideo na YouTube 1920×1080. „Nowe ujęcie” generuje tylko
  jedną scenę, „Nowy lektor” nagrywa tekst od nowa po poprawce, „Zmontuj ponownie” nie wywołuje płatnych usług. Po
  błędzie „Dokończ wideo” wznawia od brakującego etapu. Przed każdym płatnym zleceniem Studio pokazuje wycenę (klipy
  wycenia Higgsfield za darmo, lektor i muzyka z cennika Studio) i zleca dopiero po „Zleć”. Koszty (klipy z ceny
  Higgsfield, lektor za znaki, muzyka za minuty) trafiają do Kosztów, budżet marki obowiązuje. Konfiguracja: klucz
  Higgsfield (open.higgsfield.ai → API keys) wklejasz jako `ID:SECRET` i doładowujesz saldo API (osobno od planu w
  aplikacji); klucz ElevenLabs z uprawnieniami Text to Speech, Voices i Music. Muzyka przez API ElevenLabs wymaga
  płatnego planu: na darmowym planie rolka powstaje bez muzyki, a po zmianie planu „Dodaj muzykę” dogrywa ją bez
  ponownych klipów i lektora. Pliki leżą w data/brands/<marka>/production/<projekt>/wideo.
- Ocena wizualna (widok projektu → Grafiki albo Wideo → „Oceń wizualnie”): GPT-6.3 Astra ogląda gotowe grafiki albo
  klatkę ze środka każdej sceny rolki obok 2 wzorców stylu marki i ocenia 0–100: przyciąganie uwagi, zgodność ze
  stylem marki i spójność, czytelność tekstu, błędy AI, kompozycję. Uwagi wskazują numer grafiki lub sceny; gdy
  problem dotyczy samego obrazu, „Popraw tło” albo „Popraw ujęcie” generuje go od nowa z opisem od GPT (ujęcie
  z wyceną). Po zmianie materiału ocena jest oznaczona jako nieaktualna. Wymaga OpenAI; koszt w Kosztach.
- Hak i tempo rolek: Scenarzysta pisze krótkie wideo według rytmu (scena 1 to hak do 1,5 s i 8 słów, bez powitań;
  kolejne sceny 2–4 s, każda z tekstem na ekranie; całość 20–45 s, na końcu CTA), a Reżyser wideo daje w scenie 1
  najmocniejszy kadr z ruchem od pierwszej klatki i zmienia plany między ujęciami. Montaż: tekst na ekranie każdej
  sceny u góry kadru (hak w scenie 1 większy, z akcentem marki) i cięcia z przybliżeniem w scenach dłuższych niż
  ok. 2,5 s (bez nowych klipów). Oba można wyłączyć w Brandingu → Dostrojenie stylu.
- Animowane grafiki (Grafiki projektu → „Animuj”): MP4 bez dźwięku do rolki, relacji albo slajdu karuzeli. Tło
  rusza się (powolne przybliżenie, bez kosztów) albo jako „żywe tło” ożywione przez Kling (ok. 5 s, z wyceną
  przed zleceniem), a warstwa z tekstem, akcentem i logo wjeżdża na nie według animacji marki (Branding →
  Animacja grafik: Spokojna albo Dynamiczna). Klip żywego tła zostaje zapisany: po zmianie tekstu albo układu
  „Animuj z żywym tłem” nie wymaga nowego zlecenia.
- Odbiorcy (Marka → Odbiorcy): Segmenty i persony – Strateg proponuje 3–5 segmentów z Brand DNA i danych z Analizy
  (do akceptacji), można je dodać ręcznie albo z CSV; każdy ma ściągę targetowania reklam Meta Ads i TikTok Ads
  (wiek, płeć, lokalizacje, zainteresowania, wykluczenia, kopiowanie). Projekty w Produkcji mają pole „Dla kogo”:
  agent pisze pod wybraną personę. Partnerzy i twórcy – lejek współprac (Pomysł → Kontakt → Rozmowy → Współpraca →
  Zakończona), ocena dopasowania przez Stratega (0–100, pasujące segmenty, pomysły na współpracę), dodawanie kont z
  wyszukiwania konkurencji, import i eksport CSV. Segmenty są w kopii marki (ZIP). Dane o odbiorcach prosto z
  serwisów (demografia obserwujących) dojdą razem z połączeniem kont przez OAuth.
- Publikacja (krok 5): Kalendarz – zatwierdzone materiały planujesz na serwis, termin i konto marki; po terminie
  przychodzi powiadomienie. „Pakiet (ZIP)” ma rolkę, grafiki, animacje i opis z CTA, hashtagami i przypomnieniem o
  oznaczeniu treści AI; „Kopiuj opis” wkleja go od razu. Po publikacji wklejasz adres posta. Wyniki – opublikowane
  materiały z liczbami z danych Twoich kont w Analizie (z porównaniem do mediany konta) albo wpisanymi ręcznie;
  Analityk wyników wyciąga wnioski, które dodajesz do pamięci marki, a raport z Analizy uwzględnia te wyniki.
  Publikacja bezpośrednio przez API serwisów (OAuth) dojdzie, gdy powstaną konta deweloperskie.
- Materiały (Produkcja → zakładka Materiały): biblioteka plików do produkcji. Zdjęcia i grafiki (JPG, PNG, WebP, GIF), filmy
  (MP4, MOV, M4V, WebM), audio (MP3, WAV, M4A) i dokumenty (PDF, DOCX, PPTX, XLSX, TXT, MD), do 4 GB każdy.
  Wiele plików naraz (przeciąganie albo wybór z dysku) z paskiem postępu. Zawartość pliku musi pasować do rozszerzenia.
  Zdjęcia dostają miniatury i wymiary, filmy i audio odtwarzają się w podglądzie (z przewijaniem). Opis i tagi,
  filtr rodzaju, wyszukiwanie po nazwie, opisie i tagach, pobieranie, usuwanie z potwierdzeniem.
  Pliki leżą w data/brands/<marka>/media.
- Przenoszenie marki (ekran startowy → Przenieś markę), zawsze jako nowa marka, bez nadpisywania:
  - z innego AI: Studio daje polecenie do wklejenia w projekcie w ChatGPT, Claude itp. Tamto AI opisuje markę,
    role (agentów) z instrukcjami, skille, pamięć marki, konta i fonty w formacie Studio. Odpowiedź wklejasz w Studio,
    które ją sprawdza, pokazuje podgląd i uwagi (np. pominięte nieznane role), a potem tworzy markę. Bez kosztów API.
  - z pliku: kopia marki (ZIP) z przycisku „Zapisz kopię marki” na stronie marki: Brand DNA, branding z plikami logo
    i fontów, zespół, pamięć marki, konta, ustawienia tematów i wyszukiwania, budżet, opcjonalnie materiały.
    Klucze API nigdy nie trafiają do pliku. Import sprawdza każdy plik z archiwum (obrazy, fonty, materiały).
- Praca w tle: raport z Analizy powstaje w tle (można przejść do innych ekranów; jeden raport naraz na markę),
  a przerwany przez zamknięcie Studio jest oznaczany jako nieudany. Samoczynne odświeżanie danych kont
  (Analiza → Obserwowane): wyłączone albo w 1–2 wybrane dni tygodnia o wybranej godzinie, z budżetem marki.
  Codzienne odświeżanie z wcześniejszych wersji zmienia się na poniedziałek i czwartek, a codzienny przegląd
  tematów na cotygodniowy (poniedziałek).
  Harmonogram działa, dopóki Studio jest włączone; błąd jednego zadania trafia do data/logs i nie zatrzymuje innych.
- Powiadomienia: gotowy lub nieudany raport, zaplanowany przegląd tematów, odświeżone dane kont. Okienko w rogu
  ekranu z przyciskiem „Zobacz”, „Powiadomienia” z licznikiem w menu: lista wysuwana z prawej strony ekranu (Esc albo kliknięcie obok zamyka; „Usuń” przy powiadomieniu i „Wyczyść wszystkie”), opcjonalnie powiadomienia Windows,
  gdy Studio działa w tle. Otwarte listy kont odświeżają się same po nowych danych.
- Baza danych (data/studio.sqlite3) działa w trybie WAL, więc ekran i agenci w tle zapisują równolegle. Przed
  kopiowaniem folderu data zamknij Studio (okno START.cmd), żeby skopiować wszystkie zapisane zmiany.
- Moje konta: konta marki w każdym serwisie, potrzebne do publikacji (połączenie kont powstanie razem z krokiem Publikacja).
  Kanał YouTube dodany bez klucza zapisuje się i pobiera dane po podłączeniu klucza.
- Zespół startowy dobierany do formatów marki (katalog 18 ról, rdzeń 6 agentów).
- Ustawienia agenta: włączenie, model, przywrócenie domyślnych. Model działa naprawdę: każdy agent pisze i ocenia
  na wybranym modelu (Claude albo GPT-6.3 Astra). „Automatycznie” to Claude, a dla Kontroli jakości GPT z wyszukiwaniem
  w sieci, gdy OpenAI jest podłączony (niezależne spojrzenie i sprawdzanie faktów). GPT wypełnia formularze w schemacie
  JSON z poprawkami jak Claude. Brak klucza dla wybranego modelu daje jasny komunikat. „Sposób pracy” oznaczony „Wkrótce”. Skille agenta: lista przypisanych
  z przyciskiem „Odejmij” i „Dodaj skill” z każdego skilla marki (polecane dla roli, własne, pozostałe Studio).
  Przypisane skille widać w wierszu agenta. „Przywróć domyślne skille” zmienia tylko skille (model i instrukcja zostają).
- Poziom Ekspert (Zespół): instrukcja roli każdego agenta do edycji dla marki (z przywróceniem instrukcji Studio).
  Zakładka Skille: własne skille marki (nazwa, opis, instrukcja, np. z pliku SKILL.md, przypisanie do agentów)
  oraz zmiana instrukcji skilli Studio dla tej marki. Agenci dostają te instrukcje w każdym zadaniu.
  Instrukcje i skille przenoszą się w kopii marki i przy przeniesieniu z innego AI.
- Pamięć marki: zasady z Brand DNA i dodane ręcznie, z włączaniem i wyłączaniem.
- Integracje: klucze Claude, OpenAI, YouTube i Apify wpisywane w aplikacji, szyfrowane i sprawdzane u dostawcy.
- Analiza w trzech zakładkach: Szukaj konkurencji, Obserwowane, Raporty. Wyniki wyszukiwania można wyczyścić
  (pominięte konta zostają pominięte).
- Szukaj konkurencji: jedna wyszukiwarka dla całego internetu. Łowca trendów (Claude z wyszukiwaniem w sieci)
  znajduje najaktywniejsze konta na YouTube, Instagramie, TikToku, Facebooku i LinkedInie, z uzasadnieniem.
  YouTube API dokłada liczby i ocenę viralowości kanałów. Wyniki i obserwowane konta filtrujesz listą „Serwis”.
  Przyciski „Obserwuj” i „Pomiń”; pominięte konta nie wracają. Ręczne dodanie: link, serwis rozpoznaje się sam.
  Analiza dotyczy tylko konkurencji; krok jest zaliczony, gdy obserwujesz co najmniej jedno konto.
- Raport z analizy (PDF): Łowca trendów przegląda sieć i obserwowaną konkurencję. Raport zawiera podsumowanie,
  Trend dnia, Tematy i wydarzenia (fakty, źródło z linkiem, data, zasięg, pomysł na materiał), Analizę trendów
  (kierunek, dowody, dopasowanie do marki), wnioski, konkurencję w liczbach, luki, formaty, pomysły, następne kroki
  i przypomnienia o odpowiedzialnej komunikacji. Liczby pochodzą z danych aplikacji; tematy bez źródła https są pomijane.
  Raport powstaje w dwóch etapach: research z wyszukiwaniem w sieci (notatki), potem formularz ze schematem JSON
  (narzędzie zapisz_raport, bez wymuszania tool_choice, którego część modeli nie obsługuje; błędny formularz wraca
  do modelu z opisem błędu, najwyżej 3 próby; gdy model podzieli formularz na kilka wywołań, każde dostaje odpowiedź, a Studio bierze pierwsze poprawne). Wynik zawsze przechodzi walidację schematu. Nieudana próba zapisuje surową odpowiedź w data/logs,
  a błąd API pokazuje wyjaśnienie Claude i zapisuje diagnostykę (model, narzędzia, odpowiedź API; bez klucza).
- Agenci pracują na instrukcjach zapisanych jako dane: Brand DNA + pamięć marki + instrukcja roli + włączone skille.
  Każde wywołanie modelu zapisuje zużycie tokenów i wyszukiwań.
- Koszty (menu główne: pod logo w bocznym menu i w górnym pasku): suma miesiąca, koszt każdej marki, podział na usługi (Claude, OpenAI, Apify, YouTube)
  i zadania. Zapisywane jest zużycie wszystkich usług: tokeny i wyszukiwania modeli, wyniki pobrane przez Apify,
  jednostki dziennego limitu YouTube. Koszt liczy się z cennika (ceny dostawców z 21 grudnia 2026), który można
  zmienić w aplikacji; zmiana przelicza też poprzednie miesiące.
- Budżet marki: miesięczny limit w USD. Od 80% ekran ostrzega, a po wyczerpaniu Studio nie uruchamia przeglądu tematów
  (także zaplanowanego), raportu, wyszukiwania konkurencji ani odświeżania przez Apify. Odświeżanie YouTube działa dalej,
  bo jest bezpłatne.
- Dane z Instagrama, TikToka i Facebooka przez Apify (token w Integracjach), jedno uruchomienie aktora na serwis
  dla wszystkich profili: obserwujący, liczba postów i ostatnie materiały z reakcjami (TikTok i Facebook także
  wyświetlenia). Wynik materiału względem mediany konta liczony z wyświetleń, a na Instagramie z reakcji.
  Aktory: apify~instagram-profile-scraper, clockworks~tiktok-profile-scraper, apify~facebook-posts-scraper.
- Tematy: przegląd gorących tematów i rynku. Claude (Łowca trendów) szuka w sieci i wypełnia formularz tematów
  (źródła z linkami i datami, oceny: tempo, dopasowanie, zasięg, świeżość, pomysł na materiał). GPT (OpenAI Responses
  API z web_search, model gpt-6.3-astra) sprawdza źródła: potwierdzony / częściowo / niepotwierdzony. Wynik 0–100 to
  ważona suma ocen (tempo 35%, dopasowanie 30%, zasięg 20%, świeżość 15%), obniżona dla tematów niepotwierdzonych.
  Formularz, który nie przejdzie sprawdzenia, wraca do modelu jako błąd narzędzia (tool_result, is_error) z opisem,
  co poprawić; najwyżej 3 próby. Odpowiedź modelu jest porządkowana (skracanie tekstów, kategorie, oceny jako liczby 0–100); odpada tylko temat
  bez źródła https. Nieudany przegląd zapisuje odpowiedź w data/logs. Tematy z ostatnich 14 dni nie wracają. Statusy: Nowe, Zapisane, Do produkcji, Odrzucone.
  Przegląd działa w tle (2–4 min): ręcznie albo raz w tygodniu w wybrany dzień i godzinę, gdy Studio jest włączone
  (domyślnie poniedziałek). Research robi do 5 wyszukiwań, a GPT sprawdza źródła 6 najmocniejszych tematów
  (oszczędny tryb wyszukiwania), bo przegląd to jeden z największych kosztów Studio. Formularz tematów z gotowego
  researchu wypełnia tańszy Claude Haiku 5.5. Instrukcje agentów (Brand DNA, skille) idą przez pamięć podręczną
  dostawców, więc kolejne wywołania płacą za nie ułamek ceny; Koszty liczą te tokeny osobno (ceny w cenniku).
- Szczegóły YouTube: własne kanały i konkurencja, statystyki i ostatnie 50 filmów, wynik filmu względem mediany kanału
  (osobno dla Shorts i dłuższych), wyświetlenia dziennie, reakcje. Każde odświeżenie zapisuje pomiary do historii.
- Studio odpowiada tylko na adres `127.0.0.1` / `localhost`.

## Struktura

```
backend/            FastAPI + SQLite (SQLModel)
  studio/catalog/   kroki procesu, agenci, skille, integracje
  studio/services/  logika: zespół, pamięć, szyfrowanie, test połączeń, postęp
  studio/api/       endpointy /api/...
  tests/            pytest
frontend/           React + TypeScript (Vite)
backend/studio/assets/fonts  DM Sans (SIL Open Font License) do raportów PDF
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

Zasady repozytorium:
- Błąd poprawiamy u źródła, nie dopisujemy obejść obok starego kodu.
- Po każdej zmianie usuwamy to, co niepotrzebne: nieużywane importy, funkcje, endpointy, typy i style.
  Sprawdzają to `ruff check backend` oraz `npm run build` (TypeScript odrzuca nieużywane zmienne),
  a automat na GitHubie uruchamia oba przy każdej zmianie.
- Każda nowa funkcja ma testy; atrapy usług zewnętrznych są w backend/tests/fake_*.py.

## Licencja

Wszelkie prawa zastrzeżone (All rights reserved). Szczegóły w pliku [LICENSE](LICENSE).
