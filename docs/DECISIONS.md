# Werkora – decyzje

Decyzje podjęte przy scalaniu (plan: [PLAN_SCALENIA.md](PLAN_SCALENIA.md)). Każda z datą i powodem;
zmiana architektury względem planu jest tu opisana i zgłoszona Karolowi.

## D-W1 (2026-12-11) Czas pracy: najpierw most do platformy (3a), pełne scalenie później (3b)

**Plan** zakładał przeniesienie Czasu pracy od razu na model platformy (UUID firmy, RLS, wspólne konta, jeden proces).
**Zrobione teraz (3a):** Czas pracy zostaje osobną usługą z własną bazą i przyjmuje sesję Werkora:
backend pyta platformę `GET {PLATFORM_URL}/api/platform/me` (z cookie sesji, odpowiedź pamiętana 30 s),
konto Czasu pracy jest zakładane/aktualizowane z platformy (`users.platform_user_id`), rola pochodzi z platformy,
zapisy chroni CSRF platformy. Jedna instalacja Czasu pracy = jedna firma (`PLATFORM_TENANT_ID`), jak dotąd (ADR-02).

**Dlaczego:** Czas pracy ma ~10 modułów na `company_id BigInteger` bez RLS; pełna migracja to duża, ryzykowna
zmiana bez wartości dla klienta na start. Most daje to, czego Karol chciał (jedno logowanie, przełącznik,
kolory) bez ruszania danych i z możliwością wycofania (wyłączenie zmiennych = stary tryb).

**Koszt / ograniczenia do czasu 3b:** jedna firma na instalację Czasu pracy; dodatkowe zapytanie HTTP co 30 s
na użytkownika; użytkowników Czasu pracy nadal można zakładać lokalnie (ekran „Użytkownicy”) – w trybie Werkora
należy zakładać ich w platformie (do zrobienia: ukryć/przekierować ten ekran).

## D-W2 (2026-12-11) Pierwsze wejście szefa zakłada firmę w Czasie pracy

W trybie Werkora nie trzeba uruchamiać `python -m app.setup`: pierwsze wejście właściciela lub administratora
firmy tworzy firmę (nazwa z platformy), ustawienia, harmonogram startowy i typy urlopów. Pracownik wchodzący
jako pierwszy dostaje komunikat, że szef musi wejść pierwszy (409).

## D-W3 (2026-12-11) Konto wymagające działania (hasło startowe, 2FA) – komunikat, nie logowanie

Gdy platforma odmawia (403: hasło startowe do zmiany, wymagana weryfikacja dwuetapowa), Czas pracy odpowiada 403
z prośbą o dokończenie ustawień konta i przyciskiem do Werkory. Wcześniej 403 traktowane jak wygasła sesja
powodowało pętlę przekierowań przez stronę logowania (znalezione w teście przeglądarkowym na jednej domenie).

## D-W4 (2026-12-11) Jedna domena za Caddy, ścieżki zamiast subdomen

`/` Wyceny i platforma, `/czas/` + `/api/v1/` Czas pracy, `/plan/` Projektowanie (pliki statyczne).
Jedna domena = wspólne cookie sesji bez konfiguracji domen i CORS. Konfiguracja: `deploy/werkora/`.
Uruchomienie na serwerze (wybór serwera, domena, kopie zapasowe) wymaga decyzji Karola – nic nie zostało
wdrożone ani kupione.

## Zrobione po teście całości (2026-12-11)

- Wyceny → Ustawienia → **Dostęp do modułów**: właściciel/administrator nadaje role w Czasie pracy i Projektowaniu.
- Osoba bez Wycen ma na swoim ekranie „Moje konto (hasło, sesje)”.
- Czas pracy w trybie Werkora: ekran „Użytkownicy” tylko do podglądu (konta i role zakłada się w Werkorze),
  bo lokalne zmiany ról i tak nadpisałaby synchronizacja z platformą.

## Wspólny wygląd modułów (2026-12-13, prośba Karola)

- Jeden nagłówek we wszystkich modułach: `packages/werkora-ui/WerkoraHeader.tsx` (kopiowany skryptem
  `scripts/sync-werkora-ui.mjs`). Lewy górny róg: znak „W”, napis „Werkora”, pod nim nazwa modułu.
  Prawy górny róg: menu rozwijane „Moduły”, tryb nocny, nazwa i rola użytkownika, wylogowanie.
