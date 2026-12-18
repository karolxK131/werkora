# Zmiany

## Niewydane – ostrzeżenie o powtórzonym e-mailu (2026-12-17)

- Formularz nowego pracownika i edycji danych ostrzega, gdy ten sam e-mail służbowy ma już inna kartoteka firmy (z linkiem do niej). Zapis nie jest blokowany, ale konto Werkora z tym adresem powiąże się tylko z jedną kartoteką. API: `GET /api/v1/employees/email-check?email=…&exclude_id=…` (uprawnienie `employee.manage`).

## 0.14.0 – dokumenty pracownika i załączniki zadań (po MVP, w przeglądzie)

- **Dokumenty w kartotece pracownika**: umowy, aneksy, badania lekarskie, szkolenia BHP, uprawnienia (np. SEP), certyfikaty i inne, z datą wystawienia, datą ważności, uwagami i skanem (albo bez pliku). Plik można dodać lub podmienić później.
- Kto widzi: kadry (szef, administrator, księgowość). Umowy i aneksy, w których jest wynagrodzenie, widzi tylko szef (D-06). Pracownik widzi swoje dokumenty w „Moim koncie”. Kierownik widzi tylko terminy badań i BHP swojego zespołu (bez plików).
- **Terminy ważności**: nowy ekran „Terminy dokumentów” (po terminie i kończące się w 30/60/90 dni albo w roku). Przypomnienia na ekranie startowym dla kadr i dla samego pracownika, 30 dni przed końcem i po terminie. Liczy się najnowszy dokument danego rodzaju, więc nowe badania „gaszą” stare.
- **Załączniki do zadań**: w karcie zadania przycisk „Dodaj plik”. Dodaje każdy, kto widzi projekt, usuwa autor albo kierownik projektu. Usunięcie zadania usuwa też jego pliki.
- Magazyn plików na serwerze (katalog `FILES_DIR`, w produkcji wolumin Dockera `files`), bez zewnętrznej usługi. Pliki: PDF, JPG, PNG, DOCX, XLSX do 10 MB, typ sprawdzany po zawartości.
- Kopie: `backup.sh` archiwizuje też pliki, `restore.sh` je odtwarza, a `restore-test.sh` sprawdza ich liczbę. Proxy przyjmuje żądania do 12 MB.
- Migracja `0010_dokumenty`. Założenia DP1–DP7 i KB5: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 313 backend, 20 frontend, 10 E2E.

## 0.13.0 – Kanban i kalendarz zadań (etap 6b, w przeglądzie)

- W projekcie zadania mają trzy widoki: **Lista**, **Tablica** i **Kalendarz**. W „Moich zadaniach” są lista i kalendarz.
- Tablica Kanban ma kolumny: do zrobienia, w toku, do sprawdzenia i zrobione. Kartę przeciąga się myszą do innej kolumny (zmienia to status i trafia do historii zadania) albo w górę i w dół kolumny (kolejność). Przeciągać może ten, kto może zmienić status (Z4). Na telefonie status zmienia się w karcie zadania.
- Kalendarz pokazuje terminy zadań w miesiącu. Zadania po terminie są czerwone, a zrobione przekreślone. Na telefonie zamiast siatki jest lista dni z zadaniami.
- API: `POST /api/v1/tasks/{id}/move` (`{status, position}`) i `GET /api/v1/tasks/calendar?date_from&date_to[&project_id][&mine]`. Migracja `0009_kanban` dodaje kolumnę `tasks.position`.
- Załączniki do zadań nadal są odłożone, bo wymagają magazynu plików (S3), który powstanie przy wdrożeniu.
- Założenia KB1–KB4: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 290 backend, 20 frontend, 8 E2E (nowe: przeciąganie na tablicy i kalendarz).

## 0.12.0 – eksport do płac (po MVP, w przeglądzie)

- Zestawienie miesięczne dla biura rachunkowego: ekran „Miesiąc i ewidencja” → przycisk „Do płac” (XLSX albo CSV), trasa `GET /api/v1/periods/{miesiąc}/payroll-export?format=xlsx|csv`.
- Jeden wiersz na pracownika: nr ewidencyjny, nazwisko, imię, forma umowy, etat, dni pracy, norma, godziny przepracowane, nadgodziny 50% i 100%, noc, niedziele, święta, a także każdy rodzaj nieobecności osobno w dniach i godzinach (np. urlop wypoczynkowy, L4).
- Godziny jako liczby dziesiętne (7,50), żeby dało się je przepisać lub zaimportować do programu płacowego. CSV ma średniki, przecinek dziesiętny i UTF-8 z BOM, więc otwiera się poprawnie w polskim Excelu.
- Wynagrodzenie zasadnicze, rodzaj stawki i waluta pojawiają się tylko w pliku pobranym przez szefa (D-06). Administrator i księgowość dostają plik bez kwot.
- Gdy miesiąc nie jest zablokowany albo ewidencje są niepotwierdzone, plik ma na górze czerwoną uwagę. Każde pobranie jest zapisywane w dzienniku zdarzeń.
- Założenia PL1–PL6 do sprawdzenia: `docs/ZALOZENIA_EWIDENCJI.md`.
- Instrukcje do pilotażu: `docs/INSTRUKCJA_PRACOWNIKA.md` (jedna strona: logowanie, karta tygodniowa, urlopy, zadania) i `docs/INSTRUKCJA_PRZELOZONEGO.md` (zatwierdzanie kart i urlopów, zamknięcie miesiąca, eksport do płac, konta).
- Testy: 285 backend, 17 frontend.

