# Plan etapu 4 – system użytkowników

Stan: **zaakceptowany 2026-12-05** z rekomendacjami U-1…U-6 (dostawca e-maili: EmailLabs; 4a w realizacji, 4b po podaniu domeny). Wersja bazowa: 0.4.0 (`main`, etap 3 scalony). Gałąź: `etap-4`.

## 1. Cel

Konta i uprawnienia gotowe dla wielu firm: bezpieczne sesje, role egzekwowane w API (Employee bez
kosztów – D-03 a), zarządzanie członkami firmy, a w drugiej części: rejestracja firmy, zaproszenia i reset
hasła e-mailem.

## 2. Stan wyjściowy (0.4.0)

| Obszar | Teraz | Problem |
|---|---|---|
| Sesja | JWT w `localStorage`, nagłówek `Authorization`, 12 h | token dostępny dla skryptów strony; wylogowanie tylko po stronie przeglądarki (unieważnia go dopiero zmiana hasła) |
| Role | owner/admin/estimator/employee w członkostwie; trasy sprawdzają 3 poziomy (admin/editor/viewer) | **Employee widzi koszty, marże i stawki** w API, edytorze i XLSX (EMPLOYEE_ROLE_SECURITY_SPEC §3) |
| Logowanie | hasło ≥ 10 znaków, bcrypt | brak limitu prób (zgadywanie haseł) |
| Firmy i członkowie | operator: `python -m app.tenants`; admin firmy tworzy konta z hasłem startowym | brak zaproszeń, rejestracji, resetu hasła e-mailem |

## 3. Dwie części (jak w etapie 3)

- **4a – bez e-maili (można zacząć od razu po akceptacji):** E4-05, E4-01, E4-06, limit prób z E4-03,
  UI tych zmian. Raport cząstkowy po 4a.
- **4b – wymaga dostawcy e-maili (D-10) i domeny:** E4-02, E4-03 (reset), E4-04, UI rejestracji
  i zaproszeń, testy E2E w przeglądarce.

## 4. Zadania

| ID | Część | Zadanie | Kryterium ukończenia | Test |
|---|---|---|---|---|
| E4-05 | 4a | Uprawnienia w jednym miejscu: tabela `uprawnienie → role`, zależność `require(perm)` na każdej trasie; **Employee: odpowiedzi API z listą dozwolonych pól** (bez cen zakupu, kosztów, stawek, narzutów, marż), zapis = 403, eksport XLSX/porównania/wersje = 403 | macierz trasa × rola pokryta testami; nowa trasa bez uprawnienia = błąd CI; przeszukanie odpowiedzi Employee nie znajduje pól zakazanych | testy generowane z OpenAPI (jak izolacja w 3b) |
| E4-01 | 4a | Sesje po stronie serwera (ADR-005): tabela `sessions` (skrót tokenu, konto, aktywna firma, wygaśnięcie, ostatnia aktywność), cookie `HttpOnly; Secure; SameSite=Lax`, ochrona CSRF (double-submit), wylogowanie = usunięcie sesji, „wyloguj wszędzie”, unieważnienie przy zmianie hasła i odebraniu członkostwa | po wylogowaniu cookie nie działa; skrypt strony nie widzi tokenu; żądanie bez tokenu CSRF = 403 | testy API |
| E4-03a | 4a | Limit prób logowania: 5/min na konto, 20/min na adres IP, komunikat bez ujawniania istnienia konta; tabela prób (działa przy kilku procesach) | 6. próba w minucie = 429; poprawne logowanie po minucie | testy API |
| E4-06 | 4a | Członkowie firmy: lista, zmiana roli, odebranie dostępu (od następnego żądania + usunięcie sesji), przekazanie roli właściciela; właściciel nie może usunąć siebie, jeśli jest jedynym; polecenie operatora `python -m app.passwords` (reset hasła, odblokowanie konta) | odebranie członkostwa natychmiast odcina dostęp | testy API |
| E4-07a | 4a | UI: logowanie przez cookie, wylogowanie, ekran członków firmy, widok projektu dla Employee (bez kolumn kosztów – tylko wygoda, ochrona jest w API) | – | Vitest + test ręczny |
| E4-02 | 4b | Rejestracja z weryfikacją e-maila i założeniem firmy (Owner, biblioteka startowa bez cen); włączana flagą `REGISTRATION_OPEN` | nowa firma w < 5 min; bez weryfikacji e-maila brak dostępu | testy API + E2E |
| E4-03 | 4b | Reset hasła: jednorazowy token ważny 1 h (w bazie tylko skrót), unieważnia sesje; ta sama odpowiedź dla istniejącego i nieistniejącego konta | token działa raz; po 1 h nie działa | testy API |
| E4-04 | 4b | Zaproszenia: wysyłka, akceptacja (nowe lub istniejące konto), wygaśnięcie (7 dni), cofnięcie | zaproszony dołącza z właściwą rolą; cofnięte/wygasłe nie działa | testy API + E2E |
| E4-08 | 4b | Moduł e-mail z adapterem (SMTP/API dostawcy), w dev i testach skrzynka lokalna (Mailpit), szablony PL, dziennik wysyłek bez treści haseł/tokenów | wiadomości dochodzą; brak dostawcy w instalacji lokalnej = funkcje e-mail wyłączone, reszta działa | testy + test ręczny |
| E4-07b | 4b | UI: rejestracja, akceptacja zaproszenia, reset hasła; E2E w przeglądarce (Playwright) dla tych ścieżek | – | E2E w CI |

