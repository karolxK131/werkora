# CURRENCY_DESIGN – wynagrodzenia wielowalutowe, kursy NBP i koszty

Wersja: 0.1 (etap 1) · 2026-12-05

## 1. Zasady

1. Każda kwota ma walutę (ISO 4217). Nie ma kwoty „bez waluty”, nie ma sumowania różnych walut bez przeliczenia.
2. Waluta raportowania: **PLN** (`companies.report_currency`).
3. Kwoty przechowywane jako `NUMERIC`, obliczenia w Pythonie na `Decimal`, zaokrąglenie `ROUND_HALF_UP` do jednostek pomocniczych waluty (`currencies.minor_units`, zwykle 2) **tylko na końcu** obliczenia.
4. Kursy pochodzą z API NBP, są zapisywane z pełnym pochodzeniem i **nigdy nie zmieniają zamrożonych rozliczeń**.
5. System liczy **koszty operacyjne**, nie wynagrodzenia netto, podatki ani składki. Przeliczenia podatkowe i składkowe są poza systemem (patrz §7).

## 2. Model warunków wynagrodzenia (`pay_terms`)

Każdy zestaw warunków ma: kwotę, walutę, rodzaj, jednostkę rozliczenia, datę obowiązywania (`valid_from`/`valid_to`) i status.

| Rodzaj (`pay_kind`) | Jednostka | Składnik (`component`) | Przykład |
|---|---|---|---|
| stawka godzinowa | `hour` | `base` | 22,00 EUR/h |
| wynagrodzenie miesięczne | `month` | `base` | 8 000,00 PLN/mies. |
| wynagrodzenie dzienne | `day` | `base` | 900,00 CZK/dzień |
| stały składnik | `month` | `fixed` | dodatek funkcyjny 500 PLN/mies. |
| dodatkowy składnik | `one_time` / `month` | `additional` | premia 1 000 PLN za 11.2026 |

Reguły:
- W danym dniu pracownik ma **dokładnie jedną** aktywną podstawę (`base`) – ograniczenie EXCLUDE w bazie. Składników `fixed`/`additional` może być wiele.
- Zmiana stawki lub waluty = **nowy wiersz** z nową datą obowiązywania; poprzedni dostaje `valid_to = valid_from_nowego − 1 dzień` i status `superseded`. Wiersza obowiązującego w przeszłości nie edytujemy (korekta błędu tylko przez ADMIN/OWNER, z powodem w dzienniku i przeliczeniem kosztów niezamrożonych).
- Statusy: `draft` (przygotowana podwyżka, jeszcze nie zatwierdzona), `active`, `superseded`, `cancelled`.
- Waluta wynagrodzenia jest cechą warunków, nie pracownika – zmiana z PLN na EUR od 1.01 to nowy wiersz.
- Dostęp do `pay_terms` i kwot kosztów: **wyłącznie OWNER (szef)** – decyzja D-06. Pozostałe role widzą tylko godziny.

## 3. Koszt bazowy pracy

Czysta funkcja `costs/calc.py: labor_cost(minutes_by_project, pay_terms, month_context) → rows`. Wejście: zatwierdzone minuty pracy w miesiącu (z podziałem na projekty) i warunki obowiązujące w poszczególnych dniach (zmiana stawki w połowie miesiąca dzieli obliczenie na dwa przedziały).

| Rodzaj | Koszt bazowy | Przypisanie do projektów |
|---|---|---|
| godzinowa | `minuty / 60 × stawka` | wprost z minut projektu |
| dzienna | `liczba dni pracy × stawka dzienna` | w dniu proporcjonalnie do minut projektów |
| miesięczna | kwota miesięczna (proporcjonalnie do dni obowiązywania, gdy zmiana w trakcie miesiąca lub zatrudnienie od/do) | **stawka godzinowa kosztu ustawiona przez pracodawcę** (`cost_hourly_rate`) × minuty projektu; gdy nie ustawiona – podpowiedź kwota / wymiar godzin miesiąca; różnica do kwoty miesięcznej raportowana jako „koszt nieprzypisany” |
| stały składnik | kwota miesięczna | jak miesięczna |
| dodatkowy składnik | kwota | domyślnie nieprzypisany; opcjonalnie wskazany projekt |

Decyzja Karola (D-05): stawkę godzinową kosztu dla osób na pensji miesięcznej **ustawia pracodawca** – może w niej uwzględnić np. urlopy czy narzut. Stawka ma walutę i datę obowiązywania razem z warunkami wynagrodzenia (zmiana = nowa wersja). Gdy nie jest ustawiona, system proponuje kwotę / wymiar godzin miesiąca i oznacza koszt jako „stawka domyślna”.

Nadgodziny: koszt bazowy liczony ze stawki × godziny. Dla UOP system może pokazać **szacowany** dodatek za nadgodziny (50% / 100% stawki efektywnej) jako osobną kolumnę – włączane ustawieniem, opisane jako szacunek.

