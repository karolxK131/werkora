# Plan etapu 7 – bezpieczeństwo i RODO

Stan: **zaakceptowany 2026-12-06 09:35 z J-1…J-7; 7a wykonana (raport cząstkowy w IMPLEMENTATION_STATUS), 7b czeka na staging (6b) i prawnika.** Pierwotnie: do akceptacji (2026-12-06). Wersja bazowa: 0.8.0 (`main`, etap 6a scalony; 6b odłożony do czasu
kont i domeny). Gałąź: `etap-7`. Zasada jak dotąd: bez kodu przed akceptacją planu, raport po każdej
części, scalenie do `main` tylko po Twojej pisemnej akceptacji i zielonym CI.

Uwaga: rozwiązania techniczne wspierają obowiązki z RODO, ale **nie zastępują prawnika**. Dokumenty z E7-05
to projekty do przeglądu przez prawnika, nie gotowe umowy.

## 1. Cel

Aplikacja spełnia OWASP ASVS 5.0 na poziomie 2 (aplikacja biznesowa z danymi osobowymi) bez otwartych
błędów CRITICAL/HIGH. Firma (klient SaaS) może zrealizować prawa swoich klientów z RODO: wydać ich dane,
zanonimizować je i usunąć, a także wyeksportować i usunąć własne konto firmy. Dane mają określone okresy
przechowywania. Jest procedura incydentu i projekty dokumentów dla prawnika.

Poza zakresem: rejestracja i e-maile (4b), serwer i staging (6b), płatności (etap 8), certyfikacje (ISO 27001).

## 2. Stan wyjściowy (0.8.0) – sprawdzony w kodzie

| Obszar | Dziś | Brak |
|---|---|---|
| Izolacja firm | RLS + FORCE, rola bez `BYPASSRLS`, generowane testy izolacji wszystkich tras | – |
| Logowanie | hasła ≥ 12 znaków + lista popularnych, limit prób (5/min konto, 20/min IP), sesje serwerowe `HttpOnly` + CSRF | **drugi składnik (MFA)** – ASVS 5.0 wymaga go od poziomu 2 (wymaganie 6.3.3) |
| Limity | tylko logowanie; Caddy ogranicza żądanie do 25 MB; logo ≤ 2 MB | limit żądań całego API; **import materiałów bez limitu rozmiaru** (M-19), brak ochrony przed „bombą ZIP” w XLSX |
| Nagłówki | Caddy: HSTS, `nosniff`, `Referrer-Policy`, `X-Frame-Options` | **CSP**, `Permissions-Policy`; nagłówki w samej aplikacji (instalacja Windows bez Caddy) |
| Dokumentacja API | `/docs` i `/openapi.json` **publiczne także w produkcji** | wyłączenie w produkcji |
| Eksport XLSX/CSV | neutralizacja formuł (`exports/safe.py`) | – |
| Dziennik zdarzeń | logowanie, wylogowanie, zmiana hasła, zmiany w projektach | **IP i przeglądarka** przy zdarzeniach bezpieczeństwa; eksporty i pobrania dokumentów; okres przechowywania |
| RODO | eksport kopii firmy (JSON, `/api/admin/backup`) | eksport i anonimizacja danych **klienta**, eksport z plikami ofert, usunięcie firmy, usunięcie konta osoby, retencja |
| Niezmienność (etap 5) | wyzwalacze blokują zmianę i usunięcie wystawionych ofert, zatwierdzonych wersji i historii | **świadoma, kontrolowana ścieżka usunięcia** przy usuwaniu firmy (dziś niemożliwe nawet z SQL) |

## 3. Zadania

Podział na dwie części z raportem cząstkowym. **7a nie wymaga od Ciebie niczego** poza decyzjami z §4.
**7b wymaga stagingu z 6b** i (opcjonalnie) firmy do testu penetracyjnego.

### 7a – zabezpieczenia i funkcje RODO (bez serwera)

