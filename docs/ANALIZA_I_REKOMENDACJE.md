# Etap 1 – analiza i rekomendacje

2026-12-05 · System zarządzania pracownikami (PL, jedna firma, ręczne karty czasu, wielowalutowość)

## Dokumenty

| Dokument | Zawartość |
|---|---|
| `ARCHITECTURE.md` | **audyt programu wyceny** (§1), architektura, moduły, wdrożenie, bezpieczeństwo, przygotowanie do SaaS, ADR |
| `DATABASE_SCHEMA.md` | wszystkie tabele z kolumnami, historia warunków, ograniczenia, indeksy |
| `API_SPECIFICATION.md` | role i zakresy, endpointy wszystkich modułów, przykłady JSON |
| `TIME_TRACKING_DESIGN.md` | karta tygodniowa, statusy, korekty, miesięczna ewidencja, czas projektowy, **model urlopów** (§7), przypadki testowe |
| `CURRENCY_DESIGN.md` | warunki wynagrodzenia, koszt pracy, NBP, polityka kursu, zamrażanie, przykład raportu |
| `IMPLEMENTATION_PLAN.md` | zakres MVP, etapy 2–9, **decyzje do podjęcia**, ryzyka, zależności |

## Wnioski z audytu wycen

- Wyceny: FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL, React 19 + TypeScript + Mantine + React Query. Projekt dojrzały: 633 testy przechodzą (sprawdzone), CI z kontrolą migracji, dobre sesje/CSRF, uprawnienia w jednym miejscu, dziennik zdarzeń, bezpieczne eksporty.
- Do przeniesienia: stack bez zmian i gotowe moduły (konfiguracja, logowanie i sesje, hasła, uprawnienia, dziennik, migracje, eksporty XLSX/PDF, klient API frontendu, styl testów referencyjnych).
- Do poprawy w nowym systemie: logika i schematy w routerach (podział moduł → models/schemas/service/router), podwójna obsługa SQLite/PostgreSQL (tylko PostgreSQL), późne dodanie wielu firm (u nas `company_id` od pierwszej migracji), brak obrazu Docker aplikacji i S3, duże strony frontendu, brak lintera Pythona.

## Najważniejsze rekomendacje

1. **Ten sam stack co wyceny**, nowe repozytorium i baza, modularny monolit + proces `worker` (kursy NBP, przypomnienia). Bez mikroserwisów i kolejek.
2. **Trzy warstwy czasu**: karta tygodniowa (wpis pracownika) → czas projektowy (podział dnia) → miesięczna ewidencja (dokument generowany z kart, urlopów i kalendarza, potwierdzany i zamrażany). Karta nie jest ewidencją.
3. **Godziny projektowe przypięte do dnia pracy** (unikalny dzień pracownika + suma przydziałów ≤ czas dnia) – podwójne rozliczenie niemożliwe z konstrukcji.
4. **Historia zamiast nadpisywania**: warunki zatrudnienia i wynagrodzenia jako wiersze z datą obowiązywania (baza wymusza brak nakładania), korekty kart z rewizjami i powodem.
5. **Koszty zamrażane przy blokadzie miesiąca** (stawka, kurs, numer tabeli NBP, wynik) – nowe kursy nigdy nie zmieniają zatwierdzonych rozliczeń.
6. **Kolejność**: koszty w PLN (etap 7) przed pełnymi zadaniami (Kanban, kalendarz). Delegacje po MVP.
7. **MVP** ≈ 3–4 miesiące: fundament, kartoteki, karty czasu i ewidencja, urlopy, waluty i koszty, projekty z prostymi zadaniami, podstawowe raporty, wdrożenie.

## Decyzje Karola (2026-12-06)

- D-04 hosting i domena – na później.
- D-05 stawkę godzinową kosztu ustawia pracodawca (domyślna podpowiedź: pensja / wymiar).
- D-06 stawki i kwoty kosztów widzi tylko szef (OWNER).
- D-08 w firmie są umowy o pracę i umowy zlecenie – tylko te w MVP.
- D-10 zasady ewidencji sprawdzają szef, kierownik i administrator.

## Czego potrzebuję przed etapem 2 (stan pierwotny)

Decyzje D-01…D-12 z `IMPLEMENTATION_PLAN.md` §4. Najważniejsze:
- **D-04 hosting i domena** – pracownicy łączą się z telefonów, więc potrzebny serwer; domena odblokuje też e-maile (ten sam problem czeka w wycenach, etap 4b);
- **D-05** sposób liczenia kosztu godziny dla pensji miesięcznej;
- **D-06** czy kierownik widzi stawki zespołu;
- **D-08 / D-09** jakie umowy i systemy czasu pracy są w firmie i ilu jest pracowników;
- **D-10** kto z kadr / biura rachunkowego potwierdzi zasady ewidencji i urlopów (przypadki testowe w `TIME_TRACKING_DESIGN.md` §6).

Zastrzeżenie: opisane zasady prawa pracy to założenia projektowe na podstawie przepisów (rozporządzenie o dokumentacji pracowniczej §6, Kodeks pracy, zmiany stażu pracy od 2026 r.) – do potwierdzenia przez osobę prowadzącą kadry.
