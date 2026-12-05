# CHANGELOG

Format: [Keep a Changelog](https://keepachangelog.com/pl/1.1.0/). Wersjonowanie: SemVer.

## [Niewydane]

### Dodano (dokumentacja, 2026-12-05)
- Audyt MVP: `MASTER_AUDIT.md` (3 CRITICAL, 8 HIGH, 19 MEDIUM, 10 LOW).
- Plan rozwoju `PRODUCT_ROADMAP.md` (12 etapów) i rejestr zadań `PROJECT_TASKS.md`.
- `TECHNICAL_DOCUMENTATION.md`, `DATABASE_SCHEMA.md` i `API_DOCUMENTATION.md` (dwa ostatnie wygenerowane z kodu), `TESTING_REPORT.md`, `SECURITY_REPORT.md`, `DEPLOYMENT_GUIDE.md`.
- Skrypt testów celowanych `docs/audit/probe.py`.

- Audyt rozszerzony o cel SaaS (rynek PL, wiele firm): `PROJECT_AUDIT.md`, `CURRENT_ARCHITECTURE.md`, `TARGET_ARCHITECTURE.md`, `MIGRATION_PLAN.md`, `SECURITY_PLAN.md`, `TECHNICAL_DECISIONS.md`, `IMPLEMENTATION_STATUS.md`; nowe problemy H-09 i M-20; roadmapa v2 według etapów 0–8.

Kod aplikacji bez zmian.

## [0.1.0] – 2026-12-01

### Dodano
- MVP: logowanie i role, projekty z sekcjami i pozycjami, silnik kalkulacji (M/R/S/T/D, narzuty kolejne, ceny stałe, ryczałt, VAT, ekipa), biblioteki materiałów z historią cen, normy robocizny, zestawy montażowe, szablony, wersje i porównania, warianty, kalkulatory przewodów i rozdzielnicy, oferty PDF (PL/DE), eksport XLSX, dashboard, dziennik zdarzeń, eksport JSON.
- 34 testy automatyczne, projekt demo zweryfikowany ręcznym przeliczeniem.
- `start.bat` do uruchomienia na Windows z SQLite.
