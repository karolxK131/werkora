# TIME_TRACKING_DESIGN – ręczne karty czasu, ewidencja i czas projektowy

Wersja: 0.1 (etap 1) · 2026-12-05

> Zastrzeżenie: zasady prawne opisane tu są założeniami projektowymi. Przed etapem 4 sprawdzają je **szef, kierownik i administrator** (D-10). System ułatwia prowadzenie ewidencji, ale odpowiedzialność za jej treść pozostaje po stronie pracodawcy.

## 1. Trzy warstwy danych

| Warstwa | Kto tworzy | Do czego służy | Tabela |
|---|---|---|---|
| **Tygodniowa karta czasu** | pracownik (ręcznie) | wygodny wpis godzin, zatwierdzanie przez przełożonego | `timesheets`, `timesheet_days` |
| **Czas projektowy** | pracownik (podział dnia) | koszty projektów, wykorzystanie czasu | `time_allocations` |
| **Miesięczna ewidencja czasu pracy** | system (generuje), kadry (potwierdzają) | dokument formalny dla UOP; ewidencja godzin dla UZ / samozatrudnionych | `monthly_time_records` |

Karta tygodniowa **nie jest** ewidencją w rozumieniu przepisów. Ewidencja powstaje z zatwierdzonych kart, wniosków urlopowych, nieobecności, kalendarza świąt i warunków zatrudnienia, a dopiero potem jest potwierdzana i zamrażana.

## 2. Tygodniowa karta – wpis

### 2.1. Pola dnia

| Pole | Uwagi |
|---|---|
| Rodzaj dnia | `praca`, `praca zdalna`, `delegacja`, `wolne (harmonogram)`, `święto`, `urlop`, `choroba`, `nieobecność usprawiedliwiona`, `nieobecność nieusprawiedliwiona`, `inne` |
| Od / Do | wymagane dla dni pracy; `Do ≤ Od` oznacza pracę przez północ (np. 22:00–06:00) |
| Przerwa | łączny czas w minutach **albo** lista przerw od–do (opcjonalnie, z oznaczeniem przerwy wliczanej do czasu pracy) |
| Komentarz | opcjonalny |
| Podział na projekty | opcjonalny w karcie, wymagany przy wysyłce, jeśli firma tak ustawi |

Dni urlopu i choroby **nie są wpisywane ręcznie w godzinach**: pojawiają się automatycznie z zatwierdzonych wniosków (`leave_request_days`) i są w karcie tylko do odczytu. Pracownik może wybrać „urlop” tylko jako skrót do złożenia wniosku.

### 2.2. Obliczenie czasu dnia (serwer, `worktime/rules.py`)

```
start = datetime(work_date, start_time, tz=Europe/Warsaw)
end   = datetime(work_date + (1 dzień jeśli end_time <= start_time), end_time, tz)
brutto_min = (end - start) w minutach rzeczywistych (zoneinfo → poprawnie przy zmianie czasu)
przerwy_niewliczane = suma przerw z paid=false  (albo break_minutes, gdy podano tylko sumę)
worked_minutes = brutto_min - przerwy_niewliczane
night_minutes  = część przedziału [start, end] przypadająca na porę nocną firmy, minus przerwy w tej porze
```

Przykład ze specyfikacji: 07:00–16:00, przerwa 30 min → 540 − 30 = **510 min = 8,5 h**; 07:00–15:00, 30 min → **7,5 h**.

Uwaga o przerwie 15 min (art. 134 KP): dla pracownika na UOP przerwa 15-minutowa przy dobowym wymiarze ≥ 6 h **jest wliczana do czasu pracy**. Domyślna przerwa podpowiadana z harmonogramu ma oznaczenie `paid`. Jeśli pracownik wpisze tylko sumę „30 min”, system traktuje ją jako niewliczaną (tak jak w przykładzie ze specyfikacji) – konwencję należy potwierdzić z kadrami (ryzyko R-03 w `IMPLEMENTATION_PLAN.md`).

### 2.3. Walidacje

Blokujące (zapis niemożliwy):
- `worked_minutes` ≤ 0 lub > 24 h; przerwa dłuższa niż czas brutto;
- dzień spoza tygodnia karty; dzień już w innej karcie (unikalność `employee_id, work_date`);
- dzień w zablokowanym okresie; dzień poza okresem zatrudnienia;
- przydziały projektowe > `worked_minutes`; projekt, w którym pracownik nie jest członkiem; zadanie z innego projektu.

