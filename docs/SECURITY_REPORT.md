# SECURITY_REPORT – stan bezpieczeństwa

Data: 2026-12-05 (przegląd końcowy etapu 1, gałąź `etap-1`). Identyfikatory jak w MASTER_AUDIT.md.
Poprzednia wersja (MVP 0.1.0) – historia w Git.

## 1. Mechanizmy, które istnieją

| Obszar | Implementacja | Ocena |
|---|---|---|
| Hasła | bcrypt z solą; min. 10 znaków, nie tylko litery/cyfry, zakaz znanych haseł (`Admin12345`) | dobre |
| Pierwsze uruchomienie | losowe hasło startowe (16 znaków), tylko w oknie `start.bat` i w pliku poza repo (nie w logu), plik usuwany po zmianie; wymuszona zmiana hasła egzekwowana przez serwer (403 dla innych operacji); logowanie znanym hasłem domyślnym też wymusza zmianę; brak uniwersalnego hasła; w produkcji `seed` wymaga generowanego hasła i prawdziwego adresu | dobre |
| Sesja | JWT HS256, 12 h; `token_version` – zmiana/reset hasła, dezaktywacja i zmiana roli unieważniają wcześniejsze tokeny; po zmianie hasła nowy token | poprawione; docelowo sesje po stronie serwera + cookie HttpOnly (E4) |
| Sekrety | `SECRET_KEY` losowy w `backend/.env` (poza repo), walidacja: min. 32 znaki, odrzucenie znanych kluczy, wymagany w produkcji; brak sekretów w historii Git (skan 2026-12-05) | dobre |
| Konfiguracja | `app/config.py` – walidacja przy starcie, produkcja wymaga PostgreSQL, CORS bez `*` | dobre |
| Role | `admin`, `estimator`, `viewer`; rozbicie kosztów w PDF tylko dla edytorów (E1-06) | podstawowe – Employee bez kosztów w etapie 4 (EMPLOYEE_ROLE_SECURITY_SPEC.md) |
| Rynki | DE/EUR blokowane na wejściu API flagą `ENABLED_MARKETS` | dobre |
| Walidacja danych | wspólne zakresy (`app/limits.py`), wyrażenia ilości z limitem długości/zakresu/zagnieżdżenia | dobre |
| Eksporty | XLSX bez formuł, CSV z neutralizacją (M-06) | dobre |
| Dziennik | `audit_log`: logowania, zmiany hasła, wymuszenia zmiany, oferty z liczbą braków cen | dobre |
| SQL injection / XSS | ORM z parametrami; React escapuje, PDF escapuje tekst | brak znalezionych |
| Zależności | `pip-audit` i `npm audit` w CI (blokujące); stan: 0 podatności | dobre |
| Kopie | kopia z SHA-256 i weryfikacją, ćwiczenie odtworzenia wykonane (BACKUP_AND_RECOVERY §2) | dobre (lokalnie) |
| Sieć (lokalnie) | nasłuch tylko na 127.0.0.1 | ogranicza ryzyko |

## 2. Podatności i braki

