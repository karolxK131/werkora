# API_SPECIFICATION – REST API

Wersja: 0.1 (etap 1) · FastAPI, prefiks `/api/v1`, JSON (UTF-8). Dokumentacja OpenAPI generowana automatycznie (`/api/docs` tylko w `development`).

## 1. Konwencje

- **Uwierzytelnianie**: cookie sesji `HttpOnly` + `SameSite=Lax` (+ `Secure` w produkcji); zapisy (POST/PUT/PATCH/DELETE) wymagają nagłówka `X-CSRF-Token` równego cookie `csrf` (rozwiązanie z wycen, etap 4a).
- **Daty**: `YYYY-MM-DD`; godziny wpisu: `HH:MM` (czas lokalny firmy); znaczniki: ISO 8601 z offsetem.
- **Czas pracy**: minuty (`int`) + pole pomocnicze `hours` (string z jednym miejscem po przecinku) tylko w odpowiedziach.
- **Kwoty**: string dziesiętny (`"2200.00"`) + `currency` – nigdy liczba zmiennoprzecinkowa w JSON.
- **Listy**: `?page=1&page_size=50` (maks. 200), odpowiedź `{ "items": [...], "total": n }`; filtry jako parametry zapytania; sortowanie `?sort=-week_start`.
- **Współbieżność**: zasoby edytowalne z wielu urządzeń (karta czasu) mają pole `version`; zapis z nieaktualną wersją → `409 Conflict`.
- **Błędy**: `{ "detail": "komunikat po polsku", "code": "TIMESHEET_LOCKED", "fields": { "days[2].end_time": "..." } }`.

| Kod | Znaczenie |
|---|---|
| 400 | błędne żądanie |
| 401 | brak sesji |
| 403 | brak uprawnienia lub brak CSRF |
| 404 | brak zasobu **lub zasób poza zakresem użytkownika** (nie ujawniamy istnienia) |
| 409 | konflikt wersji, duplikat, niedozwolone przejście statusu |
| 422 | walidacja |
| 423 | okres zablokowany |

## 2. Uprawnienia

### 2.1. Role i zakresy

| Uprawnienie | OWNER | ADMIN | MANAGER | EMPLOYEE | ACCOUNTANT |
|---|---|---|---|---|---|
| zakres danych pracowników | firma | firma | **zespół** (pracownicy, dla których jest przełożonym lub kierownikiem zespołu w danym dniu) | **własne** | firma (odczyt) |
| `timesheet.approve` | ✓ | ✓ | ✓ (zespół, nie własne) | – | – |
| `period.lock` | ✓ | ✓ | – | – | – |
| `employee.manage` (kartoteka, warunki) | ✓ | ✓ | – | – | – |
| `pay.view` (stawki, koszty pracowników) | ✓ | – | – | – | – |
| `pay.manage` | ✓ | – | – | – | – |
| `leave.approve` | ✓ | ✓ | ✓ (zespół) | – | – |
| `leave.record` (choroba, nieobecności w imieniu) | ✓ | ✓ | – | – | ✓ |
| `records.confirm` (miesięczna ewidencja) | ✓ | ✓ | – | – | ✓ |
| `project.manage` | ✓ | ✓ | ✓ (projekty, którymi kieruje) | – | – |
| `task.edit` | ✓ | ✓ | ✓ | własne zadania (status, komentarze) | – |
| `cost.view` (kwoty kosztów projektów i raportów kosztowych) | ✓ | – (tylko godziny) | – (tylko godziny) | – | – (tylko godziny) |
| `report.export` | ✓ | bez kwot | zespół, bez kwot | własne | bez kwot |
| `user.manage`, `settings.manage` | ✓ | ✓ | – | – | – |
| przekazanie roli OWNER | ✓ | – | – | – | – |

Pracownik widzi poza własnymi danymi tylko informacje organizacyjne: listę współpracowników (imię, nazwisko, stanowisko, zespół, kontakt służbowy), projekty i zadania, w których uczestniczy, kalendarz nieobecności zespołu bez rodzaju nieobecności.

Decyzja Karola (D-06, 2026-12-06): **stawki i kwoty kosztów widzi wyłącznie szef (OWNER)**. Kwoty zbiorcze projektów też są ukryte, bo przy małym zespole zdradzają stawki pojedynczych osób.

### 2.2. Realizacja

- Każda trasa deklaruje uprawnienie: `Depends(require("timesheet.approve"))`. Trasy bez deklaracji nie przechodzą testu (test listuje wszystkie trasy aplikacji).
- Zakres danych: `scope = employee_scope(user, on_date)` z modułu `employees`; zapytania listujące filtrują po `scope`; dostęp do pojedynczego zasobu spoza zakresu → 404.
- Pola płacowe tylko w schematach `...WithPay`; serializer wybierany wg `pay.view`. Test macierzowy: trasa × rola × „czy w odpowiedzi występuje pole z listy pól płacowych”.

