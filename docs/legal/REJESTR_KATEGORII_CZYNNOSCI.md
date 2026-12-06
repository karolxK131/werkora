# Rejestr wszystkich kategorii czynności przetwarzania (art. 30 ust. 2 RODO) – PROJEKT

Prowadzi: **[…nazwa, adres, NIP dostawcy aplikacji…]** jako podmiot przetwarzający.
Inspektor ochrony danych: […nie wyznaczono / dane IOD…] (**Do prawnika:** czy wyznaczenie IOD jest wymagane – zwykle
nie przy tej skali, art. 37).
Stan na: […data…]. Wersja: 0.1 (projekt, etap 7a).

## 1. Administratorzy, w imieniu których przetwarzane są dane

Każda firma, która zawarła umowę powierzenia (regulamin + umowa powierzenia). Lista firm prowadzona jest w aplikacji
(tabela `tenants`: nazwa, data utworzenia, status) – rejestr odsyła do niej zamiast powielać nazwy.

## 2. Kategorie przetwarzania wykonywane w imieniu administratorów

| Nr | Kategoria czynności | Kategorie osób | Kategorie danych | Opis operacji |
|---|---|---|---|---|
| 1 | Prowadzenie kartoteki klientów firmy | klienci firmy (inwestorzy – osoby fizyczne i osoby kontaktowe firm) | imię i nazwisko / nazwa, adres, e-mail, telefon, NIP, osoba kontaktowa, notatki | przechowywanie, wyszukiwanie, edycja, eksport, anonimizacja na żądanie firmy |
| 2 | Przygotowanie wycen i ofert | jw. | dane z kartoteki w projektach, adres inwestycji, treść ofert PDF | tworzenie, wersjonowanie, archiwizacja niezmiennych ofert, usunięcie po okresie przechowywania |
| 3 | Konta pracowników firmy | pracownicy i współpracownicy firmy | imię i nazwisko, e-mail, rola, skrót hasła, sekret TOTP (zaszyfrowany), historia logowań (IP, przeglądarka) | uwierzytelnianie, autoryzacja, dziennik bezpieczeństwa |
| 4 | Dziennik zdarzeń firmy | jw. oraz klienci (w opisach zmian) | kto, kiedy, co zmienił, IP, przeglądarka | zapis, przegląd przez firmę, usunięcie po 24 miesiącach |
| 5 | Kopie zapasowe | wszystkie powyższe | wszystkie powyższe (zaszyfrowane) | kopia ciągła (WAL) i pełna, odtwarzanie, wygasanie kopii |

Danych szczególnych kategorii (art. 9) i danych o wyrokach (art. 10) aplikacja nie przewiduje. **Do prawnika:** zapis
w umowie zakazujący firmom wpisywania takich danych w polach notatek.

## 3. Dalsi podmioci przetwarzający

Zob. [PODPRZETWARZAJACY.md](PODPRZETWARZAJACY.md).

## 4. Przekazywanie do państw trzecich

Dane aplikacji (baza, dokumenty, kopie) przechowywane są w UE (serwer w Polsce, magazyn kopii w UE – decyzje I-1, I-2).
Monitoring błędów (Sentry, region UE) otrzymuje tylko dane techniczne bez danych osobowych (zbieranie danych osobowych
wyłączone w konfiguracji) – **Do prawnika:** ocena, czy podmiot z USA z regionem danych w UE wymaga dodatkowych podstaw
(EU-US Data Privacy Framework / standardowe klauzule umowne).

## 5. Ogólny opis środków bezpieczeństwa (art. 32 ust. 1)

Zob. [SRODKI_ART32.md](SRODKI_ART32.md): izolacja danych firm w bazie (RLS), szyfrowanie transmisji (TLS) i kopii,
uwierzytelnianie dwuskładnikowe dla właścicieli i administratorów, role i minimalne uprawnienia, dziennik zdarzeń,
kopie z możliwością odtworzenia do punktu w czasie (RPO ≤ 15 min, RTO ≤ 4 h), testy bezpieczeństwa w CI.