## 0.11.0 – etap 9b: wdrożenie na VPS (w przeglądzie)

- `deploy/`: docker compose na produkcję. Caddy daje HTTPS z automatycznym certyfikatem i limitem rozmiaru żądań, aplikacja przekazuje prawdziwe IP klienta, a PostgreSQL nie ma portu na zewnątrz.
- Skrypty:
  - `backup.sh`: codzienna kopia z retencją i opcjonalnie kopią poza serwerem przez rclone;
  - `restore-test.sh`: comiesięczna próba odtworzenia;
  - `restore.sh`: odtworzenie po awarii;
  - `update.sh`: aktualizacja z kopią i migracjami.
- `docs/WDROZENIE.md`: instrukcja krok po kroku. Obejmuje zakup serwera i domeny, zabezpieczenie serwera (SSH, firewall, automatyczne łatki), instalację, kopie, aktualizacje i monitoring.
- Cały stos sprawdzony lokalnie: HTTPS, logowanie, ciasteczka Secure, kopia, próba odtworzenia i pełne odtworzenie.

## 0.10.0 – etap 9a: testy E2E i przegląd bezpieczeństwa (w przeglądzie)

- Testy całej ścieżki w przeglądarce (Playwright, katalog `e2e/`): pracownik wypełnia i wysyła kartę, kierownik ją zatwierdza, administrator blokuje miesiąc i potwierdza ewidencję, szef widzi zamrożony koszt, a pracownik pobiera PDF ewidencji. Sprawdzane jest też, że pracownik nie widzi kosztów. Testy działają w CI (nowe zadanie `e2e`).
- Nagłówki bezpieczeństwa: Content-Security-Policy, Permissions-Policy, Cross-Origin-Opener-Policy.
- Test, który dla każdej trasy API sprawdza, że bez logowania zwraca 401 albo 403.
- Wyniki przeglądu i lista rzeczy do wdrożenia: `docs/BEZPIECZENSTWO.md`.
- Testy: 279 backend, 17 frontend, 6 E2E.

## 0.9.0 – pulpit szefa i kadr (w przeglądzie)

- Pulpit na ekranie startowym dla szefa, administratora i księgowości:
  - dziś: aktywni pracownicy, nieobecni (z rodzajem i datą powrotu), karty do zatwierdzenia, zadania po terminie, projekty blisko lub ponad budżetem godzin;
  - wybrany miesiąc: godziny wpisane i zatwierdzone, karty do uzupełnienia, nadgodziny (50% i 100%, osoby z największą liczbą), status blokady;
  - koszty pracy w PLN z narzutem pracodawcy, tylko dla szefa.
- Każdy kafelek prowadzi do szczegółów (zatwierdzanie, miesiąc i ewidencja, koszty, projekt).
- Założenia PU1–PU3 do sprawdzenia: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 277 backend, 17 frontend.

## 0.8.0 – etap 6a: zadania w projektach (w przeglądzie)

- Zadania w szczegółach projektu: tytuł, opis, wykonawca z zespołu, termin, priorytet, status. Filtr otwarte i wszystkie.
- Strona „Moje zadania” dla pracownika: otwarte zadania ze wszystkich projektów, z terminami i oznaczeniem „po terminie”.
- Wykonawca zmienia status swojego zadania. Kierownik projektu, administrator i szef zarządzają wszystkimi zadaniami projektu.
- Komentarze (poprawa przez autora, usuwanie przez autora albo kierownika) i historia zmian zadania.
- Przypomnienie na ekranie startowym o zadaniach po terminie.
- Założenia Z1–Z5 do sprawdzenia: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 273 backend, 17 frontend.

## 0.7.0 – etap 7: waluty i koszty pracy (w przeglądzie)