## 3. Uwierzytelnianie i konto (`/auth`)

| Metoda | Ścieżka | Opis |
|---|---|---|
| POST | `/auth/login` | `{email, password}` → ustawia cookie; limit prób |
| POST | `/auth/logout` | |
| POST | `/auth/logout-all` | wszystkie sesje konta |
| POST | `/auth/change-password` | `{current_password, new_password}` |
| POST | `/auth/password-reset/request`, `/auth/password-reset/confirm` | reset e-mailem (wymaga dostawcy e-mail) |
| GET | `/me` | konto, rola, uprawnienia (lista), powiązany pracownik, ustawienia UI |

## 4. Organizacja (`/org`)

| Metoda | Ścieżka | Uprawnienie |
|---|---|---|
| GET/PUT | `/org/company`, `/org/settings` | odczyt: wszyscy (część pól); zapis: `settings.manage` |
| GET/POST/PATCH | `/org/teams`, `/org/teams/{id}` | zapis: `employee.manage` |
| GET/POST/PATCH | `/org/positions` | j.w. |
| GET/POST/PATCH | `/org/schedules`, `/org/schedules/{id}` | j.w. |
| GET | `/org/holidays?year=2027` | wszyscy |
| GET/POST/PATCH | `/users`, `/users/{id}` | `user.manage` (zaproszenie, rola, dezaktywacja) |

## 5. Pracownicy (`/employees`)

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET | `/employees?status=active&team_id=&q=` | lista w zakresie użytkownika |
| POST | `/employees` | nowa kartoteka + pierwsze warunki (`employment_terms`, opcjonalnie `pay_terms`) w jednej transakcji |
| GET | `/employees/{id}` | profil; pola płacowe tylko z `pay.view` |
| PATCH | `/employees/{id}` | dane stałe (kontakt, adres) – zapis w dzienniku |
| POST | `/employees/{id}/photo` | multipart, JPEG/PNG ≤ 5 MB → S3 |
| GET | `/employees/{id}/terms` | historia warunków zatrudnienia |
| POST | `/employees/{id}/terms` | **nowe warunki od daty** `{valid_from, contract_type, fte, team_id, ...,  change_reason}` – serwer zamyka poprzedni okres |
| GET | `/employees/{id}/pay-terms` | historia wynagrodzeń (`pay.view`) |
| POST | `/employees/{id}/pay-terms` | nowe warunki wynagrodzenia od daty (`pay.manage`) |
| POST | `/employees/{id}/pay-terms/{tid}/cancel` | anulowanie wersji `draft` lub przyszłej |
| POST | `/employees/{id}/end-cooperation` | `{end_date, reason}` – zamyka warunki, dezaktywuje konto od daty |
| GET | `/employees/{id}/history` | oś czasu zmian (warunki, wynagrodzenie, dziennik) |

Przykład `POST /employees/12/pay-terms`:
```json
{ "component": "base", "pay_kind": "hourly", "unit": "hour", "amount": "22.00", "currency": "EUR",
  "valid_from": "2027-01-01", "status": "active", "employer_cost_factor": null }
```

## 6. Karty czasu (`/timesheets`)

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET | `/me/timesheets/{week_start}` | karta tygodnia (tworzona „w locie” jako pusta, z podpowiedziami harmonogramu, świętami i urlopami) |
| PUT | `/me/timesheets/{week_start}` | zapis wersji roboczej (całość tygodnia) `{version, days:[...], employee_comment}` |
| POST | `/me/timesheets/{week_start}/prefill` | `{source: "schedule" | "previous_week"}` – zwraca propozycję (bez zapisu) |
| POST | `/me/timesheets/{week_start}/submit` | DRAFT → SUBMITTED |
| POST | `/me/timesheets/{week_start}/withdraw` | SUBMITTED → DRAFT |
| GET | `/me/timesheets?from=&to=` | historia kart |
| GET | `/timesheets?status=submitted&team_id=&week_start=` | do zatwierdzenia (zakres) |
| GET | `/timesheets/{id}` | szczegóły + ostrzeżenia + historia rewizji |
| POST | `/timesheets/{id}/approve` | `{version}` |
| POST | `/timesheets/{id}/reject` | `{version, reason, type: "rejected" | "correction_requested", days?: [dates]}` |
| PUT | `/timesheets/{id}` | korekta przez przełożonego/admina `{version, days, reason}` – wymaga `reason` dla APPROVED |
| POST | `/timesheets/bulk-approve` | `{ids:[...]}` – tylko karty bez ostrzeżeń |
| GET | `/timesheets/{id}/revisions` | historia zmian |
| GET | `/timesheets/missing?week_start=` | pracownicy bez wysłanej karty |