| ID | Klasa | Opis | Status |
|---|---|---|---|
| C-01 | CRITICAL | Brak izolacji danych firm | otwarte (etap 3) |
| H-04 | HIGH | Stały `SECRET_KEY` i `Admin12345` w `start.bat` | **naprawione** (E1-05, przegląd) |
| H-02 | HIGH | Viewer pobiera ofertę z ujawnionymi kosztami | **naprawione** (E1-06) |
| – | HIGH | Viewer widzi koszty w edytorze, API i XLSX | otwarte – specyfikacja gotowa, wdrożenie etap 4 (D-03) |
| M-14 | MEDIUM | Brak limitu prób logowania; token w `localStorage` | częściowo: unieważnianie tokenów **naprawione**; limit prób i cookie HttpOnly – etap 4/7 |
| M-11 | MEDIUM | Viewer widzi listę użytkowników; estimator zmienia stawki firmy | otwarte (etap 4) |
| M-06 | MEDIUM | Formuły w eksportach | **naprawione** (E1-13) |
| M-20 | MEDIUM | `react-router-dom` z podatnościami | **naprawione** (7.18.7, E1-16) |
| L-07 | LOW | Brak skanu zależności w CI | **naprawione** (E1-09) |
| – | MEDIUM | Ochrona gałęzi `main` niedostępna na darmowym planie GitHub dla repo prywatnego | otwarte – rekomendacja w DEPLOYMENT_GUIDE §4 (GitHub Pro) |
| M-15 | MEDIUM | Brak logów bezpieczeństwa i alertów | otwarte (E6-04) |
| – | MEDIUM | Brak nagłówków bezpieczeństwa, `/docs` publiczne | **naprawione** (E7-03, 7a: CSP, frame-ancestors, nosniff i in.; `/docs` wyłączone w produkcji) |
| – | MEDIUM | Brak HTTPS (wymagany poza localhost) | otwarte (E6-02) |
| – | MEDIUM | RODO: eksport/usunięcie danych klienta, retencja dziennika; eksport JSON z danymi klientów bez szyfrowania | **naprawione** w 7a (E7-04: eksport i anonimizacja klienta, eksport i usunięcie firmy, retencja); eksport pobiera tylko Właściciel/Administrator, przez HTTPS |
| M-19 | MEDIUM | Import bez limitu rozmiaru pliku | **naprawione** (E7-02: 10 MB, 20 000 wierszy, kontrola XLSX przed rozpakowaniem, defusedxml) |
| L-03 | LOW | Logo dostępne bez logowania | do decyzji |
| C-7a-1 | **CRITICAL** | Serwowanie frontendu wydawało dowolny plik serwera (`/..%2f..%2fetc/passwd`, w kontenerze także zmienne środowiskowe z kluczami) – od 0.1.0, także instalacja Windows | **naprawione** w 7a (E7-01), test regresji + sprawdzenie w teście wdrożenia; produkcja nie była uruchomiona |
| H-7a-2 | HIGH | Hasło > 72 bajtów → błąd 500 (bcrypt 5), wcześniejsze wersje bcrypt obcinały hasło | **naprawione** w 7a (bcrypt(SHA-256), 12–256 znaków) |
| M-7a-3 | MEDIUM | Lista popularnych haseł tylko 54 pozycje | **naprawione** w 7a (> 10 000 + słowa kontekstowe) |
| M-7a-4 | MEDIUM | Brak MFA dla kont z pełnymi uprawnieniami (ASVS 5.0 6.3.3) | **naprawione** w 7a (TOTP obowiązkowe Owner/Admin) |
| L-7a-5 | LOW | Logo przyjmowane po nagłówku typu, bez sprawdzenia treści | **naprawione** w 7a |
| – | LOW | Pozostałe częściowe wymagania ASVS (audit_log modyfikowalny przez rolę aplikacji, brak bazy wycieków haseł, SBOM, logi poza serwerem) | otwarte – SECURITY_ASVS.md §1, plan 7b |

## 3. Ocena ryzyka w obecnym użyciu

Instalacja jednostanowiskowa (127.0.0.1): ryzyko **niskie**; utrata danych ograniczona kopiami przy
każdym starcie (kopie na tym samym dysku – zalecana kopia poza komputerem). Wystawienie w sieci lub
internecie nadal **niezalecane** przed etapami 3, 4, 6 i 7.

## 4. Rekomendowana kolejność

1. Akceptacja etapu 1 (test `start.bat` u Karola), GitHub Pro + ochrona `main`.
2. Etap 3 (izolacja firm) i 4 (sesje po stronie serwera, limity logowania, rola Employee wg specyfikacji).
3. E6-02 (HTTPS), E7-03 (nagłówki), E7-04 (RODO) – przed pilotażem.
4. E7-06 (skan i test penetracyjny) – przed komercjalizacją.
