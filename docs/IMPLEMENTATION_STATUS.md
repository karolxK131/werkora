# IMPLEMENTATION_STATUS – stan realizacji

Aktualizowany po każdym etapie. Ostatnia aktualizacja: **2026-12-05 15:00**.

## Stan etapów

| Etap | Status | Uwagi |
|---|---|---|
| 0. Audyt techniczny | **zakończony**, decyzje D-01…D-14 udzielone | dokumenty w `docs/` |
| 1. Stabilizacja MVP | **wykonany, czeka na akceptację Karola** | gałąź `etap-1`, 15 z 16 zadań DONE; E1-10b czeka na kosztorysy Karola |
| 2. SQLite → PostgreSQL | nie rozpoczęty | |
| 3. Multi-tenancy | nie rozpoczęty | |
| 4. System użytkowników | nie rozpoczęty | |
| 5. Historia i niezmienność | nie rozpoczęty | |
| 6. Infrastruktura produkcyjna | nie rozpoczęty | |
| 7. Bezpieczeństwo i RODO | nie rozpoczęty | |
| 8. Płatności i administracja SaaS | nie rozpoczęty | |

## Raport z etapu 1 (2026-12-05)

**Co wykonano:** repozytorium `karolxK131/wyceny` z CI; kopie i odtwarzanie SQLite; kopia i migracje przy każdym starcie; sekrety i hasło startowe poza skryptem, wymuszona zmiana hasła; ochrona rozbicia kosztów w ofercie; wyłączenie DE/EUR flagą bez usuwania; dashboard tylko PLN; daty UTC; wspólne zakresy wartości; neutralizacja formuł w eksportach; blokada ofert z brakami cen; GET bez zapisu; Vitest i React Router 7. Szczegóły i sposób testowania: PROJECT_TASKS.md, CHANGELOG.md.

**Zmienione pliki (najważniejsze):** nowe `backend/app/{config,backup,setup_local,markets,limits}.py`, `backend/app/exports/safe.py`, `backend/.env.example`, migracja `c7a1a15554f6`, `start.bat`, `.github/workflows/ci.yml`, `frontend/src/appConfig.ts`, `frontend/src/components/ForcePasswordChange.tsx`; zmiany w `auth.py`, `models.py`, `seed.py`, `util.py`, routerach, `engine/calc.py` i `engine/models.py` (tylko ostrzeżenie o sprzęcie bez ceny), stronach frontendu (wybór rynków/walut, dashboard, oferta, hasło), README.

**Decyzje techniczne:** konfiguracja bez nowej biblioteki (własny parser `.env`); kopia SQLite przez API kopii SQLite z manifestem; DE/EUR blokowane na wejściu API (dane i kod zostają, D-02 a); zakresy liczb wyprowadzone z typów NUMERIC pod etap 2; dashboard w jednej walucie raportowej; wymuszona zmiana hasła egzekwowana po stronie serwera.

**Testy i wyniki:** backend 101/101 (pokrycie 85%, było 82%), frontend 6/6 (Vitest), `alembic check` bez różnic, migracja w górę i w dół, test aktualizacji prawdziwej bazy 0.1.0, 8 testów złotych co do grosza bez zmian, `pip-audit` 0, `npm audit` 0. Ręcznie: serwer na zaktualizowanej bazie 0.1.0 (logowanie `Admin12345` → wymuszona zmiana → praca, dashboard 27 725,08 PLN, daty z offsetem, SPA). CI zielone na każdym commicie gałęzi.

**Znane problemy (nadal otwarte):** H-01 oferta PDF renderowana ponownie z bieżących danych firmy (etap 5), H-05 VAT per pozycja (E5-06), M-01 narzuty kosztowe przy cenach stałych (zmiana algorytmu: wymaga testu porównawczego i zgody), rola podglądu nadal widzi koszty w edytorze i w XLSX (pełne ukrycie w etapie 4, D-03), M-14 limit prób logowania i unieważnianie sesji (etap 4/7). `start.bat` sprawdzony logicznie i na Linuksie (te same polecenia), nie uruchomiony na Windows.

**Pozostałe ryzyka:** E1-10b – brak prawdziwych kosztorysów do testów porównawczych; pierwsze uruchomienie nowego `start.bat` u Karola wyloguje użytkowników (nowy klucz) i poprosi o zmianę hasła `Admin12345`.

**Następny rekomendowany krok:** test `start.bat` na komputerze Karola (aktualizacja istniejącej instalacji), przesłanie kosztorysów (D-14), akceptacja etapu 1 i scalenie `etap-1` do `main`, potem etap 2 (PostgreSQL).

## Raport z etapu 0

**Co wykonano:** przegląd całego kodu (backend ~4,6 tys. linii, frontend ~4,4 tys.), uruchomienie testów, migracji, buildu i lintera, uruchomienie aplikacji z danymi demo, 15 testów celowanych hipotez, sprawdzenie fizycznego zapisu kwot w SQLite, skan zależności.

**Zmienione pliki:** żadne pliki aplikacji. Dodane dokumenty w `docs/`: MASTER_AUDIT, PROJECT_AUDIT, CURRENT_ARCHITECTURE, TARGET_ARCHITECTURE, DATABASE_SCHEMA, MIGRATION_PLAN, SECURITY_PLAN, TECHNICAL_DECISIONS, IMPLEMENTATION_STATUS, PRODUCT_ROADMAP, PROJECT_TASKS, TECHNICAL_DOCUMENTATION, API_DOCUMENTATION, TESTING_REPORT, SECURITY_REPORT, DEPLOYMENT_GUIDE, CHANGELOG, `audit/probe.py`.

**Decyzje techniczne:** tylko propozycje (ADR-001…011). Zaakceptowany przez Karola jest jedynie model „jedna aplikacja, wiele firm” (master prompt).

**Testy i wyniki:** 34/34 testy zaliczone, pokrycie backendu 82%, `alembic check` bez różnic, build OK, `pip-audit` bez podatności, `npm audit`: React Router 1 high + 1 moderate. 13 problemów potwierdzonych na działającej aplikacji (TESTING_REPORT.md §3).

**Znane problemy:** 3 CRITICAL, 9 HIGH, 20 MEDIUM, 10 LOW (MASTER_AUDIT.md).

**Pozostałe ryzyka:** utrata danych w instalacji lokalnej do czasu zadań E1-03/E1-04; brak repozytorium. Otwarte: D-10 (etap 4), D-12 (etap 8), D-11 (księgowy).

**Decyzje Karola (2026-12-05 14:22):** zapisane w TECHNICAL_DECISIONS §2–3. Najważniejsze zmiany w planie: produkcja startuje z pustą bazą (D-07 b), DE/EUR wyłączone flagą bez usuwania (D-02 a, W-1), VAT przypisywany do pozycji i historia stawek/narzutów/VAT (W-3, E5-06/E5-07), PITR z RPO ≤ 15 min (D-08).

**Następny rekomendowany krok:** akceptacja audytu i rozpoczęcie etapu 1 od E1-03 (kopia), E1-04 (migracje przy starcie), E1-05 (sekrety), E1-06 (oferta). Równolegle: podłączenie GitHuba (D-13).
