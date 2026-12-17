# Werkora – decyzje

Decyzje podjęte przy scalaniu (plan: [PLAN_SCALENIA.md](PLAN_SCALENIA.md)). Każda z datą i powodem;
zmiana architektury względem planu jest tu opisana i zgłoszona Karolowi.

## D-W1 (2026-12-11) Czas pracy: najpierw most do platformy (3a), pełne scalenie później (3b)

**Plan** zakładał przeniesienie Czasu pracy od razu na model platformy (UUID firmy, RLS, wspólne konta, jeden proces).
**Zrobione teraz (3a):** Czas pracy zostaje osobną usługą z własną bazą i przyjmuje sesję Werkora:
backend pyta platformę `GET {PLATFORM_URL}/api/platform/me` (z cookie sesji, odpowiedź pamiętana 30 s),
konto Czasu pracy jest zakładane/aktualizowane z platformy (`users.platform_user_id`), rola pochodzi z platformy,
zapisy chroni CSRF platformy. Jedna instalacja Czasu pracy = jedna firma (`PLATFORM_TENANT_ID`), jak dotąd (ADR-02).

**Dlaczego:** Czas pracy ma ~10 modułów na `company_id BigInteger` bez RLS; pełna migracja to duża, ryzykowna
zmiana bez wartości dla klienta na start. Most daje to, czego Karol chciał (jedno logowanie, przełącznik,
kolory) bez ruszania danych i z możliwością wycofania (wyłączenie zmiennych = stary tryb).

**Koszt / ograniczenia do czasu 3b:** jedna firma na instalację Czasu pracy; dodatkowe zapytanie HTTP co 30 s
na użytkownika; użytkowników Czasu pracy nadal można zakładać lokalnie (ekran „Użytkownicy”) – w trybie Werkora
należy zakładać ich w platformie (do zrobienia: ukryć/przekierować ten ekran).

## D-W2 (2026-12-11) Pierwsze wejście szefa zakłada firmę w Czasie pracy

W trybie Werkora nie trzeba uruchamiać `python -m app.setup`: pierwsze wejście właściciela lub administratora
firmy tworzy firmę (nazwa z platformy), ustawienia, harmonogram startowy i typy urlopów. Pracownik wchodzący
jako pierwszy dostaje komunikat, że szef musi wejść pierwszy (409).

## D-W3 (2026-12-11) Konto wymagające działania (hasło startowe, 2FA) – komunikat, nie logowanie

Gdy platforma odmawia (403: hasło startowe do zmiany, wymagana weryfikacja dwuetapowa), Czas pracy odpowiada 403
z prośbą o dokończenie ustawień konta i przyciskiem do Werkory. Wcześniej 403 traktowane jak wygasła sesja
powodowało pętlę przekierowań przez stronę logowania (znalezione w teście przeglądarkowym na jednej domenie).

## D-W4 (2026-12-11) Jedna domena za Caddy, ścieżki zamiast subdomen

`/` Wyceny i platforma, `/czas/` + `/api/v1/` Czas pracy, `/plan/` Projektowanie (pliki statyczne).
Jedna domena = wspólne cookie sesji bez konfiguracji domen i CORS. Konfiguracja: `deploy/werkora/`.
Uruchomienie na serwerze (wybór serwera, domena, kopie zapasowe) wymaga decyzji Karola – nic nie zostało
wdrożone ani kupione.

## Zrobione po teście całości (2026-12-11)

- Wyceny → Ustawienia → **Dostęp do modułów**: właściciel/administrator nadaje role w Czasie pracy i Projektowaniu.
- Osoba bez Wycen ma na swoim ekranie „Moje konto (hasło, sesje)”.
- Czas pracy w trybie Werkora: ekran „Użytkownicy” tylko do podglądu (konta i role zakłada się w Werkorze),
  bo lokalne zmiany ról i tak nadpisałaby synchronizacja z platformą.

## Wspólny wygląd modułów (2026-12-13, prośba Karola)

- Jeden nagłówek we wszystkich modułach: `packages/werkora-ui/WerkoraHeader.tsx` (kopiowany skryptem
  `scripts/sync-werkora-ui.mjs`). Lewy górny róg: znak „W”, napis „Werkora”, pod nim nazwa modułu.
  Prawy górny róg: menu rozwijane „Moduły”, tryb nocny, nazwa i rola użytkownika, wylogowanie.
