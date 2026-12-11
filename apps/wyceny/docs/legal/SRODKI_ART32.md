# Środki techniczne i organizacyjne (art. 32 RODO) – PROJEKT

Opis odpowiada stanowi aplikacji po etapie 7a. Szczegóły techniczne: SECURITY_ASVS.md, SECURITY_PLAN.md,
TENANCY_AND_AUTH.md, BACKUP_AND_RECOVERY.md, DEPLOYMENT_GUIDE.md. Elementy oznaczone „(6b)” zostaną potwierdzone po
uruchomieniu serwera produkcyjnego.

## 1. Klasyfikacja danych (ASVS 14.1)

| Poziom | Dane | Wymagania |
|---|---|---|
| Sekrety | skróty haseł, sekrety TOTP, kody zapasowe, tokeny sesji, klucze (SECRET_KEY, S3, WAL-G) | nigdy w odpowiedziach API ani logach; hasła/kody jako bcrypt, TOTP zaszyfrowany AES-256-GCM, tokeny jako SHA-256; klucze tylko w .env serwera |
| Dane osobowe | klienci firm (nazwisko, adres, e-mail, telefon, NIP, notatki), konta użytkowników, dziennik (IP, przeglądarka) | dostęp wg ról i firmy (RLS), eksport i anonimizacja, retencja, bez wysyłki do Sentry |
| Tajemnica firmy | ceny zakupu, koszty, marże, stawki | ukryte przed rolą Pracownik na serwerze (lista dozwolonych pól), izolacja firm |
| Dokumenty | oferty PDF, rozbicia kosztów | niezmienne (SHA-256), w magazynie z kopią, usuwane z firmą lub po okresie przechowywania |

## 2. Poufność
- Izolacja firm: każda tabela z danymi firmy ma Row Level Security z FORCE; aplikacja łączy się rolą bez prawa
  omijania RLS; testy izolacji generowane dla wszystkich tras API w CI.
- Role w firmie: Właściciel, Administrator, Kosztorysant, Pracownik (bez kosztów i marż) – wymuszane na serwerze.
- Uwierzytelnianie: hasło min. 12 znaków, sprawdzane z listą ponad 10 000 popularnych haseł; limity prób logowania;
  **dwuskładnikowe (TOTP) obowiązkowe dla Właściciela i Administratora**, firma może wymagać od wszystkich; kody
  zapasowe.
- Sesje: cookie HttpOnly, Secure, SameSite, prefiks __Host-, token CSRF; maks. 12 h, wylogowanie po 120 min
  bezczynności; użytkownik widzi i kończy swoje sesje.
- Transmisja: HTTPS (TLS 1.2/1.3, HSTS) – (6b). Magazyny S3 przez HTTPS.
- Kopie zapasowe szyfrowane przed wysłaniem (libsodium); klucz poza magazynem kopii.
- Nagłówki bezpieczeństwa przeglądarki (CSP, ochrona przed osadzaniem w ramce, nosniff), brak skryptów śledzących.
- Dostęp dostawcy do serwera: klucz SSH, bez logowania hasłem (6b); polecenia operatora zostawiają ślad.

## 3. Integralność
- Wystawione oferty i zatwierdzone wersje są niezmienne (wyzwalacze w bazie + kontrola w aplikacji); pliki ofert
  z sumą SHA-256 sprawdzaną przy odczycie.
- Historia zmian cen, stawek i zestawów; dziennik zdarzeń z IP i przeglądarką.
- Walidacja danych na serwerze; limity rozmiaru i liczby wierszy importu; ochrona przed bombami ZIP i atakami XML.

## 4. Dostępność i odporność
- Kopia ciągła bazy (WAL-G, RPO ≤ 15 min) i codzienna pełna; magazyn kopii z blokadą obiektów (ochrona przed
  usunięciem/ransomware); odtworzenie do punktu w czasie testowane automatycznie w CI przy każdej zmianie
  (RTO w teście ~20 s; cel ≤ 4 h).
- Wdrożenie z automatycznym wycofaniem wadliwej wersji; kopia przed migracją bazy.
- Limity zapytań chroniące przed przeciążeniem; monitoring błędów (Sentry UE) i dostępności – (6b).

## 5. Regularne testowanie (art. 32 ust. 1 lit. d)
- Przy każdej zmianie w CI: ok. 800 testów automatycznych w trzech wariantach bazy (w tym PostgreSQL z RLS), audyt
  zależności (pip-audit, npm audit), test wdrożenia i odtworzenia kopii, skan OWASP ZAP.
- Przegląd OWASP ASVS 5.0 poziom 2 (SECURITY_ASVS.md) – aktualizacja co najmniej raz w roku i przy dużych zmianach.
- Zewnętrzny test penetracyjny przed udostępnieniem aplikacji obcym firmom (E7-06c, 7b).

## 6. Minimalizacja i usuwanie
- Retencja automatyczna (codziennie): sesje 30 dni, próby logowania 1 dzień, dziennik 24 miesiące; oferty
  zanonimizowanych klientów po okresie przechowywania (domyślnie 6 lat).
- Anonimizacja klienta na żądanie firmy (kartoteka, projekty, wersje robocze, dziennik).
- Usunięcie firmy: 30 dni karencji, potem usunięcie wszystkich danych i plików; usunięcie własnego konta.
- Kosz (usunięte projekty) nie jest czyszczony automatycznie – decyzja firmy.

## 7. Organizacja
- Upoważnienia i zobowiązania do poufności dla osób z dostępem do serwera: […lista osób…].
- Procedura naruszeń: PROCEDURA_INCYDENTU.md. Rejestr kategorii czynności: REJESTR_KATEGORII_CZYNNOSCI.md.
- Aktualizacje bezpieczeństwa: zależności z podatnościami blokują CI; system serwera – automatyczne aktualizacje
  bezpieczeństwa (6b). Proponowane terminy: krytyczne 7 dni, wysokie 30 dni (do zatwierdzenia).
