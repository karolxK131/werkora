# Dalsi podmioci przetwarzający – PROJEKT

Lista do udostępnienia firmom (art. 28 ust. 2 – ogólna zgoda z prawem sprzeciwu). Zmiany zapowiadane z wyprzedzeniem
[…30…] dni. Dane kontaktowe i aktualne umowy DPA dostawców **do uzupełnienia po założeniu kont w etapie 6b** – nazwy
spółek i lokalizacje należy sprawdzić w umowach w chwili ich zawarcia.

| Dostawca | Usługa | Jakie dane | Lokalizacja danych | Podstawa / umowa | Status |
|---|---|---|---|---|---|
| OVHcloud | serwer VPS: aplikacja, baza PostgreSQL, dokumenty (decyzja I-1) | wszystkie dane aplikacji | Polska (centrum danych OVH w PL – do potwierdzenia przy zamówieniu) | DPA dostawcy (część umowy usług) | planowany (6b) |
| Hetzner Online | magazyn obiektowy S3 z blokadą obiektów: kopie bazy (WAL-G) i kopia dokumentów (decyzja I-2) | wszystkie dane – **zaszyfrowane przed wysłaniem** (libsodium, klucz tylko u dostawcy aplikacji) | UE (Niemcy lub Finlandia – wybór lokalizacji przy zakładaniu) | DPA dostawcy | planowany (6b) |
| Sentry (Functional Software) | monitoring błędów aplikacji (D-09, I-5) | dane techniczne błędów; dane osobowe wyłączone i usuwane przed wysłaniem (send_default_pii=False, filtr) | region danych UE | DPA dostawcy; **Do prawnika:** spółka z USA | planowany (6b) |
| Usługa monitorowania dostępności (I-5) | sprawdzanie, czy aplikacja odpowiada; powiadomienia | brak danych osobowych klientów (tylko adres /api/health) | […wybór w 6b…] | – | planowany (6b) |
| GitHub | repozytorium kodu, CI, rejestr obrazów | **brak danych klientów** (kod i dane testowe syntetyczne) | USA/UE | – (nie przetwarza danych powierzonych) | używany |
| EmailLabs (Vercom) | wysyłka e-maili: reset hasła, zaproszenia (etap 4b, D-10) | e-mail i imię użytkownika, treść wiadomości systemowych | Polska / UE (do potwierdzenia) | DPA dostawcy | planowany (4b – odłożony) |

Uwagi:
- Dostawca aplikacji ma dostęp do danych tylko w zakresie utrzymania (kopie, odtwarzanie, usuwanie firmy poleceniem
  operatora); każde takie działanie zostawia ślad w dzienniku operatora.
- Płatności (etap 8) – operator płatności zostanie dopisany po wyborze.