- Czas pracy i Wyceny mają ten sam układ (jasne menu po lewej w grupach z podpisami, ta sama szerokość);
  różnią się tylko kolorem akcentu (Czas #1D4ED8, Wyceny #B45309, Projektowanie #166534). W Wycenach zniknęło
  ciemne menu i jego zwijanie do ikon.
- Projektowanie: ten sam nagłówek, tryb nocny (arkusz z rzutem zostaje biały), panele o szerokości menu z innych modułów.
- Ustawienia są wspólne dla wszystkich modułów: jedna strona `/ustawienia/<sekcja>` w aplikacji platformy (Wyceny),
  otwierana zębatką w prawym górnym rogu każdego modułu. Menu sekcji: Firma (Użytkownicy, Dostęp do modułów,
  Kopie zapasowe, Bezpieczeństwo), Moduły (Wyceny, Czas pracy – przez API /api/v1, Projektowanie – domyślne
  ustawienia nowych projektów w przeglądarce, klucz `werkora.plan.defaults`), Konto (Moje konto). W menu bocznym
  modułów nie ma już ustawień. Sekcje zależą od roli i modułów firmy (osoba bez Wycen widzi np. tylko Moje konto).
- Projektowanie: menu „Projekty” po lewej (Wszystkie projekty, Nowy projekt, Ostatnie; zwijane). Projekty zapisują
  się same w przeglądarce (IndexedDB `werkora-projektowanie`), osobno każdy – dane nie opuszczają urządzenia.
- Tryb nocny jest wspólny: zapamiętany w przeglądarce pod kluczem `werkora-theme` (ta sama domena).
- Weryfikacja dwuetapowa i kody **wyłączone na razie** przełącznikiem `MFA_DISABLED=1` (domyślnie w
  `deploy/werkora`). Logowanie samym hasłem, ustawienia 2FA ukryte. Sekrety zostają w bazie – `MFA_DISABLED=0`
  przywraca 2FA bez ponownej konfiguracji. Przed uruchomieniem dla klientów warto to włączyć z powrotem.

## D-W5. Raporty z budowy i realizacja zlecenia (2026-12-13)

- Zleceniem jest projekt Wycen (`projects.id`). Wycena po akceptacji klienta przechodzi w status „W realizacji”
  (przycisk „Rozpocznij realizację” w zakładce Realizacja) – nie powstaje osobny obiekt.
- Pracownik (rola „Pracownik” w Wycenach albo wyższa) wysyła z telefonu raport: budowa, dzień, zużyty materiał
  (z biblioteki albo spoza niej), godziny pracowników, uwagi. Menu „Budowa → Raport z budowy” (`/raport`).
  Pracownik nie widzi cen ani stawek (trasy na liście EMPLOYEE_ROUTES, bez pól kosztowych).
- Koszt w raporcie to kopia z chwili wysłania: cena zakupu jak w wycenie (preferowany dostawca, inaczej najniższa),
  stawka rodzaju pracy na rynku projektu (domyślnie „Elektryk”). Zmiana cennika nie zmienia rozliczenia.
- Szef: Projekty → „Raporty z budowy” (lista raportów, po prawej koszt zlecenia) i zakładka projektu „Realizacja”
  (wycena a rzeczywisty koszt materiału, robocizny i godzin; materiał dodatkowy spoza wyceny).
- Dokument dla klienta: PDF „Protokół wykonanych prac” do podpisu – ilości materiału i godziny, bez cen zakupu
  i stawek; kwotę do zapłaty (opcjonalnie) wpisuje szef.
- Godziny z raportów NIE trafiają jeszcze do kart Czasu pracy (Czas ma własne projekty i zatwierdzanie kart).
  Spięcie po wspólnej bazie: projekty Czasu dostaną `estimate_project_id` → `public.projects(id)`.
- Konto z rolą „bez Wycen” (member) nie wysyła raportów – monterzy dostają rolę „Pracownik” w Wycenach.

## Do zrobienia

- Skan ZAP w CI Wycen: fałszywy alarm „SQL Injection 40018” na trasach z unikalną nazwą (409) – zależny od
  kolejności zapytań skanera; naprawa (np. unikalne dane skanu) albo wyłączenie reguły dla tych tras to decyzja Karola.
- Weryfikacja dwuetapowa (2FA) dla osób bez Wycen – dziś ustawienia 2FA są w Wycenach (Moje konto pokazuje hasło i sesje).

## D-W5 (2026-12-13) Wspólna baza danych – schematy w jednej bazie PostgreSQL

Karol: trzy moduły mają mieć wspólną bazę i korzystać z danych nawzajem; prawdziwych danych jeszcze nie ma
(bez migracji danych). Plan: https://claude.ai/artifact/BuV5BALdgTmL1iFeoVZoAs

- **Faza 1 (zrobiona):** jedna baza PostgreSQL. Wyceny i platforma kont zostają w `public`
  (odstępstwo od planu: bez przenoszenia do schematu `core` – zbędna zmiana w działającym kodzie Wycen),
  Czas pracy w schemacie `czas` z własną rolą (`DATABASE_SCHEMA=czas`, `search_path=czas,public`).
  Kod i migracje Czasu pracy bez zmian nazw tabel; własna tabela wersji `czas.alembic_version`;
  `alembic check` porównuje tylko tabele Czasu pracy (PostgreSQL widzi przez search_path też tabele Wycen).
  Bez `DATABASE_SCHEMA` Czas pracy działa jak dotąd (osobna baza).
- **Faza 2 (zrobiona):** `czas.companies.tenant_id` (UUID firmy Werkory, unikalny); konto platformy
  w Czasie pracy unikalne w obrębie firmy (`company_id, platform_user_id`). Pierwsze wejście szefa firmy
  zakłada jej firmę w Czasie pracy, każda firma osobno – wiele firm w jednej instalacji.
  RLS (migracja 0012) na wszystkich tabelach z `company_id`: `app.company_id` ustawia `current_user`
  po zalogowaniu, `app.tenant_id` – most platformy (szukanie firmy po tenancie). Działa dla roli aplikacji
  `czas_app` (nie właściciel tabel); migracje rolą `czas` (`czas-migrate` w compose).
  `PLATFORM_TENANT_ID` opcjonalny: zawęża instalację do jednej firmy i przejmuje starą firmę bez tenanta.
  Własne logowanie Czasu pracy pod `czas_app` nie działa (sesja szukana przed ustaleniem firmy) –
  w Werkorze loguje platforma; poza Werkorą Czas pracy działa jak dawniej (właściciel, RLS pomijany).
- **Faza 3 (zrobiona):** zleceniem jest projekt Wycen (`public.projects.id`) – tak samo jak w raportach
  z budowy. Projekt Czasu pracy ma `estimate_project_id` (jedno zlecenie = najwyżej jeden projekt w firmie);
  przy powiązaniu puste pola klient / miejsce / numer biorą się ze zlecenia i klienta Wycen (`public.clients`),
  a lista i karta projektu pokazują zlecenie na żywo (bez kopiowania). Czas pracy czyta tabele Wycen wprost:
  `db_roles provision` nadaje `czas_app` tylko SELECT na `clients` i `projects` (nic więcej – np. `users`
  niedostępne); zapytania filtrują po `tenant_id` firmy, a RLS Wycen (`app.tenant_id`, ustawiany po
  zalogowaniu) jest drugą warstwą. Bez klucza obcego między schematami – Czas pracy działa też osobno
  (wtedy wybór zlecenia jest ukryty).
- **Faza 4a (zrobiona – dane, bez ekranu):** godziny z Czasu pracy przy zleceniu Wycen. Czas pracy (migracja
  0014) ma widoki `czas.werkora_job_hours` (godziny z kart: zatwierdzone i wszystkie, na pracownika)
  i `czas.werkora_job_labor_cost` (koszt pracy z zamrożonych miesięcy, PLN). Widoki działają z prawami
  właściciela i same zawężają wynik do firmy z `app.tenant_id`; `wyceny_app` ma tylko SELECT na nich.
  Wyceny: `GET /api/projects/{pid}/time-hours` (uprawnienie „koszty”) – obok godzin z wyceny
  (`estimated_hours`). Koszt bieżącego, niezamkniętego miesiąca celowo nie jest liczony w bazie
  (liczy go silnik kosztów Czasu pracy) – Wyceny pokazują koszt tylko z miesięcy zamkniętych.
  Ekran: zakładka Realizacja (raporty z budowy, osobna gałąź) – po jej scaleniu.
- **Faza 4b (zrobiona):** Projektowanie → Wyceny. W Werkorze panel Zestawienie ma przycisk „Do Wycen”:
  użytkownik wybiera otwarte zlecenie, a zestawienie materiałów planu idzie do
  `POST /api/projects/{pid}/plan-import` (uprawnienie edycji, CSRF platformy). Powstaje nowa sekcja
  „Projektowanie: <plan>”; materiał o tej samej nazwie co w bibliotece firmy dostaje cenę z biblioteki,
  reszta to pozycje ręczne bez ceny, pozycje bez skali są pomijane (z licznikiem). Ponowne wysłanie dodaje
  kolejną sekcję, nic nie nadpisuje. Plan nadal zostaje w przeglądarce – wysyłane jest tylko zestawienie.
- **Faza 5 (zrobiona, decyzja Karola 13.12: „Tak, z pracą offline”):** plany Projektowania na serwerze firmy.
  Wyceny/platforma: tabela `plan_files` (migracja d1e2f3a4b5c6, RLS z FORCE), treść w magazynie dokumentów
  (`{firma}/plans/{uid}/{rewizja}.planer`, kontrola integralności je zna, usunięcie firmy je kasuje), trasy
  `/api/platform/plans` (lista, pobranie, zapis z `base_revision` → 409 przy konflikcie, usunięcie) dla osób
  z rolą w module PROJECTS; zapis i usuwanie – właściciel, administrator i rola „designer”, rola „viewer” tylko czyta. Projektowanie w Werkorze: „Zapisz” (Ctrl+S)
  zapisuje na serwer, „Zapisz jako” (Ctrl+Shift+S) – plik jak dotąd; „Plany firmy” otwiera plan z serwera.
  Konflikt: pytanie „Nadpisz serwer / Otwórz z serwera”. Bez sieci zapis zostaje w autozapisie z flagą
  „do wysłania” i wysyła się sam po powrocie sieci albo przy starcie. Uwaga przy scalaniu z raportami z budowy:
  obie gałęzie dodają migrację po b8c2d3e4f5a6 – drugi scalany ustawia `down_revision` na głowę pierwszego.

## D-W6 (2026-12-16) Rola „Monter” w Wycenach; pracownik bez kwot ofert

Karol: monter na budowie ma w Wycenach tylko wysłać raport z budowy i zobaczyć swoje raporty.

- Nowa rola firmy/modułu ESTIMATE `monter` (`tenant_members.role`, migracja `c7d8e9f0a1b2`; w API `/api/auth/users`
  wartość `monter`). Obok „Pracownik” (podgląd bez kosztów), „Kosztorysant” i „Administrator”.
- Monter widzi i może: formularz `/raport` (zlecenie: numer, nazwa, adres – bez klienta i kwot), wysłanie raportu,
  listę własnych raportów, wyszukiwanie materiału po nazwie (bez cen) oraz konto/sesje. Wszystko inne – 403 przed
  kodem trasy (lista `MONTER_ROUTES` w `permissions.py`, „domyślnie odmowa”, jak EMPLOYEE_ROUTES). Menu Wycen:
  tylko „Raport z budowy”; po zalogowaniu trafia na `/raport`; nie ma ustawień firmy.
- Ustawienia → „Dostęp do modułów”: osoba z rolą tylko w innym module (np. Czas pracy) ma w kolumnie Wyceny
  przycisk „Nadaj: Monter” (jedno kliknięcie, `PUT /api/auth/users/{id}`).
- Poprawka 1.2 dla „Pracownika”: `/api/offers` i `/api/dashboard` nie zwracają już kwot (net, gross, wartość
  ofert i zaakceptowanych, wartość miesięczna, cena projektów w „ostatnich”); pozostaje to, co rola widzi dziś w
  obrębie projektu (ilości i ceny sprzedaży pozycji, U-4). Panel Pracownika pokazuje liczniki i statusy.

## D-W7 (2026-12-16) Godziny i koszt pracy zlecenia z kart Czasu pracy

Karol: jedno źródło prawdy o czasie pracy przy zleceniu to zatwierdzone karty Czasu pracy (R2 1, R2 2).

- Realizacja (plan-vs-actual), koszt zlecenia (site-costs, summary) i protokół PDF biorą godziny i koszt pracy z
  Czasu pracy (`werkora_time.job_labor`, widoki `czas.werkora_job_hours` i `werkora_job_labor_cost`, D-W5), liczone
  stawkami pracowników z Czasu. Koszt jest w PLN i tylko z zamkniętych miesięcy; gdy są zatwierdzone godziny, a
  miesiąc nie jest zamknięty – godziny widać, a przy koszcie komunikat „Koszt pracy pojawi się po zamknięciu miesiąca”.
  Dla zlecenia w innej walucie niż PLN koszt z Czasu nie jest dodawany do kosztu zlecenia (komunikat).
- Raporty z budowy dają materiał i opis prac. Godziny z raportów to tylko informacja „zgłoszone w raportach”
  (`reported_hours`); stawka rodzaju pracy zapisana przy raporcie nie wchodzi do kosztu zlecenia.
- Brak zatwierdzonych kart albo Czas pracy niedostępny (`available=false`): komunikat „Brak zatwierdzonych kart
  czasu pracy dla tego zlecenia” zamiast 0 bez wyjaśnienia. Godziny z kart wysłanych, ale niezatwierdzonych, są
  osobną informacją (`pending_hours`) i nie liczą się do kosztu.
- Protokół PDF: godziny pracowników z zatwierdzonych kart za cały okres zlecenia (karty nie są filtrowane datami
  protokołu), bez stawek; brak kart – wyjaśnienie w sekcji „Czas pracy”.

## D-W8 (2026-12-16) Ponowne „Do Wycen” zastępuje sekcję z tego planu

Karol: ponowne wysłanie tego samego planu do tego samego zlecenia ma aktualizować, a nie dublować (B-05, R2 10, R2 4).

- Sekcja zlecenia pamięta plan: `project_sections.source_plan_uid` (migracja `d2e3f4a5b6c7`) = uid projektu .planer
  (ten sam, pod którym plan jest zapisany w „Plany firmy”). Projektowanie wysyła go jako `plan_uid` w
  `POST /api/projects/{pid}/plan-import`.
- Ponowna wysyłka tego samego planu do tego samego zlecenia: pozycje tej sekcji są zastępowane nowymi, nazwa
  sekcji aktualizowana („Projektowanie: <plan>”); ręcznie dodane i inne sekcje zostają. Inny plan, inne zlecenie
  albo brak `plan_uid` (stary klient) – nowa sekcja, jak dotąd. Zlecenie zablokowane (wysłana oferta) odrzuca
  zapis (409) i sekcja zostaje bez zmian. Zastąpione zostają także ceny i składniki pozycji (nowe pozycje są bez
  ręcznych zmian).
- Planer przed wysłaniem pyta `GET /api/plan-links?plan_uid=…` i ostrzega: „Zastąpi sekcję X w zleceniu Y; ręczne
  zmiany w tej sekcji zostaną utracone.” (przycisk „Zastąp sekcję”).
- Powiązanie plan ↔ zlecenie: `plan_files.estimate_project_id` ustawia się przy wysyłce (plan już na serwerze) albo
  przy następnym zapisie planu (Planer zapamiętuje zlecenie i przekazuje je w zapisie). W zleceniu Wycen sekcja
  z planu ma znacznik „z planu”.

## D-W9 (2026-12-17) Jedna strona „Użytkownicy i dostęp”

- Ustawienia → Firma → **Użytkownicy i dostęp** (właściciel i administrator, także w firmie bez Wycen) zastępuje
  dawne „Użytkownicy” + „Dostęp do modułów” (stary adres `/ustawienia/dostep` przekierowuje). Tabela: rola w Wycenach
  (w tym Monter i Brak dostępu), w Czasie pracy i w Projektowaniu, status (czeka na 1. logowanie / ostatnia aktywność).
- „Dodaj osobę”: imię, e-mail, gotowy profil (Monter na budowie, Biuro/kosztorysant, Kierownik robót, Księgowość,
  Administrator) i role we wszystkich modułach w jednym kroku – `POST /api/platform/members` (jedna transakcja);
  hasło startowe generowane na serwerze i pokazywane raz.
- Osoba bez Wycen: strona startowa z kafelkami modułów i rolą; Moje konto z imieniem (`PATCH /api/auth/me`), firmą
  i listą modułów. Imię przechodzi do Czasu pracy przy następnym odświeżeniu sesji platformy.
- Czas pracy w Werkorze: Użytkownicy pokazują kartotekę i osoby z rolą, które jeszcze nie weszły; kartoteka bez konta
  ma „Utwórz konto Werkora” (formularz z imieniem i e-mailem; konto łączy się z kartoteką przy pierwszym wejściu).