Dzień w żądaniu:
```json
{ "work_date": "2027-01-04", "day_type": "work", "start_time": "07:00", "end_time": "16:00",
  "break_minutes": 30, "breaks": null, "comment": "",
  "allocations": [ {"category": "project", "project_id": 5, "task_id": null, "minutes": 300},
                   {"category": "project", "project_id": 7, "minutes": 120},
                   {"category": "internal", "minutes": 60} ] }
```
Odpowiedź zawiera wyliczone `worked_minutes`, `night_minutes`, `unallocated_minutes`, `warnings: [{code, message}]`.

## 7. Okresy i ewidencja (`/periods`, `/time-records`)

| Metoda | Ścieżka | Uprawnienie |
|---|---|---|
| GET | `/periods/{yyyy-mm}/status` | stan miesiąca: karty wg statusu, brakujące, ostrzeżenia, gotowość do blokady |
| POST | `/periods/{yyyy-mm}/lock` | `period.lock`; 409 gdy są karty niezatwierdzone (lista) |
| POST | `/periods/{yyyy-mm}/unlock` | `period.lock`, `{reason}` |
| GET | `/periods/{yyyy-mm}/payroll-export?format=xlsx\|csv` | `records.confirm`; zestawienie do płac (godziny, nadgodziny, nieobecności wg rodzaju); kolumny wynagrodzenia tylko z `pay.view` (szef); wpis w dzienniku |
| POST | `/time-records/generate` | `{month, employee_ids?}` – generuje rewizję ewidencji |
| GET | `/time-records?month=&employee_id=` | lista (zakres) |
| GET | `/time-records/{id}` | szczegóły dzienne + podsumowanie |
| POST | `/time-records/{id}/confirm` | `records.confirm` |
| GET | `/time-records/{id}/export?format=pdf|xlsx` | dokument ewidencji |

## 8. Urlopy (`/leave`)

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET | `/leave/types` | słownik |
| GET | `/me/leave/balances?year=` | salda własne (uprawnienie, przeniesienie, wykorzystane, zaplanowane, pozostało) |
| GET/POST | `/me/leave/requests` | własne wnioski / nowy wniosek `{leave_type_code, date_from, date_to, partial_minutes?, reason}` |
| POST | `/me/leave/requests/{id}/submit`, `/cancel` | |
| POST | `/leave/requests/preview` | rozpisanie na dni i wpływ na saldo – bez zapisu |
| GET | `/leave/requests?status=submitted&team_id=` | do akceptacji |
| POST | `/leave/requests/{id}/approve`, `/reject` | `leave.approve`; reject wymaga komentarza |
| POST | `/leave/requests` | wpis w imieniu pracownika (choroba, nieobecność) – `leave.record` |
| GET | `/leave/calendar?from=&to=&team_id=` | kalendarz (rodzaj nieobecności tylko dla uprawnionych) |
| GET | `/leave/entitlements?year=&employee_id=` | uprawnienia z opisem obliczenia |
| POST | `/leave/entitlements/calculate` | `{year, employee_ids?}` – przeliczenie (status `calculated`) |
| PATCH | `/leave/entitlements/{id}` | korekta `{adjustment_minutes, reason}` / potwierdzenie |

## 9. Projekty i zadania (`/projects`, `/tasks`)

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET/POST | `/projects` | lista (pracownik: tylko swoje), nowy projekt |
| GET/PATCH | `/projects/{id}` | szczegóły: budżet h, czas rzeczywisty; koszty tylko z `cost.view` |
| GET/POST/DELETE | `/projects/{id}/members` | członkowie (od–do) |
| GET | `/projects/{id}/time?group_by=employee|task|week` | czas projektowy |
| GET | `/projects/{id}/costs?month=` | koszty planowane vs rzeczywiste (`cost.view`) |
| GET | `/me/projects` | projekty do wyboru w karcie (aktywne, gdzie jestem członkiem) |
| GET/POST | `/tasks?project_id=&assignee=&status=&due_from=&due_to=` | lista (widoki: lista, Kanban, kalendarz, moje, projektu – ten sam endpoint z filtrami) |
| GET/PATCH/DELETE | `/tasks/{id}` | |
| POST | `/tasks/{id}/move` | `{status, position}` – Kanban (etap 6b): kolumna i miejsce w kolumnie od 0 |
| GET | `/tasks/calendar?date_from=&date_to=&project_id=&mine=` | kalendarz (etap 6b): zadania z terminem w zakresie ≤ 100 dni, z widocznych projektów |
| GET/POST | `/tasks/{id}/comments` | |
| POST | `/tasks/{id}/attachments` | multipart → S3 |
| GET | `/tasks/{id}/history` | z `audit_log` |

