# SECURITY_PLAN – plan bezpieczeństwa i RODO

Stan: plan z 2026-12-05, **zaktualizowany po etapie 7a (2026-12-06)**. Obecny stan zabezpieczeń i podatności: SECURITY_REPORT.md; pełna ocena wymagań: **SECURITY_ASVS.md**. Punkt odniesienia: **OWASP ASVS 5.0** (od etapu 7, decyzja J-1; wcześniej 4.0), poziom 2 (aplikacja biznesowa z danymi osobowymi). Zasada: techniczne zabezpieczenia wspierają obowiązki RODO, ale **nie oznaczają pełnej zgodności prawnej** – ta wymaga dokumentów i procedur przygotowanych z prawnikiem.

## 1. Model zagrożeń (skrót)

| Zagrożenie | Skutek | Główne zabezpieczenia |
|---|---|---|
| Użytkownik firmy A odczytuje lub zmienia dane firmy B | wyciek danych klientów i cen, utrata zaufania | kontekst firmy z sesji, filtr w repozytoriach, RLS, testy izolacji każdej trasy |
| Przejęcie konta (zgadywanie hasła, wyciek) | dostęp do danych firmy | limit prób, polityka haseł, sesje unieważniane, powiadomienie o logowaniu (później MFA) |
| Eskalacja uprawnień w firmie | zmiana stawek, usunięcie danych | macierz ról w backendzie, testy dla każdej roli i trasy |
| Kradzież sesji (XSS) | przejęcie sesji | cookie `HttpOnly`, CSP, escapowanie w React i PDF |
| CSRF | wykonanie akcji w imieniu użytkownika | `SameSite=Lax` + token CSRF |
| Złośliwe pliki (import, logo) | DoS, wykonanie kodu, formuły w Excelu | limity rozmiaru, walidacja typu po zawartości, przetwarzanie w pamięci bez zapisu na dysk publiczny, neutralizacja formuł |
| Utrata danych | przestój, utrata projektów | kopie z WAL, kopia poza dostawcą, ćwiczenia odtworzenia |
| Wyciek przez logi / monitoring | dane osobowe poza kontrolą | filtrowanie danych osobowych, retencja |
| Błędna konfiguracja produkcji | publiczne `/docs`, słabe sekrety | walidacja konfiguracji przy starcie, checklista wdrożenia |

## 2. Wymagania i zadania (mapa ASVS → etap)

| Obszar (ASVS) | Wymaganie | Etap | Test |
|---|---|---|---|
| V2 Uwierzytelnianie | hasła ≥ 12 znaków lub sprawdzenie na liście wycieków, bcrypt, limit prób (5/min konto, 20/min IP), reset hasła tokenem jednorazowym ważnym 1 h, brak ujawniania istnienia konta | 4 | testy API |
| V3 Sesje | sesje serwerowe, cookie `HttpOnly; Secure; SameSite=Lax`, wygasanie po bezczynności, unieważnianie po wylogowaniu, zmianie hasła i odebraniu członkostwa | 4 | testy API |
| V4 Kontrola dostępu | aktywna firma z sesji, członkostwo sprawdzane przy każdym żądaniu, role per firma, 404 dla cudzych zasobów, RLS + rola bazy bez `BYPASSRLS` | 3–4 | generowane testy izolacji i uprawnień dla wszystkich tras |
| V5 Walidacja | Pydantic z zakresami dla wszystkich pól liczbowych, długości tekstów zgodne z kolumnami, neutralizacja formuł w XLSX/CSV, escapowanie w PDF (jest) | 1, 7 | testy API, test eksportu |
| V7 Logowanie | dziennik zdarzeń bezpieczeństwa (logowanie, błędne logowania, zmiany ról, eksporty, pobrania dokumentów) z `tenant_id`, IP, user agent; bez haseł i tokenów | 3, 6 | test dziennika |
| V8 Ochrona danych | szyfrowanie w tranzycie (HTTPS), szyfrowanie dysków i kopii u dostawcy, minimalizacja danych w raportach błędów | 6 | przegląd konfiguracji |
| V9 Komunikacja | TLS 1.2+, HSTS | 6 | skan TLS |
| V10 Kod złośliwy / zależności | `pip-audit`, `npm audit` w CI, aktualizacja React Router (M-20) | 1 | CI |
| V12 Pliki | limit rozmiaru (logo 2 MB – jest, import np. 20 MB), weryfikacja typu po zawartości, pliki w prywatnym S3, pobieranie przez backend z kontrolą firmy | 5 | testy API |
| V13 API | wersjonowanie `/api/v1` przy pierwszej zmianie łamiącej, ograniczenie rozmiaru żądań, `/docs` wyłączone lub za logowaniem na produkcji | 6–7 | test konfiguracji |
| V14 Konfiguracja | sekrety tylko w zmiennych środowiskowych/menedżerze sekretów, odmowa startu bez silnego `SECRET_KEY`, nagłówki CSP, `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors 'none'` | 1, 6 | test startu, skan nagłówków |