Ostrzeżenia (zapis możliwy, widoczne dla pracownika i przełożonego, trafiają do ewidencji):
- brak 11 h odpoczynku dobowego / 35 h tygodniowego;
- ponowne rozpoczęcie pracy w tej samej dobie pracowniczej (praca w dobie liczona od godziny rozpoczęcia poprzedniego dnia – skutkuje nadgodzinami dobowymi);
- przekroczenie normy dobowej harmonogramu (potencjalne nadgodziny);
- praca w niedzielę lub święto, praca w porze nocnej;
- suma przydziałów projektowych < czasu pracy (jeśli firma wymaga pełnego podziału – przy wysyłce staje się blokadą).

### 2.4. Ergonomia (wymaganie priorytetowe)

- „Wypełnij wg harmonogramu” – wstawia godziny i przerwy z harmonogramu dla dni roboczych tygodnia; dni ze świętami i zatwierdzonymi urlopami pomija.
- „Kopiuj poprzedni dzień” / „Kopiuj poprzedni tydzień” (bez dni nieobecności).
- Autozapis wersji roboczej po każdej zmianie (debounce ~1 s) z `version` – przy konflikcie (edycja z dwóch urządzeń) komunikat i odświeżenie.
- Podział projektowy: domyślnie „ostatnio używane projekty”, szybkie przyciski „reszta dnia na projekt X”.

## 3. Statusy i przepływ

```
            zapisz               wyślij                  zatwierdź            zablokuj okres
 (brak) ──► DRAFT ─────────────► SUBMITTED ─────────────► APPROVED ─────────► LOCKED
              ▲                     │  │                     │                   │
              │   odrzuć (powód)    │  │ wycofaj (pracownik) │ cofnij (manager/   │ odblokuj okres
              └──── REJECTED ◄──────┘  └───────► DRAFT       │  admin, powód)     │ (admin, powód)
                        │ popraw                             ▼                   ▼
                        └────────► DRAFT                  SUBMITTED / korekta  APPROVED
```

| Przejście | Kto | Warunki / skutki |
|---|---|---|
| DRAFT → SUBMITTED | pracownik (lub admin w jego imieniu) | wszystkie dni robocze tygodnia uzupełnione (dzień pracy, nieobecność albo wolne); przydziały poprawne |
| SUBMITTED → DRAFT | pracownik | dopóki nikt nie zatwierdził |
| SUBMITTED → APPROVED | przełożony z zakresu (zespół) lub ADMIN/OWNER | nie można zatwierdzić własnej karty (poza OWNER) |
| SUBMITTED → REJECTED | j.w. | **powód wymagany**; powiadomienie pracownika |
| „Poproś o korektę” | j.w. | = REJECTED z typem `correction_requested` i wskazaniem dni |
| REJECTED → DRAFT | automatycznie przy pierwszej edycji pracownika | |
| APPROVED → korekta | przełożony / ADMIN | edycja zatwierdzonej karty tylko z **powodem**; zapis rewizji (migawka przed zmianą), karta wraca do APPROVED, pracownik dostaje powiadomienie z różnicą |
| APPROVED → LOCKED | ADMIN/OWNER przez blokadę miesiąca | wszystkie karty miesiąca muszą być APPROVED (albo jawnie pominięte z powodem); skutki: zamrożenie kosztów i potwierdzenie ewidencji |
| LOCKED → APPROVED | ADMIN/OWNER przez odblokowanie miesiąca | powód wymagany, wpis w `period_locks` i `audit_log`; ewidencja dostaje nową rewizję |

Tydzień na przełomie miesięcy: karta dotyczy tygodnia (pn–nd), blokada dotyczy dni miesiąca. Karta jest `LOCKED`, gdy wszystkie jej dni należą do zablokowanych miesięcy; częściowo zablokowana karta – dni zablokowane tylko do odczytu.

Każda zmiana statusu i każda korekta zapisuje `timesheet_revisions` (kto, kiedy, powód, migawka) – wymóg „każda korekta zatwierdzonych danych musi pozostawiać historię zmian”.

Przypomnienia (worker): w ustawiony dzień – pracownicy bez wysłanej karty za poprzedni tydzień; przełożeni – karty oczekujące > 2 dni.

## 4. Miesięczna ewidencja czasu pracy

