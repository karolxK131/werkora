# Procedura postępowania w razie naruszenia ochrony danych (art. 33–34 RODO) – PROJEKT

Dotyczy dostawcy aplikacji jako podmiotu przetwarzającego (powiadamia firmy) i jako administratora danych kont
(powiadamia PUODO w ciągu 72 h). **Do prawnika:** przegląd terminów i treści szablonów.

## 1. Co jest naruszeniem
Każde zdarzenie prowadzące do przypadkowego lub niezgodnego z prawem zniszczenia, utracenia, zmodyfikowania,
nieuprawnionego ujawnienia lub dostępu do danych – np. dostęp jednej firmy do danych innej, wyciek kopii, przejęcie
konta administratora, utrata danych bez możliwości odtworzenia, błąd bezpieczeństwa wykorzystany przez osobę trzecią.

## 2. Źródła wykrycia
Alerty Sentry i monitoringu dostępności; `python -m app.ops check` (kopie, opóźnienie WAL); dziennik audit_log
(nietypowe logowania, wiele nieudanych prób, eksporty); zgłoszenia firm i użytkowników; informacje od dostawców.

## 3. Kroki (zegar 72 h liczy się od stwierdzenia naruszenia)

| Czas | Krok | Kto | Zapis |
|---|---|---|---|
| 0 | Przyjęcie zgłoszenia, wpis do rejestru naruszeń (§ 5), godzina stwierdzenia | dostawca | rejestr |
| do 4 h | Ograniczenie skutków: np. `python -m app.passwords reset/unlock`, zakończenie sesji (zmiana SECRET_KEY lub usunięcie sesji), wyłączenie podatnej funkcji, blokada konta, zmiana kluczy S3/bazy | dostawca | rejestr |
| do 12 h | Ocena: jakie dane, ile osób, które firmy, czy dane były zaszyfrowane, ryzyko dla osób (niskie / ryzyko / wysokie) | dostawca | rejestr |
| do […24…] h | **Powiadomienie firm, których dotyczy** (szablon B) – firmy jako administratorzy zgłaszają do PUODO | dostawca | kopia wiadomości |
| do 72 h | Zgłoszenie do PUODO (biznes.gov.pl / formularz PUODO), gdy naruszenie dotyczy danych kont, dla których dostawca jest administratorem, i niesie ryzyko (szablon A) | dostawca | potwierdzenie |
| bez zwłoki | Zawiadomienie osób, gdy wysokie ryzyko (szablon C) – przez administratora właściwego dla danych | firma / dostawca | kopia |
| po | Usunięcie przyczyny, test regresji, wpis w CHANGELOG/SECURITY_REPORT, wnioski | dostawca | rejestr |

Odtworzenie danych po utracie: DEPLOYMENT_GUIDE / BACKUP_AND_RECOVERY (PITR do punktu w czasie, RTO ≤ 4 h).

## 4. Szablony

### A. Zgłoszenie do PUODO (elementy art. 33 ust. 3)
1. Charakter naruszenia: […rodzaj…], kategorie osób: […], przybliżona liczba osób: […], kategorie i liczba wpisów: […].
2. Kontakt: […imię, nazwisko, e-mail, telefon…].
3. Możliwe konsekwencje: […].
4. Środki zastosowane lub proponowane, w tym minimalizujące skutki: […].
5. Jeśli informacje nie są kompletne – zgłoszenie wstępne, uzupełnienie do […data…].

### B. Powiadomienie firmy (od podmiotu przetwarzającego)
Temat: Naruszenie ochrony danych w aplikacji do wycen – […data…]

Dzień dobry, informujemy, że […data, godzina…] stwierdziliśmy naruszenie ochrony danych, które dotyczy Państwa firmy.
- Co się stało: […].
- Jakie dane i ile osób: […].
- Kiedy: od […] do […].
- Co zrobiliśmy: […].
- Co zalecamy: […np. zmiana haseł, sprawdzenie dziennika zdarzeń…].
- Kontakt: […].
Jako administrator danych Państwa klientów mają Państwo 72 godziny od uzyskania tej informacji na ocenę i ewentualne
zgłoszenie do Prezesa UODO. Przekażemy wszystkie informacje potrzebne do zgłoszenia.

### C. Zawiadomienie osoby (art. 34 – jasnym językiem)
Dzień dobry, […data…] doszło do naruszenia bezpieczeństwa danych w aplikacji używanej przez […nazwa firmy…]. Mogły
zostać ujawnione: […]. Możliwe skutki: […]. Podjęliśmy: […]. Zalecamy: […]. Kontakt: […].

## 5. Rejestr naruszeń (art. 33 ust. 5)
Prowadzony także dla naruszeń niezgłaszanych do PUODO: data stwierdzenia, opis, dane i osoby, ocena ryzyka, decyzja
o zgłoszeniu z uzasadnieniem, działania. Miejsce: […plik / system…] poza serwerem aplikacji.