- Kursy walut: średnie kursy NBP (tabele A i B) pobierane na żądanie oraz kursy ręczne firmy. Lista kursów, pobieranie z NBP za wybrany okres (do roku) i wpis ręczny w nowej stronie „Koszty pracy”.
- Koszty pracy za miesiąc z zatwierdzonych kart i warunków zatrudnienia: stawka godzinowa, dzienna, pensja miesięczna (koszt godziny od pracodawcy albo domyślny), składniki stałe i jednorazowe.
- Raport kosztów (tylko szef): według pracowników, projektów i szczegółowo, w walucie umowy i w PLN, z kosztem pracodawcy i kursem użytym do przeliczenia. Eksport XLSX.
- Przy blokadzie miesiąca koszty są zamrażane razem z kursem. Brak kursu blokuje zamknięcie miesiąca (widać to na stronie „Miesiąc i ewidencja”). Odblokowanie oznacza zamrożone koszty jako nieaktualne.
- Bieżący miesiąc i miesiące niezablokowane pokazujemy jako szacunek.
- Założenia K1–K9 do sprawdzenia przez szefa: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 267 backend, 17 frontend.

## 0.6.0 – etap 4c: blokada miesiąca, miesięczna ewidencja, przypomnienia (w przeglądzie)

- Strona „Miesiąc i ewidencja” (szef, administrator, księgowość):
  - liczba kart według statusu,
  - lista tego, co blokuje zamknięcie miesiąca (karty niezatwierdzone i brakujące, z linkami),
  - blokada i odblokowanie z powodem, z historią odblokowań.
- Po blokadzie dni miesiąca są tylko do odczytu w kartach i wnioskach urlopowych (API zwraca 423). Karta z tygodnia na przełomie miesięcy blokuje się częściowo.
- Miesięczna ewidencja tworzona przy blokadzie:
  - wiersz na każdy dzień: godziny od–do, czas pracy, noc, nadgodziny, nieobecność z rodzajem i wymiarem,
  - podsumowanie: wymiar, nadgodziny dobowe i z przeciętnej tygodniowej, podział na 50% i 100%, niedziele i święta, nieobecności,
  - uwagi, m.in. praca w niedzielę lub święto, limit roczny nadgodzin, godziny ponad wymiar etatu.
- Okresy rozliczeniowe 1–12 miesięcy. Reguły w czystym module z przypadkami referencyjnymi T-05…T-10.
- Kadry potwierdzają ewidencje pojedynczo albo wszystkie naraz. Eksport PDF (dokument z miejscem na podpisy) i XLSX, do tego zestawienie miesiąca w XLSX.
- Pracownik widzi i pobiera swoje potwierdzone ewidencje na ekranie startowym.
- Przypomnienia w aplikacji („Do zrobienia” na ekranie startowym), dobrane do roli.
- Poprawka: po zalogowaniu aplikacja potrafiła wpaść w pętlę przekierowań między „/” a logowaniem i pokazać pustą stronę.
- Założenia E1–E8, B1–B4 i R1 do sprawdzenia: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 236 backend, 17 frontend.

## 0.5.0 – etap 4b: czas pracy przypisany do projektów (w przeglądzie)

- Lista projektów: kod, nazwa, klient, status, termin, kierownik i budżet godzin. Prowadzą ją kierownik, administrator i szef.
- Zespół projektu wraz z godzinami każdej osoby.
- W karcie czasu każdy dzień pracy można rozdzielić na projekty, prace wewnętrzne i inne.
- Walidacja: tylko projekty, w których pracownik jest w zespole; suma podziału najwyżej równa czasowi pracy; bez podwójnych wierszy.
- Opcja „wymagaj pełnego podziału” w Ustawieniach firmy (D-07).
- Podział widać przy zatwierdzaniu i w historii zmian karty. Funkcja „kopiuj poprzedni tydzień” kopiuje go razem z godzinami.
- Postęp projektu: godziny ze wszystkich kart i z kart zatwierdzonych, na tle budżetu.
- Założenia P1–P5 do sprawdzenia: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 200 backend, 15 frontend.

## 0.4.0 – etap 5: urlopy i nieobecności (w przeglądzie)

- Słownik rodzajów:
  - wypoczynkowy, na żądanie, okolicznościowy, art. 188, opiekuńczy, siła wyższa, bezpłatny,
  - dni wolne według umowy zlecenia, choroba i nieobecności,
  - limity zapisane jako dane, nie w kodzie.
- Wymiar urlopu wypoczynkowego z opisem obliczenia (staż, etat, proporcja 1/12) i przypadkami referencyjnymi.
- Urlop zaległy: przy starcie systemu wpisują go kadry, potem system przenosi go sam.
- Kadry przeliczają, korygują (zawsze z powodem) i potwierdzają wymiar.
- Wnioski:
  - podgląd dni roboczych i salda po wniosku,
  - rozpisanie według harmonogramu i etatu (dzień przy ½ etatu = 4 h),
  - akceptacja kierownika w zakresie zespołu, odrzucenie z powodem,
  - anulowanie przez pracownika przed rozpoczęciem urlopu, później przez przełożonego z powodem.