### 4.1. Wymagania (rozporządzenie w sprawie dokumentacji pracowniczej, § 6 pkt 1 lit. a)

Ewidencja dla pracownika (UOP) obejmuje m.in.:
- liczbę przepracowanych godzin oraz godzinę rozpoczęcia i zakończenia pracy,
- godziny pracy w porze nocnej,
- godziny nadliczbowe,
- dni wolne od pracy z oznaczeniem tytułu ich udzielenia,
- (dyżury – poza MVP, model gotowy na rozszerzenie),
- rodzaj i wymiar zwolnień od pracy oraz innych usprawiedliwionych nieobecności,
- wymiar nieusprawiedliwionych nieobecności.

Dodatkowo system oznacza **pracę w niedziele i święta**, bo rodzi ona obowiązek udzielenia innego dnia wolnego lub dodatku – kadry muszą to widzieć w ewidencji. Ewidencja jest prowadzona odrębnie dla każdego pracownika i przechowywana jako część dokumentacji pracowniczej (PDF + migawka danych).

### 4.2. Generowanie

`worktime.service.generate_month(employee_id, month)` – czysta funkcja `build_record(terms, schedule, holidays, days, leaves, previous_period_state)`:

1. **Wymiar czasu pracy** (UOP, system podstawowy): `40 h × liczba pełnych tygodni + 8 h × dni od pn do pt pozostałe do końca okresu − 8 h × każde święto przypadające w dniu innym niż niedziela`, pomnożony przez etat. Liczony dla całego okresu rozliczeniowego i proporcjonalnie przy zatrudnieniu w trakcie okresu.
2. **Wiersze dzienne**: z zatwierdzonych kart (godziny od–do, czas, noc), z wniosków (urlop – rodzaj i wymiar), z kalendarza (święto, niedziela, dzień wolny z harmonogramu).
3. **Nadgodziny dobowe**: praca ponad normę dobową z harmonogramu (8 h w systemie podstawowym, wydłużona w równoważnym) w dobie pracowniczej, w tym ponowne podjęcie pracy w tej samej dobie.
4. **Nadgodziny z przekroczenia przeciętnej tygodniowej**: liczone **na koniec okresu rozliczeniowego** (czas przepracowany − wymiar − nadgodziny dobowe już policzone), z uwzględnieniem dni wolnych udzielonych w zamian.
5. **Podział nadgodzin wg dodatku**: 100% – w nocy, w niedziele i święta niebędące dla pracownika dniami pracy, w dniu wolnym udzielonym za pracę w niedzielę/święto, oraz za przekroczenie przeciętnej tygodniowej; 50% – pozostałe. System nie liczy kwot dodatków – tylko godziny.
6. **Kontrole**: limit roczny nadgodzin (domyślnie 150 h), odpoczynki 11 h / 35 h, praca w niedzielę/święto bez dnia wolnego w zamian w okresie rozliczeniowym → ostrzeżenia w `warnings`.
7. Wynik zapisany jako nowa rewizja `monthly_time_records` (`generated`), z `rules_version`.

Potwierdzenie (`confirmed`) – ADMIN/ACCOUNTANT, możliwe po zatwierdzeniu wszystkich kart miesiąca; wraz z blokadą okresu. Eksport PDF (układ: wiersz = dzień, kolumny jak w §4.1, podsumowanie miesiąca) i XLSX.

### 4.3. Systemy czasu pracy i formy współpracy

| Forma / system | Co generuje system | MVP |
|---|---|---|
| UOP – system podstawowy (8 h / 40 h, okres 1–4 mies.) | pełna ewidencja, wymiar, nadgodziny | **tak** |
| UOP – system równoważny | j.w., norma dobowa z harmonogramu indywidualnego (do 12 h) | etap po MVP (wymaga grafików dziennych) |
| UOP – zadaniowy | ewidencja bez godzin rozpoczęcia/zakończenia (tylko dni pracy i nieobecności), brak nadgodzin z kart | tak (prosty wariant) |
| UOP – ruchomy czas pracy | jak podstawowy, z rozpoczęciem w przedziale | tak (podstawowy + brak ostrzeżeń o rozpoczęciu) |
| UOP – niepełny etat | wymiar × etat; godziny ponad wymiar etatu, ale w normie dobowej, oznaczone osobno („ponad wymiar etatu”) – dodatek zależy od umowy | tak |
| Umowa zlecenie (os. fizyczna) | **ewidencja liczby godzin wykonania zlecenia** (wymóg dla minimalnej stawki godzinowej) – suma godzin w miesiącu, bez nadgodzin i nocy | **tak** |
| B2B – samozatrudniony bez pracowników | j.w. (ewidencja godzin, gdy rozliczenie godzinowe) | tak |
| B2B – firma / rozliczenie ryczałtowe, umowa o dzieło | karta opcjonalna – tylko czas projektowy do kosztów, bez ewidencji formalnej | tak |

