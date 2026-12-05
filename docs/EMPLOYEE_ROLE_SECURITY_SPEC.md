# Specyfikacja bezpieczeństwa roli Employee (D-03)

Status: **specyfikacja** (przegląd etapu 1). Wdrożenie: etap 4 (E4-xx, system użytkowników).
Stan obecny: rola `viewer` (podgląd) **widzi koszty** w edytorze projektu, w API i w XLSX – to znany
problem do etapu 4. Od etapu 1 nie może jedynie ujawnić struktury kosztów w PDF oferty (E1-06).

## 1. Zasada

Employee ma wgląd w projekty bez danych kosztowych. Ochrona działa **po stronie serwera**: odpowiedź
API dla Employee jest budowana z osobnego schematu z listą dozwolonych pól (allowlist). Ukrycie
elementów interfejsu jest tylko wygodą – nie jest zabezpieczeniem. Domyślnie: odmowa. Nowy endpoint
bez przypisanych uprawnień jest niedostępny dla Employee, a test wyliczający trasy to wykrywa.

## 2. Dane zakazane dla Employee

| Kategoria | Przykładowe pola w obecnym API |
|---|---|
| Ceny zakupu i cenniki | `purchase_price`, `list_price`, `sell_price` materiału, `current_prices`, `prices`, `discount_pct` dostawcy |
| Koszty | `unit_cost`, `cost`, `costs` (M/R/S/T/D), `direct_cost`, `cost_total`, `total_cost`, `lines[]`, `explanation` |
| Stawki | `hourly_rate`, stawka w składnikach robocizny |
| Narzuty i marże | `surcharges`, `default_surcharges`, presety narzutów, `margin`, `margin_pct`, `total_margin`, `estimated_margin` |
| Rentowność | każdy wskaźnik pochodny od kosztu (marża, zysk, rentowność, porównanie koszt/cena) |

Dozwolone (do potwierdzenia przez Karola): dane projektu i klienta, sekcje i pozycje z ilościami,
jednostkami, opisem i lokalizacją, ceny sprzedaży widoczne w ofercie (cena jedn., wartość, netto,
VAT, brutto), roboczogodziny i czas realizacji.

## 3. Macierz endpointów (stan na 2026-12-05, 36 tras GET)

Inwentaryzacja wykonana automatycznie: każdy GET wywołany na danych demo, odpowiedź przeszukana pod
kątem pól z §2.

| Endpoint | Zawiera dane zakazane | Employee (cel) |
|---|---|---|
| `GET /api/projects` | `total_margin` | lista bez `total_cost`, `total_margin` |
| `GET /api/projects/{id}` | koszty, linie, narzuty, marże, stawki | osobny schemat: pozycje z ceną sprzedaży, bez `calculation.costs/lines/surcharges/margin` |
| `GET /api/projects/{id}/variants` | koszty i marże wariantów | tylko netto/brutto wariantów |
| `GET /api/projects/{id}/compare` | koszty i marże wersji | 403 |
| `GET /api/projects/{id}/history` | szczegóły zmian (mogą zawierać ceny) | 403 albo wpisy bez wartości kosztowych |
| `GET /api/versions/{id}` | pełny zapis z kosztami | 403 |
| `GET /api/projects/{id}/export/xlsx` | arkusz kosztów, narzutów, marży | 403 (osobny „XLSX dla klienta” tylko jeśli Karol zechce) |
| `GET /api/offers`, `GET /api/offers/{id}/pdf` | PDF z `reveal_breakdown` | tylko PDF bez rozbicia kosztów (już egzekwowane od E1-06) |
| `GET /api/materials`, `/materials/{id}` | ceny zakupu/sprzedaży, cenniki | katalog bez cen |
| `GET /api/materials/export/{fmt}` | ceny | 403 |
| `GET /api/labor-trades` | `hourly_rate` | bez stawek albo 403 |
| `GET /api/suppliers` | `discount_pct` | bez rabatów albo 403 |
| `GET /api/assemblies/{id}/preview` | koszty, marża | 403 |
| `GET /api/surcharge-presets`, `GET /api/settings/company` | narzuty domyślne | 403 / bez `default_surcharges` |
| `GET /api/dashboard` | `estimated_margin` | bez marż i przychodu szacowanego z marżą |
| `GET /api/admin/backup`, `/admin/audit` | wszystko | tylko administrator (już teraz) |
| Pozostałe (słowniki, klienci, szablony, normy, statusy, `me`, `health`) | brak | dostęp do odczytu |

Wszystkie operacje zapisu (POST/PUT/PATCH/DELETE): Employee 403 (rola tylko do odczytu). Odpowiedzi
operacji zapisu też zawierają koszty, więc blokada zapisu jest częścią ochrony.

## 4. Wymagania wdrożeniowe (etap 4)

1. Role `owner`, `admin`, `estimator`, `employee` w członkostwie użytkownika w firmie (multi-tenancy, etap 3).
2. Jedno miejsce decyzji: zależność `require(permission)` i tabela uprawnień `perm → role`.
3. Serializacja zależna od roli: `ProjectEmployeeOut`, `MaterialPublicOut` itd. (allowlist). Zakaz
   zwracania modeli ORM przez `to_dict` dla Employee.
4. PDF: Employee tylko wersja bez rozbicia; XLSX kosztorysu i eksport cennika: 403.
5. Wersje i historia: 403 lub wersja oczyszczona (zapisany JSON wersji zawiera koszty).
6. Frontend ukrywa zakładki kosztów, ale testy bezpieczeństwa sprawdzają API, nie UI.

## 5. Testy akceptacyjne (warunek zamknięcia zadania w etapie 4)

- **Test wycieku:** dla każdej trasy GET (lista tras pobierana z aplikacji) odpowiedź dla Employee
  nie zawiera żadnego pola z §2 (przeszukanie rekurencyjne JSON). Nowa trasa bez wpisu w macierzy = błąd testu.
- **Pliki:** PDF dla Employee nie zawiera słów „Materiały/Robocizna/Narzut/Marża” w części cenowej;
  XLSX i eksport cennika zwracają 403.
- **Zapis:** każda trasa POST/PUT/PATCH/DELETE zwraca 403 dla Employee.
- **Parametry:** `reveal_breakdown=true`, `version_id`, `include_variants` nie obchodzą ograniczeń.
- **Regresja:** Owner/Admin/Estimator widzą to samo co dziś (testy złote i API bez zmian).