- Chorobę (L4) i nieobecności wpisują kadry. Wpis jest od razu zatwierdzony.
- Zatwierdzone dni nieobecności trafiają do karty czasu i są w niej tylko do odczytu.
- W karcie nie da się już wpisać urlopu ręcznie.
- Wniosek na dzień z godzinami pracy w karcie jest blokowany.
- Kalendarz nieobecności. Współpracownicy widzą nieobecność bez jej rodzaju.
- Założenia U1–U12 do sprawdzenia: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 183 backend, 13 frontend.

## 0.3.0 – etap 4a: tygodniowe karty czasu i zatwierdzanie (w przeglądzie)

- Reguły czasu pracy jako czyste funkcje (`worktime/rules.py`, wersja 2026.1):
  - przerwy, pora nocna i zmiana czasu letni/zimowy,
  - doba pracownicza, odpoczynek 11 h i 35 h, praca w niedzielę i święto,
  - przypadki T-01…T-05.
- Karta tygodnia pracownika (widok na telefon):
  - „Wypełnij wg harmonogramu”, „Kopiuj poprzedni tydzień” i „Jak poprzedni dzień”,
  - autozapis z kontrolą wersji, ostrzeżenia przy dniach,
  - wysyłka i wycofanie karty.
- Panel przełożonego:
  - karty do zatwierdzenia i zatwierdzanie zbiorcze (tylko karty bez ostrzeżeń),
  - zwrot karty z powodem lub prośba o korektę wskazanych dni,
  - korekta zatwierdzonej karty tylko z powodem,
  - lista brakujących kart.
- Historia zmian każdej karty z zapisem stanu sprzed zmiany. Minuty liczy zawsze serwer.
- Założenia do sprawdzenia przez szefa, kierownika i administratora: `docs/ZALOZENIA_EWIDENCJI.md`.
- Testy: 134 backend, 11 frontend.
- Kolejne części etapu 4:
  - 4b: czas projektowy,
  - 4c: blokada miesiąca, miesięczna ewidencja i przypomnienia.

## 0.2.0 – etap 3: kartoteki i warunki zatrudnienia (w przeglądzie)

- Kartoteka pracownika: dane podstawowe, stanowisko, zespół, kierownik, okres współpracy, status
  (planowany / aktywny / zakończony), zakończenie współpracy, konto logowania dla pracownika.
- Warunki zatrudnienia z historią od–do (umowa o pracę i zlecenie – D-08): etat, system czasu pracy,
  okres rozliczeniowy, harmonogram; okresy nie mogą się nakładać (ograniczenie EXCLUDE w bazie).
- Wynagrodzenie z historią (stawka godzinowa / miesięczna, waluta, koszt godziny – D-05) widoczne
  i edytowalne tylko przez szefa (D-06); każdy podgląd trafia do dziennika.
- Organizacja: zespoły, stanowiska, harmonogramy pracy (domyślny „Pn–Pt 7:00–15:00”).
- Kierownik widzi tylko swoich ludzi (bezpośrednio lub przez zespół); poza zakresem – 404.
- Frontend: lista i profil pracownika, historia zmian, zakładka wynagrodzenia dla szefa, organizacja.
- Testy: 83 backend, 6 frontend. Odłożone: zdjęcie pracownika i przechowywanie plików (S3).

## 0.1.0 – etap 2: fundament (w przeglądzie)

- Struktura modułów backendu (`core`, `identity`, `org`, `currency`): modele / schematy / serwisy / routery.
- Konta i sesje przeniesione z programu wyceny: cookie HttpOnly + CSRF, limit prób logowania, polityka haseł,
  wymuszona zmiana hasła startowego, „wyloguj wszędzie”, zakończenie sesji po zmianie roli lub hasła.
- Role OWNER / ADMIN / MANAGER / EMPLOYEE / ACCOUNTANT w jednym miejscu (`app/core/permissions.py`);
  stawki i koszty tylko dla szefa (D-06); jeden szef w firmie, przekazanie roli szefa.
- Firma i ustawienia (pora nocna, okres rozliczeniowy, limit nadgodzin), `company_id` w tabelach danych (ADR-02).
- Święta ustawowe generowane do tabeli (z Wigilią od 2025 r.), słownik walut ISO 4217.
- Dziennik zdarzeń, migracje Alembic jako osobny krok (`python -m app.migrate`), `python -m app.setup`.
- Frontend: logowanie, układ mobile-first, użytkownicy, ustawienia firmy, moje konto, tryb ciemny.
- Testy: 43 backend (w tym macierz trasa × rola), 4 frontend; CI (ruff, pytest na PostgreSQL, migracje
  upgrade/check/downgrade, oxlint, Vitest, build, pip-audit, npm audit, obraz Docker).