| ID | Zakres | Kryterium | Test |
|---|---|---|---|
| E7-01 | Przegląd ASVS 5.0 L2: tabela wszystkich wymagań L1–L2 ze statusem (spełnione / poprawione / nie dotyczy z uzasadnieniem) w `docs/SECURITY_ASVS.md`; poprawki znalezionych braków | brak otwartych CRITICAL/HIGH | test dla każdej poprawki |
| E7-07 | **MFA (TOTP)**: aplikacja w telefonie (Google Authenticator, Microsoft Authenticator, Aegis itp.), 10 kodów zapasowych, obowiązkowe dla Właściciela i Administratora, firma może wymagać od wszystkich; reset przez Właściciela lub poleceniem operatora (bez e-maila do czasu 4b) | logowanie bez drugiego składnika niemożliwe dla wymaganych ról | testy API: kod poprawny/zły/powtórzony, limit prób, kody zapasowe, wymuszenie, reset; test w przeglądarce |
| E7-02 | Limity: liczba żądań na użytkownika i IP dla całego API, osobne niższe dla ciężkich operacji (PDF, XLSX, import, eksport); import ≤ 10 MB i ≤ 20 000 wierszy, XLSX sprawdzany przed rozpakowaniem; limit rozmiaru żądania także w aplikacji | przekroczenie = 429 / 413, a nie przeciążenie | testy limitów |
| E7-03 | Nagłówki: CSP (`default-src 'self'`, `frame-ancestors 'none'`, bez skryptów inline), `Permissions-Policy`, `Cross-Origin-Opener-Policy` – w aplikacji (Windows) i w Caddy; `/docs` i `/openapi.json` wyłączone w produkcji | skan ZAP bez uwag wysokich i średnich (lub uzasadnione) | test nagłówków, skan ZAP w CI |
| E7-04a | Dziennik bezpieczeństwa: IP i przeglądarka przy logowaniu, nieudanym logowaniu, MFA, zmianie ról, eksportach i pobraniach ofert; widok „Ostatnie logowania” dla użytkownika | zdarzenia zapisane bez haseł, tokenów i kodów | test dziennika |
| E7-04b | **Dane klienta (prawa z RODO)**: eksport wszystkich danych klienta firmy (JSON + PDF ofert, ZIP); anonimizacja klienta w kartotece, projektach, wersjach roboczych i dzienniku – zgodnie z decyzją J-3 | po anonimizacji wyszukiwanie po nazwisku, e-mailu, telefonie, NIP nic nie zwraca (poza dokumentami zatrzymanymi z J-3) | testy API na wszystkich tabelach z danymi klienta |
| E7-04c | **Firma**: pełny eksport (JSON + wszystkie pliki); wniosek Właściciela o usunięcie → okres karencji (J-4) → usunięcie poleceniem operatora: wszystkie dane firmy w bazie i pliki w magazynie, z kontrolowanym obejściem wyzwalaczy niezmienności (tylko rola właściciela schematu, wpis w dzienniku operatora bez danych osobowych); użytkownicy należący do innych firm zostają | po usunięciu w bazie i magazynie nie ma śladu firmy; inne firmy nietknięte | test na PostgreSQL+RLS+S3 i SQLite |
| E7-04d | **Konto osoby**: usunięcie konta = anonimizacja e-maila i imienia, autorstwo zmian zostaje jako „Usunięty użytkownik #N”; Właściciel musi najpierw przekazać firmę | brak danych osobowych po usunięciu, historia spójna | testy API |
| E7-04e | **Retencja** (J-5): codzienne zadanie w kontenerze `ops` (i polecenie dla Windows) usuwa wygasłe sesje, stare próby logowania, zdarzenia dziennika po okresie, dokumenty zatrzymane po upływie okresu z J-3 | zadanie działa, ma tryb próbny | testy |
| E7-05 | Dokumenty dla prawnika: rejestr kategorii czynności przetwarzania (art. 30 ust. 2 – Ty jako podmiot przetwarzający dane klientów firm), lista podprzetwarzających (OVH, Hetzner, Sentry, GitHub, w 4b EmailLabs), projekt umowy powierzenia, procedura incydentu (72 h) z szablonami powiadomień, opis środków bezpieczeństwa (art. 32) | dokumenty gotowe do przeglądu | przegląd |
| E7-06a | Skan DAST w CI: OWASP ZAP (baseline + skan API z logowaniem) na środowisku z joba `deploy-e2e` | brak uwag wysokich; średnie poprawione lub opisane | CI |

### 7b – po 6b (staging)

| ID | Zakres | Kryterium |
|---|---|---|
| E7-06b | Pełny skan ZAP na stagingu (z HTTPS), skan TLS | brak uwag wysokich |
| E7-06c | Zewnętrzny test penetracyjny przed udostępnieniem aplikacji obcym firmom (zlecasz Ty – przygotuję zakres i środowisko) | raport bez CRITICAL/HIGH lub poprawki |
| E7-05b | Dokumenty po przeglądzie prawnika: regulamin, polityka prywatności, umowa powierzenia w aplikacji (akceptacja przy zakładaniu firmy) | wersje zatwierdzone przez prawnika |

Nakład: 7a ok. 9–12 osobodni (roadmapa: 7–9 + MFA), 7b ok. 2 + czas zewnętrzny.

## 4. Decyzje do potwierdzenia

