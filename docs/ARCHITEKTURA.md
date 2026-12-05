# Wyceny Elektryczne – analiza i architektura (etap 1)

## 1. Najtrudniejsze elementy

1. **Silnik kalkulacji bez podwójnego liczenia.** Narzuty z wybieralną podstawą (M, R, S, T, D, inne narzuty), rabaty, ryczałt, ceny stałe, zaokrąglenia. Rozwiązanie: jeden czysty moduł Pythona (`backend/app/engine`), na typie `Decimal`, bez dostępu do bazy i bez UI.
2. **Niezmienność historii.** Zmiana ceny materiału lub zestawu w bibliotece nie może zmienić istniejącej wyceny. Rozwiązanie: każda pozycja wyceny ma własne składniki (`ItemComponent`) ze skopiowaną ceną, dostawcą, stawką i normą z chwili dodania. Wersja projektu to pełny snapshot JSON.
3. **Robocizna.** Norma × poziom trudności × warunki (każdy czynnik liczony raz) ÷ wydajność ekipy, do tego czas trwania i liczba osób.
4. **Dwa rynki (PL/DE).** Osobne waluty, stawki, ceny i język oferty. Nic nie jest przenoszone automatycznie między rynkami.
5. **Oferta dla klienta.** Koszty wewnętrzne, stawki i marża są ukryte domyślnie i pojawiają się tylko po świadomym zaznaczeniu.

## 2. Architektura

```
frontend (React + TS + Mantine)  ──/api──►  FastAPI (routery)
                                              │
                                   services/ (estimate, catalog, versions)
                                              │
                         engine/ (czysta logika)     exports/ (PDF, XLSX)
                                              │
                                SQLAlchemy 2 + Alembic ─► PostgreSQL
```

- Jedna ścieżka obliczeń: `project_to_dict` → `dict_to_engine_input` → `calculate_estimate` → `result_to_json`. Korzystają z niej API, PDF, XLSX, wersje, porównanie wersji i dashboard. Logika nie jest powielona we frontendzie, który tylko wyświetla wynik z API.
- Autoryzacja: JWT, bcrypt, role `admin` / `estimator` / `viewer`.
- Dziennik zdarzeń (`AuditLog`) zapisuje zmiany, w tym dane usuniętych pozycji.
- Architektura gotowa na AI: silnik przyjmuje strukturę danych (dict/JSON), więc moduł AI może w przyszłości generować propozycje pozycji, które użytkownik zatwierdza. **Moduł AI nie jest zaimplementowany.**

## 3. Struktura bazy (główne tabele)

| Obszar | Tabele |
|---|---|
| Użytkownicy, ustawienia | `users`, `company_settings` (logo, kolory, podpis, domyślne warunki), `markets` |
| Kontrahenci | `clients`, `suppliers`, `manufacturers` |
| Materiały | `material_categories`, `materials`, `material_prices` (historia cen, tylko dopisywanie; dostawca, waluta, cena katalogowa, rabat, data) |
| Robocizna | `labor_trades` (stawka per rynek), `labor_norms` (czasy na poziomy), `difficulty_factors` |
| Zestawy | `assemblies` + materiały, robocizna, sprzęt; numer wersji zestawu |
| Projekty | `projects` (ustawienia JSON: narzuty, VAT, metoda, ekipa; zapamiętane sumy; `deleted_at`; `variant_group`), `project_sections`, `estimate_items` (formuła ilości, piętro/pomieszczenie/etap), `item_components` (snapshot) |
| Historia | `project_versions` (snapshot JSON + sumy), `offers` (powiązana z zamrożoną wersją), `audit_log` |
| Szablony | `project_templates` (sekcje + zestawy z ilościami) |

## 4. Struktura UI

Panel główny · Projekty i wyceny (lista, kreator, edytor z zakładkami: Kosztorys, Narzuty i ustawienia, Kalkulatory, Oferta, Dane, Historia, Wersje, Warianty) · Materiały · Zestawy montażowe · Robocizna i stawki · Dostawcy · Klienci · Szablony projektów · Ustawienia (firma, rynki, czynniki, użytkownicy, kopia zapasowa, dziennik).

## 5. Kolejność wdrożenia

1. Silnik i testy jednostkowe.
2. Model danych, migracje, dane bazowe i demo.
3. API: biblioteki, projekty, pozycje, wersje.
4. Oferty PDF i eksport XLSX.
5. Frontend.
6. Testy end-to-end API i ręczna weryfikacja projektu demo.
7. Kolejne etapy (sekcja „Co zostało” w README).

## 6. Ryzyka

- **Ceny i normy demo** mogą zostać wzięte za rzeczywiste. Dlatego są wyraźnie oznaczone („DEMO – ceny fikcyjne”, odznaka „przykładowy”), a baza bez `--demo` ma stawki 0 i brak cen.
- **Zgodność z KNR / GAEB / Datanorm** nie jest deklarowana. Wymaga licencjonowanych danych i specyfikacji formatów.
- **Kalkulator rozdzielnicy** jest pomocą przy doborze obudowy. Nie zastępuje projektu elektrycznego.
- **Kursy walut**: brak automatycznego przeliczania. To świadoma decyzja, żeby nie mieszać rynków.

## 7. Uproszczenia i założenia (MVP)

- Cena materiału: tylko ceny w walucie projektu, najpierw preferowany dostawca, w przeciwnym razie najniższa bieżąca cena. Odświeżenie cen to osobna akcja, która najpierw tworzy wersję.
- Przedmiar: ręczny lub z formuł ilości (`2*3,5+4`). Odczyt rysunków PDF i liczenie symboli nie są zrobione.
- Rozliczenie powykonawcze (rzeczywiste godziny) nie jest zrobione.
- Kopia zapasowa: eksport JSON z panelu (bez haseł) oraz `pg_dump` dla pełnej bazy.
- Jedna firma na instalację (brak multi-tenant).