Firma używa **umów o pracę i umów zlecenie** (D-08) – w MVP implementujemy wiersze UOP (podstawowy, niepełny etat) i umowę zlecenie; pozostałe zostają opisane na przyszłość.

Pole `employment_terms.requires_formal_record` + `contract_type` + `working_time_system` decydują o rodzaju dokumentu. Reguły są w jednym module z numerem wersji – zmiana przepisów = nowa wersja reguł, stare ewidencje zachowują swoją.

## 5. Czas projektowy

- Podział dotyczy **dnia pracy z karty** (nie osobnego licznika), więc godziny projektowe nigdy nie istnieją bez godzin pracy.
- `SUM(time_allocations.minutes) ≤ worked_minutes` dnia – kontrola przy zapisie (serwis), przy wysyłce karty i wyzwalaczem odroczonym w bazie.
- Unikalność dnia (`employee_id, work_date`) + unikalność wiersza przydziału (dzień, kategoria, projekt, zadanie) wyklucza podwójne rozliczenie tych samych godzin.
- Kategorie: `projekt` (wymaga projektu, opcjonalnie zadania), `prace wewnętrzne`, `inne`. Czas nieprzydzielony = pozostała różnica (raportowana jako „nieprzypisany”).
- Ustawienie firmy: „wymagaj pełnego podziału przy wysyłce” (domyślnie: tak dla osób przypisanych do projektów).
- Raporty: czas wg projektu / zadania / pracownika / zespołu, porównanie z budżetem godzinowym projektu (`projects.budget_minutes`), ostrzeżenie przy 80% i 100% budżetu.
- Zmiana przydziałów po zatwierdzeniu = korekta karty (rewizja), po blokadzie – tylko przez odblokowanie okresu.

## 6. Przypadki referencyjne (testy jak „złote” w wycenach)

Każdy przypadek ręcznie przeliczony, porównywany co do minuty:

| Nr | Przypadek | Oczekiwany wynik |
|---|---|---|
| T-01 | 07:00–16:00, przerwa 30 min | 510 min |
| T-02 | 22:00–06:00, pora nocna 22–6 | 480 min, noc 480 min |
| T-03 | 22:00–06:00 w noc zmiany czasu na zimowy (październik) | 540 min |
| T-04 | 22:00–06:00 w noc zmiany czasu na letni (marzec) | 420 min |
| T-05 | pn 14:00–22:00, wt 08:00–16:00 | doba pracownicza pn trwa od 14:00 do wt 14:00; we wtorek 08:00–14:00 to ponowna praca w tej samej dobie → **6 h nadgodzin dobowych**; ostrzeżenie o braku 11 h odpoczynku |
| T-06 | luty 2027, etat 1/1, bez świąt w dni robocze | wymiar 160 h |
| T-07 | etat 1/2, miesiąc z 21 dniami roboczymi | wymiar 84 h |
| T-08 | praca w sobotę (dzień wolny W5) 8 h bez dnia wolnego w okresie | 8 h nadgodzin 100% (przekroczenie przeciętnej) na koniec okresu |
| T-09 | praca w święto przypadające w środę | ostrzeżenie: dzień wolny do udzielenia; noc/niedziela/święto oznaczone |
| T-10 | zlecenie: 4 tygodnie po 30 h | ewidencja godzin 120 h, brak nadgodzin |
| T-11 | przydziały 5 h + 2 h + 1 h przy 8 h pracy | OK; 5 h + 4 h → błąd zapisu |
| T-12 | urlop 1 dzień przy etacie 1/2 (4 h) | dzień urlopu = 240 min |

Wyniki T-05, T-08 i T-09 dotyczą interpretacji przepisów – do potwierdzenia z kadrami przed implementacją.

## 7. Urlopy i nieobecności (model)

Urlopy są osobnym modułem (`leave/`), ale bezpośrednio zasilają karty i ewidencję, dlatego opisane są tutaj. Tabele: `DATABASE_SCHEMA.md` §6.