| ID | Pytanie | Rekomendacja |
|---|---|---|
| J-1 | Standard odniesienia | **OWASP ASVS 5.0, poziom 2** (wydany w maju 2025; SECURITY_PLAN zakładał 4.0 – aktualizuję) |
| J-2 | MFA | **TOTP obowiązkowe dla Właściciela i Administratora, dostępne dla wszystkich, firma może wymagać od wszystkich**; kody zapasowe. Klucze sprzętowe/passkeys – później. Odstępstwo dla Kosztorysanta i Pracownika opisane w SECURITY_ASVS.md (ASVS dopuszcza je z uzasadnieniem) |
| J-3 | Anonimizacja klienta a wystawione oferty | **Kartoteka, projekty, wersje robocze i dziennik – anonimizowane od razu. Wystawione oferty (PDF) i zatwierdzone wersje – zatrzymane z oznaczeniem „przetwarzanie ograniczone” do końca okresu przechowywania (domyślnie 6 lat, ustawiane przez firmę), potem usuwane automatycznie.** Podstawa: dochodzenie i obrona roszczeń (art. 17 ust. 3 lit. e) – **do potwierdzenia przez prawnika**. Alternatywa: usuwać oferty od razu (wymaga obejścia niezmienności dla jednej firmy) |
| J-4 | Usunięcie firmy | **30 dni karencji** (dostęp zablokowany, Właściciel może cofnąć), potem usunięcie poleceniem operatora. Kopie bazy wygasają same po okresie retencji kopii (14 dni, I-2) – informacja w regulaminie |
| J-5 | Okresy przechowywania | sesje wygasłe – 30 dni; próby logowania – 1 dzień (jak dziś); dziennik zdarzeń – **24 miesiące**; kosz projektów – **bez automatycznego usuwania** (zasada „nie usuwamy danych bez zgody”; firma opróżnia kosz sama) |
| J-6 | Limit żądań | **w pamięci procesu aplikacji** (jeden serwer w pilotażu, bez dodatkowej usługi): 600 żądań/min na użytkownika, 120/min na IP bez logowania, 20/min na ciężkie operacje. Redis – gdy będzie więcej serwerów |
| J-7 | `/docs` w produkcji | **wyłączone** (dokumentacja API zostaje w repozytorium: API_DOCUMENTATION.md) |

## 5. Czego potrzebuję od Ciebie

- Do 7a: tylko decyzje J-1…J-7.
- Do 7b: staging z 6b; kontakt do prawnika (przegląd E7-05, regulamin i polityka prywatności); decyzja
  o zewnętrznym teście penetracyjnym (koszt zwykle kilka–kilkanaście tys. zł – do wyceny u firm).
- Do sprawdzenia przez prawnika: czy znowelizowana ustawa o krajowym systemie cyberbezpieczeństwa (NIS2,
  obowiązuje od 2026) dotyczy Twojej firmy jako dostawcy usługi w chmurze – zwykle obejmuje firmy średnie
  i większe, ale są wyjątki.

## 6. Kryteria akceptacji etapu 7

1. `SECURITY_ASVS.md`: wszystkie wymagania L1–L2 ze statusem; brak otwartych CRITICAL/HIGH.
2. MFA działa i jest wymuszane zgodnie z J-2; nie da się go obejść żadną trasą (test wszystkich tras).
3. Eksport, anonimizacja i usunięcie (klient, osoba, firma) działają i są przetestowane na PostgreSQL+RLS+S3
   i SQLite; usunięcie firmy nie narusza innych firm.
4. Retencja działa zgodnie z J-5; skan ZAP w CI bez uwag wysokich.
5. Testy jak dotąd zielone we wszystkich wariantach; silnik obliczeń i M-01 bez zmian.
6. Raport etapu i Twoja akceptacja przed scaleniem (0.9.0).

## 7. Ryzyka

| Ryzyko | Zabezpieczenie |
|---|---|
| Obejście niezmienności przy usuwaniu firmy otwiera furtkę | tylko rola właściciela schematu (aplikacja jej nie zna), tylko całe firmy, wpis w dzienniku operatora, test, że rola aplikacji nadal nie może usunąć |
| Utrata dostępu przez MFA (zgubiony telefon) | kody zapasowe, reset przez Właściciela, polecenie operatora dla Właściciela |
| Anonimizacja pominie kopię danych (np. w JSON wersji) | test przeszukuje wszystkie tabele i kolumny tekstowe/JSON po danych klienta |
| Za ostre limity blokują pracę | limity w konfiguracji, wartości z zapasem, log przekroczeń |
| CSP psuje interfejs (style Mantine) | `style-src` z dopuszczeniem stylów atrybutowych, test w przeglądarce wszystkich ekranów |

## 8. Wycofanie

Nowe tabele i kolumny tylko dodają (migracje wstecznie zgodne). MFA można wyłączyć dla konta poleceniem
operatora. Instalacja Windows (SQLite) działa jak dotąd; usuwanie firmy i retencja są tam dostępne jako polecenia.

## Źródła

- OWASP ASVS 5.0 (wymaganie 6.3.3 – MFA od poziomu 2): https://github.com/OWASP/ASVS
- Wymagania RODO dla umowy powierzenia: art. 28; rejestr podmiotu przetwarzającego: art. 30 ust. 2
- ZAP (skany baseline/API): https://www.zaproxy.org/
- Nowelizacja ustawy o KSC: https://www.gov.pl/web/cyfryzacja/nowelizacja-ustawy-o-krajowym-systemie-cyberbezpieczenstwa-ksc---kogo-obejmuje