## 3. RODO – rozwiązania techniczne

| Obowiązek | Rozwiązanie techniczne | Etap |
|---|---|---|
| Rola stron | firma (klient SaaS) jest administratorem danych swoich klientów, operator SaaS – podmiotem przetwarzającym; potrzebna umowa powierzenia (prawnik) | 7–8 |
| Rejestr danych | lista pól z danymi osobowymi: `users` (e-mail, imię), `clients` (osoba kontaktowa, e-mail, telefon, adres, NIP), wersje JSON i dziennik (kopie danych klienta), PDF ofert | 7 |
| Prawo dostępu / przenoszenia | eksport danych firmy (JSON + PDF) i danych konkretnego klienta | 7 |
| Prawo do usunięcia | anonimizacja klienta w projektach, wersjach, dzienniku; usunięcie firmy z okresem karencji i usunięciem plików z S3; zasady dla kopii (wygasanie wraz z retencją kopii) | 7 |
| Retencja | konfigurowalne okresy: dziennik zdarzeń, sesje, zaproszenia, kopie (np. 35 dni) | 7 |
| Bezpieczeństwo (art. 32) | §2 tego dokumentu | 1–7 |
| Naruszenia (art. 33) | procedura incydentu: wykrycie (monitoring) → ocena → powiadomienie klientów i UODO w 72 h (decyzja administratora) → działania naprawcze; szablony powiadomień | 7 |
| Lokalizacja danych | hosting, storage, kopie, e-mail i monitoring w UE | 6 |

## 4. Procedura incydentu

Rozwinięta w etapie 7a: **docs/legal/PROCEDURA_INCYDENTU.md** (72 h, szablony powiadomień, rejestr naruszeń). Skrót:
1. Wykrycie: alert monitoringu, zgłoszenie użytkownika.
2. Ograniczenie: blokada konta / sesji, wyłączenie funkcji, rotacja sekretów.
3. Ocena: zakres danych i firm (dziennik zdarzeń z `tenant_id`).
4. Powiadomienie: firmy-klienci (jako administratorzy danych) bez zbędnej zwłoki.
5. Naprawa i analiza po incydencie, wpis do rejestru incydentów.

## 5. Testy bezpieczeństwa (nie pomijamy – zasada 9)
- automatyczne: izolacja firm (wszystkie trasy), uprawnienia (wszystkie trasy × role), limity logowania, CSRF, nagłówki, neutralizacja formuł, upload;
- skany: zależności w każdym CI; OWASP ZAP w każdym CI na stosie z testu wdrożenia (od 7a, `deploy/ci/zap.sh`); pełny skan i skan TLS na stagingu (7b);
- zewnętrzny test penetracyjny przed komercjalizacją.

## 6. Mechanizmy obrony – parametry (od etapu 7a, ASVS 6.1.1 / 2.1.3 / 7.1.1)

| Mechanizm | Wartość | Zmienna | Uwagi |
|---|---|---|---|
| Próby logowania | 5/min na konto, 20/min na IP | – | ta sama odpowiedź dla istniejącego i nieistniejącego konta |
| Próby kodu MFA | jak logowanie (klucz „mfa:”+e-mail) | – | kod TOTP jednorazowy (ten sam krok odrzucany) |
| Zapytania API | 600/min użytkownik, 120/min bez sesji, 20/min operacje ciężkie | `RATE_LIMIT_USER/ANON/HEAVY` | licznik w pamięci procesu (2 procesy uvicorn → faktycznie do 2×); przy kilku serwerach – wspólny licznik (Redis) |
| Rozmiar żądania | 25 MB | `MAX_REQUEST_MB` | 413 |
| Import cennika | 10 MB, 20 000 wierszy; XLSX ≤ 1000 plików, ≤ 200 MB po rozpakowaniu, kompresja ≤ 200× | `IMPORT_MAX_MB`, `IMPORT_MAX_ROWS` | |
| Sesja | maks. 12 h, bezczynność 120 min, sesja po haśle czeka na kod MFA 10 min | `TOKEN_HOURS`, `SESSION_IDLE_MINUTES` | dowolna liczba sesji równoległych; lista i kończenie w „Moje konto” |
| Hasło | 12–256 znaków, lista > 10 000 popularnych haseł, słowa kontekstowe, bez e-maila | – | bcrypt(SHA-256), koszt 12 |
| MFA | obowiązkowe Owner/Admin (zawsze w produkcji), opcjonalnie cała firma | `MFA_ENFORCE` (tylko poza produkcją) | 10 kodów zapasowych (bcrypt) |
| Retencja | sesje 30 dni, próby logowania 1 dzień, dziennik 24 mies., oferty zanonimizowanych klientów po `offer_retention_years` (domyślnie 6) | `RETENTION_INTERVAL` (ops) | kosz bez automatycznego czyszczenia |
| Usunięcie firmy | 30 dni karencji, potem `python -m app.tenants purge-due` | – | kontrolowane obejście niezmienności tylko rolą właściciela schematu |