- Czas pracy i Wyceny mają ten sam układ (jasne menu po lewej w grupach z podpisami, ta sama szerokość);
  różnią się tylko kolorem akcentu (Czas #1D4ED8, Wyceny #B45309, Projektowanie #166534). W Wycenach zniknęło
  ciemne menu i jego zwijanie do ikon.
- Projektowanie: ten sam nagłówek, tryb nocny (arkusz z rzutem zostaje biały), panele o szerokości menu z innych modułów.
- Ustawienia są wspólne dla wszystkich modułów: jedna strona `/ustawienia/<sekcja>` w aplikacji platformy (Wyceny),
  otwierana zębatką w prawym górnym rogu każdego modułu. Menu sekcji: Firma (Użytkownicy, Dostęp do modułów,
  Kopie zapasowe, Bezpieczeństwo), Moduły (Wyceny, Czas pracy – przez API /api/v1, Projektowanie – domyślne
  ustawienia nowych projektów w przeglądarce, klucz `werkora.plan.defaults`), Konto (Moje konto). W menu bocznym
  modułów nie ma już ustawień. Sekcje zależą od roli i modułów firmy (osoba bez Wycen widzi np. tylko Moje konto).
- Projektowanie: menu „Projekty” po lewej (Wszystkie projekty, Nowy projekt, Ostatnie; zwijane). Projekty zapisują
  się same w przeglądarce (IndexedDB `werkora-projektowanie`), osobno każdy – dane nie opuszczają urządzenia.
- Tryb nocny jest wspólny: zapamiętany w przeglądarce pod kluczem `werkora-theme` (ta sama domena).
- Weryfikacja dwuetapowa i kody **wyłączone na razie** przełącznikiem `MFA_DISABLED=1` (domyślnie w
  `deploy/werkora`). Logowanie samym hasłem, ustawienia 2FA ukryte. Sekrety zostają w bazie – `MFA_DISABLED=0`
  przywraca 2FA bez ponownej konfiguracji. Przed uruchomieniem dla klientów warto to włączyć z powrotem.

## D-W5. Raporty z budowy i realizacja zlecenia (2026-12-13)

- Zleceniem jest projekt Wycen (`projects.id`). Wycena po akceptacji klienta przechodzi w status „W realizacji”
  (przycisk „Rozpocznij realizację” w zakładce Realizacja) – nie powstaje osobny obiekt.
- Pracownik (rola „Pracownik” w Wycenach albo wyższa) wysyła z telefonu raport: budowa, dzień, zużyty materiał
  (z biblioteki albo spoza niej), godziny pracowników, uwagi. Menu „Budowa → Raport z budowy” (`/raport`).
  Pracownik nie widzi cen ani stawek (trasy na liście EMPLOYEE_ROUTES, bez pól kosztowych).
- Koszt w raporcie to kopia z chwili wysłania: cena zakupu jak w wycenie (preferowany dostawca, inaczej najniższa),
  stawka rodzaju pracy na rynku projektu (domyślnie „Elektryk”). Zmiana cennika nie zmienia rozliczenia.
- Szef: Projekty → „Raporty z budowy” (lista raportów, po prawej koszt zlecenia) i zakładka projektu „Realizacja”
  (wycena a rzeczywisty koszt materiału, robocizny i godzin; materiał dodatkowy spoza wyceny).
- Dokument dla klienta: PDF „Protokół wykonanych prac” do podpisu – ilości materiału i godziny, bez cen zakupu
  i stawek; kwotę do zapłaty (opcjonalnie) wpisuje szef.
- Godziny z raportów NIE trafiają jeszcze do kart Czasu pracy (Czas ma własne projekty i zatwierdzanie kart).
  Spięcie po wspólnej bazie: projekty Czasu dostaną `estimate_project_id` → `public.projects(id)`.
- Konto z rolą „bez Wycen” (member) nie wysyła raportów – monterzy dostają rolę „Pracownik” w Wycenach.

## Do zrobienia

- Skan ZAP w CI Wycen: fałszywy alarm „SQL Injection 40018” na trasach z unikalną nazwą (409) – zależny od
  kolejności zapytań skanera; naprawa (np. unikalne dane skanu) albo wyłączenie reguły dla tych tras to decyzja Karola.
- Weryfikacja dwuetapowa (2FA) dla osób bez Wycen – dziś ustawienia 2FA są w Wycenach (Moje konto pokazuje hasło i sesje).
