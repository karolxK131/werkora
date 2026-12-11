# Przegląd bezpieczeństwa (etap 9) – 2026-12-06

Stan po przeglądzie. Punkty z „✅” są w kodzie i są sprawdzane testami. Punkty z „→ wdrożenie” są do zrobienia w konfiguracji serwera. Konfiguracja jest w `deploy/`, a instrukcja w `docs/WDROZENIE.md` (etap 9b).

## Konta i sesje
- ✅ Hasła bcrypt (12 rund), minimum 12 znaków. Przy pierwszym logowaniu i po resecie przez administratora hasło trzeba zmienić.
- ✅ Sesja w ciasteczku HttpOnly, SameSite=Lax, na produkcji z flagą Secure. Do zmian potrzebny jest token CSRF. Sesja trwa domyślnie 12 h (`SESSION_HOURS`). Jest wylogowanie ze wszystkich urządzeń.
- ✅ Limit nieudanych logowań: 5 na minutę na konto i 20 na minutę na adres IP.
- → wdrożenie: za reverse proxy aplikacja musi znać prawdziwy adres IP klienta. W przeciwnym razie limit IP liczy wszystkich razem, jako jeden adres proxy. Rozwiązanie: `--proxy-headers` jest już w obrazie, a w compose trzeba ustawić `FORWARDED_ALLOW_IPS` na sieć proxy.

## Uprawnienia
- ✅ Każda trasa API sprawdza uprawnienie po stronie serwera (`require(...)`). Menu we frontendzie służy tylko wygodzie.
- ✅ Test `test_every_api_route_requires_login` przechodzi wszystkie trasy z OpenAPI. Bez sesji każda musi zwrócić 401 albo 403, także trasa dodana w przyszłości.
- ✅ Kwoty kosztów i stawki widzi tylko szef (D-06). Testy obejmują raport kosztów, pulpit i eksport.
- ✅ Pracownik widzi tylko swoje karty, wnioski i ewidencje oraz projekty, w których jest. Kierownik widzi tylko swój zespół.

## Nagłówki i przeglądarka
- ✅ `Content-Security-Policy`: skrypty tylko z własnej domeny, bez ramek, bez zewnętrznych zasobów. Style inline są dozwolone, bo wymaga ich Mantine.
- ✅ `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`.
- ✅ Na produkcji `Strict-Transport-Security` jest włączone, a dokumentacja API i OpenAPI wyłączone.
- ✅ Frontend nie ładuje nic z zewnątrz: bez CDN i bez fontów Google.

## Dane i infrastruktura
- ✅ Jedna firma, `company_id` w każdej tabeli z danymi. Serwisy filtrują po firmie z sesji.
- ✅ Dziennik zdarzeń (`audit_log`) zapisuje zmiany kart, warunków zatrudnienia, wynagrodzeń, blokad miesiąca, kursów i zadań.
- ✅ Obraz Dockera działa jako użytkownik bez uprawnień roota. Baza w compose nasłuchuje tylko na 127.0.0.1.
- ✅ CI sprawdza zależności (`pip-audit`, `npm audit`).
- ✅ Pliki (dokumenty pracowników, załączniki zadań): tylko PDF, JPG, PNG, DOCX, XLSX, typ sprawdzany po zawartości, limit 10 MB (aplikacja) i 12 MB (proxy). Na dysku losowe nazwy w katalogu firmy, nazwa od użytkownika tylko w bazie. Pobieranie zawsze jako załącznik z `nosniff` i `no-store`, po sprawdzeniu uprawnień do dokumentu lub zadania. Umowy i aneksy widzi tylko szef i sam pracownik (D-06). Dodanie, zmiana, usunięcie i pobranie dokumentu pracownika trafiają do dziennika.
- → wdrożenie: HTTPS (Caddy, automatyczny certyfikat), limit rozmiaru żądań na proxy, firewall (otwarte tylko 22, 80, 443), kopie bazy szyfrowane poza serwerem z próbą odtworzenia, aktualizacje systemu.

## Świadomie poza MVP
- Logowanie dwuskładnikowe (2FA): zalecane dla szefa i administratora po uruchomieniu.
- Reset hasła e-mailem: hasło resetuje administrator, bo nie ma jeszcze skrzynki e-mail (D-04).
- Skanowanie antywirusowe plików: pliki są tylko przechowywane i pobierane (nie są otwierane na serwerze), a typy są ograniczone. Przy większej liczbie użytkowników warto dodać ClamAV.
- Ogólny limit liczby żądań na API: wystarczy limit na proxy przy jednej firmie i kilkudziesięciu użytkownikach.