Nakład (roadmapa): 12–18 osobodni.

## 5. Ważne skutki

- **Instalacja na Windows (SQLite):** logowanie dalej przez przeglądarkę na `localhost`; cookie działa
  bez HTTPS tylko lokalnie (flaga `Secure` wymagana w produkcji). Funkcje e-mail lokalnie wyłączone –
  hasło resetuje administrator na ekranie członków albo operator nowym poleceniem `python -m app.passwords` (E4-06). Po aktualizacji wszyscy
  logują się ponownie (zmiana sposobu sesji).
- **Employee** po 4a przestaje widzieć koszty także w API i eksporcie – jeśli ktoś w Twojej firmie ma dziś
  rolę „podgląd” i korzysta z kosztów, trzeba mu nadać rolę Estimator.
- **Aplikacje zewnętrzne / skrypty** korzystające z tokenu w nagłówku: dziś brak – nagłówek
  `Authorization` zostaje tylko dla testów i narzędzi, jeśli zdecydujesz (U-2).

## 6. Decyzje do potwierdzenia

| Nr | Pytanie | Rekomendacja |
|---|---|---|
| U-1 (D-10) | Dostawca e-maili (wymagany dopiero w 4b) | **EmailLabs** (polska firma, przetwarzanie w EOG, plan darmowy do 9 000 e-maili/mies., wsparcie po polsku). Alternatywy z danymi w UE: Mailjet (od ok. 8 €/mies.), Brevo (od ok. 7 €/mies.; wsparcie częściowo poza UE). Kod przez adapter – zmiana dostawcy bez przepisywania. Wymaga Twojej domeny i wpisów DNS (SPF, DKIM, DMARC). |
| U-2 | Sesje | **cookie HttpOnly + CSRF (ADR-005)**, JWT w nagłówku usunięty z przeglądarki; zostaje tylko w testach. |
| U-3 | Rejestracja w pilotażu | **wdrożona, ale wyłączona flagą** – firmy pilotażowe zakładasz Ty (zaproszenie właściciela); otwarcie rejestracji to jedna zmiana konfiguracji. |
| U-4 | Co widzi Employee (EMPLOYEE_ROLE_SECURITY_SPEC §2) | **projekt, klient, sekcje i pozycje z ilościami, opisem i lokalizacją, ceny sprzedaży z oferty (netto/VAT/brutto), roboczogodziny i czas realizacji**; bez cen zakupu, kosztów, stawek, narzutów, marż i rentowności. |
| U-5 | Polityka haseł | **min. 12 znaków dla nowych i zmienianych haseł** + odrzucanie haseł z listy najczęstszych (lista lokalna, bez wysyłania hasła na zewnątrz); obecne hasła działają do zmiany. |
| U-6 | Podział | **4a teraz, 4b po decyzji U-1 i podaniu domeny**; raport cząstkowy po 4a. |

## 7. Kryteria akceptacji etapu 4

1. Wszystkie dotychczasowe testy zielone (SQLite, PostgreSQL, PostgreSQL + RLS); testy złote i referencyjne bez zmian.
2. Macierz uprawnień: każda trasa × 4 role w testach; Employee nie dostaje żadnego pola zakazanego (test przeszukujący odpowiedzi).
3. Wylogowanie, zmiana hasła i odebranie członkostwa unieważniają sesje od następnego żądania.
4. Limit prób logowania działa; brak ujawniania istnienia konta.
5. (4b) Rejestracja, zaproszenie i reset hasła działają end-to-end na skrzynce testowej; tokeny jednorazowe, w bazie tylko skróty.
6. Raport etapu i Twoja akceptacja przed scaleniem (0.5.0) i etapem 5.

## 8. Ryzyka

| Ryzyko | Zabezpieczenie |
|---|---|
| koszty „wyciekają” Employee przez zapomniane pole lub nową trasę | lista dozwolonych pól (nie lista zakazanych) + test generowany po wszystkich trasach |
| CSRF po przejściu na cookie | double-submit token, `SameSite=Lax`, testy żądań bez tokenu |
| e-maile trafiają do spamu | SPF/DKIM/DMARC na Twojej domenie przed 4b; test na kilku skrzynkach |
| zablokowanie właściciela (limit prób, utrata hasła) | odblokowanie i reset przez operatora (nowe `python -m app.passwords`, E4-06), dziennik zdarzeń |

## 9. Wycofanie

Każda migracja z downgrade; kopia bazy przed migracją lokalnej. Sesje: przy wycofaniu wszyscy logują
się ponownie. Kod: `git revert` scalenia `etap-4`.