## 10. Waluty i koszty (`/currency`, `/costs`)

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET | `/currency/currencies` | aktywne waluty |
| PATCH | `/currency/currencies/{code}` | aktywacja (`settings.manage`) |
| GET | `/currency/rates?code=EUR&from=&to=` | kursy z pochodzeniem |
| GET | `/currency/rates/resolve?code=EUR&date=&purpose=labor|expense` | kurs wg polityki (z datą, tabelą, źródłem) |
| POST | `/currency/rates/backfill` | `{from, to}` – pobranie historii z NBP (`settings.manage`) |
| POST | `/currency/rates/manual` | kurs ręczny z uzasadnieniem |
| GET | `/costs/labor?month=&group_by=employee|team|project|currency` | koszty pracy: w walucie, kurs, PLN, status provisional/frozen (`pay.view`/`cost.view`) |
| GET | `/costs/summary?from=&to=` | koszty miesięczne, nadgodziny, szacowany koszt pracodawcy |

Wiersz kosztu w odpowiedzi:
```json
{ "employee_id": 12, "period_month": "2026-11", "project_id": 5, "minutes": 6000,
  "unit_rate": "22.0000", "amount": "2200.00", "currency": "EUR",
  "fx": {"rate": "4.250000", "effective_date": "2026-11-30", "table_no": "232/A/NBP/2026", "source": "NBP", "table": "A", "kind": "mid"},
  "amount_pln": "9350.00", "employer_cost_pln": null, "status": "frozen" }
```

## 11. Delegacje i wydatki (`/travel`) – etap 8

`GET/POST /travel/trips`, `GET/PATCH /travel/trips/{id}`, `POST /travel/trips/{id}/submit|approve|reject|settle`, `GET/POST /travel/expenses`, `POST /travel/expenses/{id}/receipt`, `GET /travel/per-diem-rates?country=&date=`.

## 12. Dashboard, raporty, powiadomienia, pliki

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET | `/dashboard` | liczniki wg roli: pracownicy, godziny (tydzień/miesiąc), nieuzupełnione karty, do zatwierdzenia, urlopy dziś/w tym tygodniu, nieobecności, zadania po terminie, projekty ponad budżetem, koszty miesiąca (PLN), nadgodziny; każdy licznik zawiera `link` do szczegółowego widoku (filtry API) |
| GET | `/reports/{report}?format=json|xlsx|csv|pdf&...` | raporty: `time-records`, `weekly-timesheets`, `overtime`, `leave`, `employee-costs`, `project-costs`, `costs-by-currency`, `costs-pln`, `tasks`, `utilization` |
| GET | `/notifications?unread=true` | |
| POST | `/notifications/{id}/read`, `/notifications/read-all` | |
| GET | `/files/{uuid}` | (projekt pierwotny: S3) – zrealizowane inaczej, patrz niżej |
| GET/POST | `/employees/{id}/documents` | dokumenty pracownika (po MVP): lista / dodanie (multipart: `category, title, issued_on?, valid_until?, notes?, file?`); `documents.manage`, umowy i aneksy tylko z `pay.view` |
| PUT/DELETE | `/documents/{id}` | zmiana danych / usunięcie z plikiem |
| POST | `/documents/{id}/file` | dodanie lub podmiana pliku |
| GET | `/documents/{id}/download` | pobranie (kadry albo sam pracownik), wpis w dzienniku |
| GET | `/documents/expiring?days=30` | po terminie i kończące się (najnowszy dokument z grupy); `documents.deadlines` – kierownik tylko badania i BHP zespołu, bez danych pliku |
| GET | `/documents/categories`, `/me/documents` | rodzaje widoczne dla roli; dokumenty zalogowanego pracownika |
| POST | `/tasks/{id}/attachments` | załącznik zadania (multipart `file`) |
| GET/DELETE | `/task-attachments/{id}/download`, `/task-attachments/{id}` | pobranie / usunięcie (autor albo kierownik projektu) |
| GET | `/audit?entity=&entity_id=` | dziennik (`settings.manage`) |
| GET | `/health` | stan aplikacji, bazy i zgodności schematu (bez danych) |

Eksporty większe niż ~5 000 wierszy – w MVP synchronicznie (jedna firma, mała skala); w razie potrzeby przeniesienie do workera bez zmiany kontraktu (`202 Accepted` + `/exports/{id}`).