### 7.1. Zasada: reguła zależy od formy współpracy

| Forma | Polityka (`employment_terms.leave_policy`) | Uprawnienia |
|---|---|---|
| UOP | `kodeks` | urlop wypoczynkowy, na żądanie, okolicznościowy, opieka nad dzieckiem (art. 188), urlop opiekuńczy (art. 173¹), zwolnienie z powodu siły wyższej (art. 148¹), bezpłatny, choroba (rejestrowana przez kadry), inne |
| UZ, B2B | `umowna` lub `brak` | „dni wolne wg umowy” (limit z `contractual_leave_days`), nieobecność – bez reguł kodeksowych |
| UOD | `brak` | tylko informacja o niedostępności (kalendarz) |

### 7.2. Naliczanie urlopu wypoczynkowego (UOP) – `leave/accrual.py`

1. **Wymiar roczny**: 20 dni przy stażu < 10 lat, 26 dni przy stażu ≥ 10 lat. Staż = okresy zatrudnienia + okres nauki (`education_seniority_months`) + okresy wliczane od 2026 r. (zlecenia, działalność – na podstawie zaświadczenia ZUS przedstawionego przez pracownika; u pracodawców prywatnych od 1.05.2026). System nie liczy stażu z dokumentów – kadry wpisują `prior_seniority_months`, system pilnuje daty osiągnięcia 10 lat (zmiana wymiaru w trakcie roku).
2. **Etat**: wymiar proporcjonalny do etatu, niepełny dzień zaokrąglany w górę do pełnego dnia.
3. **Część roku**: proporcjonalnie przy zatrudnieniu lub zakończeniu w trakcie roku; pierwsza praca w życiu – 1/12 wymiaru po każdym przepracowanym miesiącu w roku rozpoczęcia.
4. **Ewidencja w godzinach**: dzień urlopu = norma dobowa pracownika (8 h × etat lub wg harmonogramu) – saldo trzymane w minutach, prezentowane w dniach i godzinach.
5. **Na żądanie**: 4 dni w roku, zużywają limit wypoczynkowego (`consumes_type_code`).
6. **Zaległy urlop**: przeniesienie salda na kolejny rok (`carried_over_minutes`), ostrzeżenie przed 30 września.
7. Wynik zapisany z opisem obliczenia (`leave_entitlements.calculation`), widocznym dla kadr; **status `calculated` → `confirmed`** po sprawdzeniu przez ADMIN/ACCOUNTANT. Ręczna korekta (`adjustment_minutes`) zawsze z powodem.

Limity pozostałych rodzajów (art. 188: 2 dni lub 16 h, opiekuńczy: 5 dni, siła wyższa: 2 dni lub 16 h, okolicznościowy: 1–2 dni wg okoliczności) są danymi w `leave_types`, nie stałymi w kodzie.

### 7.3. Wniosek

```
DRAFT → SUBMITTED → APPROVED → (CANCELLED – przed rozpoczęciem przez pracownika, później przez przełożonego/ADMIN)
                 └→ REJECTED (z komentarzem)
```

- Rozpisanie na dni (`leave_request_days`) wg harmonogramu: weekendy wg harmonogramu i święta pomijane; częściowy dzień – `partial_minutes`.
- Kontrole: wystarczające saldo (blokada, chyba że rodzaj bez limitu), brak nakładania z innym zatwierdzonym wnioskiem, brak wpisanej pracy w karcie tego dnia (konflikt pokazany do wyjaśnienia), okres niezablokowany.
- Zatwierdzenie wstawia dni nieobecności do kart (tylko do odczytu); anulowanie je usuwa (karta zatwierdzona → korekta z rewizją).
- Chorobę i nieobecności nieusprawiedliwione wprowadza ADMIN/ACCOUNTANT w imieniu pracownika.
- Kalendarz zespołu: przełożony widzi nieobecności zespołu; pracownik – własne oraz (ustawienie) „kto jest nieobecny” w zespole bez rodzaju nieobecności.
- Powiadomienia: nowy wniosek → przełożony; decyzja → pracownik.

## 8. Poza zakresem MVP

Mechanizm start/stop, geolokalizacja (zgodnie ze specyfikacją – nie będą implementowane), grafiki zmianowe dzienne, dyżury, import z czytników RCP, praca w trybie offline.
