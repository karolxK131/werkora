# Plan scalenia: Wyceny + Czas pracy + Plan w jeden program

Stan: propozycja do akceptacji (2026-12-11). Nic z tego nie jest jeszcze zrobione.

## 1. Cel

Jeden program z jednym logowaniem. Po zalogowaniu użytkownik widzi przełącznik modułów **Wyceny · Czas pracy · Plan**
i przechodzi między nimi bez ponownego logowania. Moduł jest widoczny tylko wtedy, gdy firma go ma (licencja) i
użytkownik ma w nim rolę.

## 2. Stan wyjściowy (sprawdzony dziś w repozytoriach)

| Moduł | Repo | Stan kodu | Logowanie dziś |
|---|---|---|---|
| Wyceny | `wyceny` – main 0.9.0 (etapy 1–7a scalone), PR #10 (nowy wygląd) otwarty | FastAPI + PostgreSQL, wiele firm z RLS, UUID firm | hasło + TOTP, globalne konta, członkostwa w firmach, przełączanie firmy |
| Czas pracy | `kadry-czas` – main ma wszystko (PR #1–#13 scalone 7–8.12, w tym wdrożenie na VPS) | FastAPI + PostgreSQL, `company_id` BigInteger, bez RLS, 10 migracji | hasło; konto należy do jednej firmy („pierwszy e-mail w instalacji”) |
| Plan | `planer-instalacji` – main 0.2.0, PR #4 (UX) i #5 (PWA, tablet, zdjęcia) otwarte | React + Vite, bez backendu, dane w przeglądarce (IndexedDB) i w plikach `.planer` | brak |
| Sklep Werkora | `instalio-sklep` – etapy 1–5 scalone | FastAPI + PostgreSQL; zamówienia, PayU, faktury, licencje 1/3/6/12 mies. | klient loguje się linkiem z e-maila (konto klienta: licencje, faktury) |

Ważne fakty:
- Wyceny i Czas pracy mają **ten sam stos** (FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, React 19, Mantine 7, React Router 7).
  Czas pracy powstał na wzór Wycen, więc sesje, CSRF i uprawnienia są prawie identyczne (kod skopiowany).
- Model kont w Wycenach (globalny użytkownik + członkostwo w firmie + rola) jest dokładnie tym, czego potrzebuje
  wspólne logowanie. Czas pracy trzeba do niego dostosować.
- Sklep ma już kody modułów (ESTIMATE = Wycena, TIME = Czas, PROJECTS = Plan, BUNDLE_ALL = Komplet) i API licencji
  dla aplikacji. Zaplanowany tam „token przekazania” do osobnych aplikacji przestaje być potrzebny, jeśli program będzie jeden.

## 3. Rekomendowana architektura: jeden program (modularny monolit)

To wariant D-INS-01 z dokumentacji INSTALIO.

```
przeglądarka / tablet
  └─ jedna aplikacja (powłoka): logowanie · wybór firmy · przełącznik modułów · konto
       ├─ /wyceny/*   moduł Wyceny      (ładowany dopiero po wejściu)
       ├─ /czas/*     moduł Czas pracy  (ładowany dopiero po wejściu)
       └─ /plan/*     moduł Plan        (działa też offline, dane lokalnie jak dziś)
serwer (jeden proces FastAPI)
  ├─ platform   konta, firmy, członkostwa, role w modułach, licencje modułów, sesje, 2FA, dziennik
  ├─ estimate   kod Wycen bez zmian logiki (schemat bazy `estimate`)
  ├─ time       kod Czasu pracy bez zmian logiki (schemat bazy `time`)
  └─ (plan)     na razie tylko sprawdzenie licencji; synchronizacja planów w chmurze – później
jedna baza PostgreSQL, osobny schemat na moduł, RLS na wszystkich danych firm
```

Dlaczego tak, a nie trzy osobne programy ze wspólnym „portalem logowania”:
- jedno logowanie to po prostu jedna sesja – bez przekazywania tokenów między domenami i bez synchronizacji kont w trzech bazach;
- uprawnienia, licencje, kopie zapasowe, wdrożenie i monitoring są w jednym miejscu (jedna osoba utrzymuje całość);
- przełączanie modułów jest natychmiastowe (ta sama aplikacja), a moduły nadal są od siebie oddzielone w kodzie i w bazie.

Wariant odrzucony: trzy osobne aplikacje + wspólny serwer logowania (SSO, np. sklep jako dostawca tożsamości).
Mniej pracy na starcie, ale konta i firmy trzeba trzymać w trzech miejscach, a przełączanie oznacza przeskok
między adresami. Ma sens dopiero przy osobnych zespołach.

### Repozytorium

Nowe prywatne repo (proponowana nazwa `werkora`, zgodnie z marką ze sklepu) z historią trzech repo
zaimportowaną przez `git subtree` – nic nie ginie. Stare repo zostają jako archiwum tylko do odczytu.
Sklep zostaje osobnym repo (to strona sprzedaży, inny cykl wdrożeń).

```
werkora/
  backend/app/platform/   wspólne konta i licencje (z Wycen, uogólnione)
  backend/app/estimate/   Wyceny
  backend/app/time/       Czas pracy
  frontend/shell/         logowanie, przełącznik, konto
  frontend/modules/{estimate,time,plan}/
  deploy/                 jeden docker-compose, jedna domena
```

## 4. Logowanie i uprawnienia

- **Jedno konto = jeden e-mail** w całym programie. Konto może należeć do kilku firm (już działa w Wycenach).
- Logowanie: e-mail + hasło, TOTP (2FA) – mechanizm z Wycen, który jest najdojrzalszy. Obowiązkowe 2FA dla
  właściciela i administratora firmy, opcjonalne dla pozostałych (do potwierdzenia).
- Reset hasła: do czasu wyboru dostawcy e-mail – reset przez administratora firmy; potem link z e-maila.
- Sesja: ciasteczko HttpOnly + CSRF (jak dziś w obu programach), aktywna firma w sesji, „wyloguj wszędzie”.
- Role: rola w firmie (właściciel / administrator / członek) + **rola w każdym module osobno**:
  - Wyceny: admin, kosztorysant, pracownik (obecne role Wycen),
  - Czas pracy: admin, kierownik, pracownik, księgowa (obecne role Czasu),
  - Plan: projektant, podgląd (nowe, proste).
  Przykład: monter ma „pracownik” w Czasie, a do Wycen nie ma dostępu – nie widzi tego modułu w przełączniku.
- Licencje modułów firmy (entitlements): na start włączane ręcznie przez Ciebie w panelu; później pobierane
  ze sklepu przez istniejące API licencji i powiadomienia o zmianach.
- Pracownik w kartotece Czasu pracy nadal nie musi mieć konta (tak jest dziś).

### Plan offline

Plan zostaje local-first: rysunki i projekty dalej w przeglądarce i w plikach `.planer`, działa bez internetu.
Po zalogowaniu online program zapisuje lokalnie podpisane potwierdzenie licencji (ważne np. 7 dni), więc na
tablecie na budowie Plan otwiera się bez sieci. Po wygaśnięciu – tylko podgląd i eksport. Przechowywanie planów
na serwerze i współdzielenie w firmie to osobny, późniejszy etap (wymaga miejsca na pliki).

## 5. Migracja danych

| Moduł | Co migrujemy | Jak |
|---|---|---|
| Wyceny | firmy, konta, członkostwa, wszystkie dane | firmy i konta przechodzą do `platform` 1:1 (ten sam UUID, te same hasła i 2FA); dane do schematu `estimate` bez zmian; testy „złote” kosztorysów muszą dać identyczne wyniki |
| Czas pracy | firma, konta, wszystkie dane | `company_id` BigInteger → UUID firmy; konta → globalne konta (jeśli ten sam e-mail jest w Wycenach – jedno konto, użytkownik ustawia hasło przy pierwszym logowaniu); role → rola w module Czas; dane do schematu `time`, dodany RLS |
| Plan | nic na serwerze | projekty w przeglądarce i pliki `.planer` otwierają się jak dotąd (ten sam format pliku) |
| Sklep | – | bez migracji; licencje klienta łączone z firmą po e-mailu/NIP |

Zasady: skrypt migracji powtarzalny i testowany na kopii, raport (ile firm/kont/rekordów przed i po), możliwość
powrotu (stare programy działają do momentu przełączenia), bez dotykania produkcji bez Twojej zgody.
Jeśli żaden program nie ma jeszcze prawdziwych danych, migracja sprowadza się do zmian schematu i danych testowych.

## 6. Kolejność kroków (każdy kończy się bramką akceptacji)

| # | Krok | Wynik, który sprawdzasz | Szac. |
|---|---|---|---|
| 0 | Porządki: decyzja o otwartych PR (Wyceny #10, Plan #4 i #5) – scalić przed importem | trzy repo z czystym `main` | – |
| 1 | Nowe repo + import historii trzech repo, wspólne CI uruchamiające wszystkie obecne testy bez zmian | wszystkie dotychczasowe testy zielone w jednym repo | 2–3 dni |
| 2 | Platforma: konta, firmy, role w modułach, licencje modułów (ręczne), powłoka z logowaniem i przełącznikiem; Wyceny podpięte do platformy | logujesz się raz i wchodzisz do Wycen; testy izolacji firm | 6–9 dni |
| 3 | Czas pracy w platformie: UUID, RLS, konta wspólne, moduł pod `/czas` | jedno logowanie, przełączanie Wyceny ↔ Czas; testy uprawnień i izolacji | 6–9 dni |
| 4 | Plan w powłoce: moduł `/plan`, licencja offline, PWA dla całego programu, tablet | Wyceny ↔ Czas ↔ Plan po jednym logowaniu, Plan działa offline | 3–5 dni |
| 5 | Migracja danych + wspólne wdrożenie (jeden docker-compose, jedna domena) na środowisku testowym | próba migracji na kopii z raportem; program działa na stagingu | 3–5 dni |
| 6 | Sklep: licencje ze sklepu zamiast ręcznych, „Moje konto” (faktury, przedłużenie) w programie | zakup w sklepie (atrapa/sandbox PayU) włącza moduł w programie | 3–4 dni |
| później | Plany w chmurze, powiązania między modułami (materiały z Planu → Wycena, godziny → koszty projektu) | – | osobno |

Szacunek to czas pracy programistycznej; realny termin zależy głównie od Twoich przeglądów między krokami.

## 7. Czego potrzebuję od Ciebie

1. **Akceptacja architektury** (jeden program, nowe repo `werkora`) – albo wybór wariantu z osobnymi programami.
2. Czy któryś program ma już prawdziwe dane (Czas pracy ma przygotowane wdrożenie na VPS – czy działa u kogoś)?
3. Otwarte PR: czy scalić Wyceny #10 oraz Plan #4 i #5 przed importem?
4. Logowanie w sklepie: czy klient ma się logować tym samym kontem co w programie (rekomenduję: tak – „Moje konto”
   przenosimy do programu w kroku 6, a logowanie linkiem w sklepie wygaszamy), czy sklep zostaje z osobnym logowaniem?
5. Nazwa repo i programu: `werkora` / „Werkora” – czy inna?
6. 2FA obowiązkowe tylko dla właściciela i administratora – zgoda?

Bez płatnych zasobów i bez produkcji bez Twojej zgody.

## 6a. Program na komputer, przełącznik i wygląd (uzupełnienie 11.12)

Pełna wersja w Claude Doc (sekcja 6a). Skrót:
- „Pobierz na komputer”: na start PWA (instalacja z przeglądarki, ikona na pulpicie, własne okno, auto-aktualizacje, 0 zł, działa też na telefonie/tablecie). Instalator .exe (Tauri 2) później – wymaga podpisu kodu (Azure Artifact Signing ok. 10 USD/mies. dla firmy z UE albo certyfikat OV 150–300 USD/rok), inaczej SmartScreen ostrzega. Microsoft Store (MSIX) – Microsoft podpisuje sam.
- Przełącznik u góry: ikona + nazwa, tylko dostępne moduły, monter z samym Czasem nie widzi przełącznika, zachowanie miejsca pracy, Ctrl+1/2/3, na telefonie dolny pasek.
- Kolory: wspólny grafitowy wygląd + akcent modułu (Czas – niebieski, Wyceny – bursztyn, Projektowanie – zielony). Uwaga na daltonizm (bursztyn/zieleń) i kolory statusów; kontrast sprawdzany automatycznie; ujednolicić z landingiem sklepu.
- Lepiej dla klienta: zlecenie jako wspólna oś, przepływy Plan → Wycena → Czas, ekran Start, wspólne dane, Ctrl+K, kreator pierwszego uruchomienia. Przed kodowaniem – klikalny prototyp powłoki.