Zaokrąglenia: kwota każdego wiersza (pracownik × miesiąc × projekt) zaokrąglana do 0,01; przy kwotach stałych (miesięczna) różnicę groszową dopisuje się do największego wiersza, aby suma wierszy = kwota (metoda największej reszty).

### Szacowany koszt pracodawcy

Specyfikacja wymaga oddzielenia wynagrodzenia od pełnego kosztu pracodawcy. System **nie liczy składek**. Zamiast tego `pay_terms.employer_cost_factor` (np. 1,2048 dla UOP – wartość wpisuje właściciel lub księgowa) daje kolumnę „szacowany koszt pracodawcy = koszt bazowy × mnożnik”. Brak mnożnika = kolumna pusta (nie zero). Dla B2B mnożnik zwykle 1,0 (faktura netto).

## 4. Kursy walut

### 4.1. Źródło: API NBP

- Adres bazowy: `https://api.nbp.pl/api/` (wyłącznie HTTPS), format JSON.
- Tabela **A** – kursy średnie najważniejszych walut (EUR, USD, GBP, CHF, CZK i in.), publikowana w dni robocze.
- Tabela **B** – kursy średnie pozostałych walut, publikowana raz w tygodniu (środa).
- Tabela **C** – kursy kupna/sprzedaży (`bid`/`ask`) – zapisywana opcjonalnie, nieużywana w raportach kosztowych.
- Zapytania: `exchangerates/tables/A/{data}/`, `exchangerates/tables/A/{od}/{do}/` (zakres maks. **93 dni** na zapytanie), `exchangerates/rates/A/{kod}/{data}/`. Brak tabeli w danym dniu (weekend, święto, przed publikacją) = **404**.
- Pola odpowiedzi: `table`, `no` (numer tabeli, np. `236/A/NBP/2026`), `effectiveDate`, `rates[] {currency, code, mid}` (tabela C: `bid`, `ask`, `tradingDate`).

### 4.2. Pobieranie (`worker`, moduł `currency/nbp.py`)

| Zadanie | Kiedy | Opis |
|---|---|---|
| `fetch_table_a` | dni robocze 12:45 i 16:00 (Europe/Warsaw) | pobiera tabelę A z dnia; 404 = jeszcze nie opublikowana, ponowienie o 16:00 |
| `fetch_table_b` | środa 12:45 i 16:00, czwartek 9:00 | tabela B |
| `backfill(od, do)` | ręcznie (admin) lub przy starcie | historia w porcjach po 93 dni |
| `ensure_rate(waluta, data)` | przy obliczeniu kosztu, gdy brak kursu | pobiera brakującą tabelę na żądanie |

- Zapis całej tabeli (wszystkie waluty) – kilkadziesiąt wierszy dziennie, bez filtrowania.
- Wstawianie idempotentne (`ON CONFLICT DO NOTHING` po unikalnym kluczu źródło/tabela/waluta/rodzaj/data). Zapisywane: kurs, data obowiązywania (`effectiveDate`), data pobrania (`fetched_at`), źródło (`NBP`), tabela i jej numer, rodzaj kursu (`mid`/`bid`/`ask`).
- Kurs w bazie nie jest aktualizowany. Gdyby NBP opublikował korektę – nowy wiersz i oznaczenie poprzedniego `superseded_by`; zamrożone koszty dalej wskazują stary wiersz.
- Błędy sieci: ponowienie z narastającym odstępem, po 3 nieudanych dniach powiadomienie administratora.
- Kurs ręczny (`source = 'MANUAL'`) – dla walut spoza tabel NBP lub awarii API; wprowadza ADMIN/OWNER, wpis w dzienniku, oznaczony w raportach.

### 4.3. Wybór kursu – polityka (`company_settings.fx_policy`)

| Zastosowanie | Domyślna reguła | Uzasadnienie |
|---|---|---|
| koszty pracy za miesiąc | ostatnia tabela A z datą ≤ **ostatniego dnia miesiąca** (`last_table_before_period_end`) | jeden kurs na miesiąc – raport czytelny i powtarzalny |
| wydatki i delegacje | ostatnia tabela A z datą **< dnia wydatku** (dzień roboczy poprzedzający) | spójne z praktyką rozliczeń wydatków |
| raporty „na dziś” (koszty niezamrożone, planowanie) | najnowsza dostępna tabela A | oznaczone jako szacunek |

Waluta z tabeli B: ostatnia tabela B z datą ≤ dnia odniesienia. PLN: kurs 1, bez wiersza kursu.

Raport zawsze pokazuje przy przeliczeniu: **kwotę w walucie oryginalnej, kurs, datę kursu (effectiveDate), numer tabeli i źródło**.

## 5. Zamrażanie (ochrona zatwierdzonych rozliczeń)

