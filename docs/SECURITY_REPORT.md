# SECURITY_REPORT – stan bezpieczeństwa

Data: 2026-12-05. Wersja: MVP 0.1.0. Podstawa: przegląd kodu i testy na żywej instancji (TESTING_REPORT.md §3). Identyfikatory jak w MASTER_AUDIT.md.

## 1. Mechanizmy, które istnieją

| Obszar | Implementacja | Ocena |
|---|---|---|
| Hasła | bcrypt z solą (`auth.py`), minimum 8 znaków | dobre |
| Sesja | JWT HS256, ważność 12 h (`TOKEN_HOURS`), sprawdzanie aktywności konta przy każdym żądaniu | podstawowe |
| Role | `admin`, `estimator`, `viewer` przez zależności FastAPI | podstawowe, zbyt zgrubne |
| Dziennik | `audit_log`: logowania, zmiany, usunięcia (z danymi usuniętych pozycji) | dobre |
| SQL injection | wyłącznie ORM / parametryzowane zapytania SQLAlchemy | brak podatności znalezionych |
| Wyrażenia ilości | własny parser AST (tylko liczby i + − × ÷), bez `eval` | dobre |
| XSS | React escapuje dane, brak `dangerouslySetInnerHTML`; PDF escapuje tekst (`xml.sax.saxutils.escape`) | dobre |
| Upload logo | tylko PNG/JPG, maks. 2 MB | dobre |
| CORS | lista z `CORS_ORIGINS`, domyślnie `localhost:5173` | poprawne |
| Błędy | ogólny komunikat 500 bez szczegółów, szczegóły w logu | dobre |
| Sieć (instalacja lokalna) | `start.bat` nasłuchuje na 127.0.0.1 | ogranicza ryzyko |

## 2. Podatności i braki

| ID | Klasa | Opis | Status |
|---|---|---|---|
| C-01 | CRITICAL | Brak izolacji danych firm – przy wielu firmach w jednej instancji każdy użytkownik widzi wszystko | otwarte (E3) |
| H-04 | HIGH | Stały `SECRET_KEY` w `start.bat` (podrabianie tokenu admina), jawne hasło `Admin12345` bez wymuszenia zmiany | otwarte (E1-05) |
| H-02 | HIGH | Viewer pobiera ofertę z ujawnionymi kosztami (`reveal_breakdown=true`) – potwierdzone | otwarte (E1-06) |
| M-14 | MEDIUM | Brak limitu prób logowania (30 prób bez blokady), brak unieważniania tokenów po zmianie hasła, token w `localStorage` (dostępny dla skryptów przy ewentualnym XSS) | otwarte (E4-01, E4-03, E7-02) |
| M-11 | MEDIUM | Viewer widzi listę użytkowników z e-mailami; estimator zmienia stawki i współczynniki całej firmy | otwarte (E4-05) |
| M-06 | MEDIUM | Wstrzykiwanie formuł w eksportach XLSX/CSV – potwierdzone | otwarte (E1-13) |
| M-15 | MEDIUM | Brak logów bezpieczeństwa poza dziennikiem aplikacji, brak alertów | otwarte (E6-04) |
| – | MEDIUM | Brak nagłówków bezpieczeństwa (CSP, HSTS, X-Frame-Options), `/docs` i `/openapi.json` publiczne | otwarte (E7-03) |
| – | MEDIUM | Brak HTTPS w konfiguracji (wymagany przy wystawieniu poza localhost) | otwarte (E6-02) |
| – | MEDIUM | RODO: brak funkcji eksportu/usunięcia danych klienta, brak retencji dziennika, kopia JSON zawiera dane osobowe klientów bez szyfrowania | otwarte (E7-04) |
| M-19 | MEDIUM | Import bez limitu rozmiaru pliku (możliwe zużycie pamięci) | otwarte (etap 9) |
| L-03 | LOW | Logo dostępne bez logowania | do decyzji |
| L-07 | LOW | Brak skanowania podatności zależności w CI (`pip-audit`, `npm audit`) | otwarte (E1-09) |
| M-20 | MEDIUM | `react-router-dom` 6.30 z podatnościami (npm audit: 1 high, 1 moderate); brak SSR i przekierowań z danych użytkownika ogranicza ryzyko | otwarte (E1-16) |

## 3. Ocena ryzyka w obecnym użyciu

Dla instalacji jednostanowiskowej na komputerze Karola (127.0.0.1, jeden użytkownik) ryzyko jest **niskie**, a najważniejsze zagrożenie to utrata danych (C-02), nie atak. Wystawienie aplikacji w sieci lub w internecie bez zadań E1-05, E1-06, E4-01, E7-03 i E6-02 jest **niezalecane**. Plan docelowy: SECURITY_PLAN.md.

## 4. Rekomendowana kolejność

1. E1-05 (klucz i hasło), E1-06 (oferta), E1-13 (formuły), E1-16 (React Router) – etap 1.
2. E3 (izolacja firm), E4 (sesje, limity, role) – przed udostępnieniem innym firmom.
3. E6-02 (HTTPS), E7-03 (nagłówki), E7-04 (RODO) – przed pilotażem.
4. E7-06 (skan i test penetracyjny) – przed komercjalizacją.