- Do czasu blokady okresu koszty w `labor_costs` mają status `provisional` i są przeliczane przy każdej zmianie kart, stawek lub po pobraniu kursu.
- Blokada miesiąca (`period_locks`) zamraża wiersze: zapisuje `pay_terms_id`, `unit_rate`, `exchange_rate_id`, **kopię kursu** `rate_used`, `amount`, `amount_pln`, `calc_version`, `frozen_at`. Status `frozen`.
- Koszty `frozen` nie są przeliczane automatycznie – ani przez nowe kursy, ani przez zmianę stawki z datą wsteczną. Taka zmiana generuje tylko ostrzeżenie „warunki zmienione po zamrożeniu okresu 11.2026”.
- Korekta zamrożonego okresu: odblokowanie (ADMIN/OWNER, powód), przeliczenie, ponowne zamrożenie. Poprzednie wartości zostają w `audit_log` (diff).
- To samo dotyczy zatwierdzonych wydatków i delegacji (kurs zapisywany przy zatwierdzeniu).

## 6. Raportowanie – przykład ze specyfikacji

Listopad 2026. Kurs EUR – wartość przykładowa.

| Pracownik | Godziny | Stawka | Koszt bazowy (waluta) | Kurs | Data kursu / tabela | Źródło | Koszt PLN |
|---|---|---|---|---|---|---|---|
| A | 100 h | 22,00 EUR/h | 2 200,00 EUR | 4,2500 | 2026-11-30 / nnn/A/NBP/2026 | NBP, tab. A, mid | 9 350,00 |
| B | 160 h | 100,00 PLN/h | 16 000,00 PLN | 1 | – | – | 16 000,00 |
| **Razem** | 260 h | | 2 200,00 EUR + 16 000,00 PLN | | | | **25 350,00 PLN** |

Raporty kosztów: wg pracownika, zespołu, projektu, miesiąca; „koszty w podziale na waluty” (sumy w każdej walucie osobno) i „koszty przeliczone na PLN”. Sumy przekrojowe nigdy nie łączą walut bez przeliczenia (lekcja H-03 z audytu wycen).

## 7. Rozdzielenie: koszty operacyjne vs przeliczenia podatkowe i składkowe

| | Operacyjne przeliczenie kosztów (w systemie) | Przeliczenia podatkowe i składkowe (poza systemem) |
|---|---|---|
| Cel | kontrola kosztów, rentowność projektów | PIT, ZUS, księgi |
| Reguła kursu | polityka firmy (§4.3), jedna na miesiąc | wynikają z przepisów podatkowych dla danej transakcji |
| Kto liczy | system | biuro rachunkowe / program płacowy |
| Wynik | `labor_costs.amount_pln` | nie przechowujemy |

System może **eksportować dane źródłowe** dla księgowości (kwota, waluta, data, godziny) – bez wyliczania podatku czy składek. Pola nazwane jednoznacznie: „koszt operacyjny (PLN, kurs wg polityki firmy)”.

## 8. Waluty ISO 4217

- Tabela `currencies` wypełniana z listy ISO 4217 (kod, nazwa, liczba miejsc po przecinku) przy pierwszej migracji; aktywne domyślnie: PLN, EUR, USD, GBP, CHF, CZK (+ możliwość aktywowania kolejnych przez ADMIN).
- `nbp_table` oznacza, z której tabeli NBP pochodzi kurs (A/B), lub `NULL` (tylko kurs ręczny).
- Walidacja: kod waluty w `pay_terms`, `trip_expenses` musi być aktywny.

## 9. Przypadki referencyjne (testy)

| Nr | Przypadek | Oczekiwanie |
|---|---|---|
| C-01 | 100 h × 22 EUR, kurs 4,2500 | 2 200,00 EUR; 9 350,00 PLN |
| C-02 | 8 000 PLN/mies., brak stawki pracodawcy, wymiar 168 h, projekty 100 h + 60 h | 4 761,90 + 2 857,14 PLN; nieprzypisane 380,96 PLN (z korektą groszową); suma 8 000,00 |
| C-02b | 8 000 PLN/mies., stawka pracodawcy 55,00 PLN/h, projekty 100 h + 60 h | 5 500,00 + 3 300,00 PLN; różnica do pensji −800,00 PLN pokazana osobno |
| C-03 | zmiana stawki 15.11 z 100 na 110 PLN/h | godziny 1–14.11 po 100, 15–30.11 po 110 |
| C-04 | koszty za styczeń 2027 (31.01.2027 to niedziela) | tabela A z piątku 29.01.2027 |
| C-05 | koszt zamrożony, nowy kurs pobrany później | koszt bez zmian |
| C-06 | wydatek 2026-11-02 (poniedziałek; 1.11 niedziela i święto) | tabela z piątku 30.10.2026 |
| C-07 | brak kursu (awaria NBP) | koszt `provisional` z flagą „brak kursu”, blokada okresu niemożliwa |

