# Wyceny Elektryczne

Program do kosztorysowania, kalkulacji i ofert dla firmy elektrycznej (rynki PL i DE).

- Backend: Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 (SQLite tylko w testach).
- Frontend: React 19 + TypeScript, Vite, Mantine 7, React Query.
- Dokumentacja: [docs/ARCHITEKTURA.md](docs/ARCHITEKTURA.md), [docs/SILNIK.md](docs/SILNIK.md), [docs/PROJEKT_TESTOWY.md](docs/PROJEKT_TESTOWY.md).

## Uruchomienie

```bash
# 1. Baza (albo własny PostgreSQL)
docker compose up -d
export DATABASE_URL='postgresql+psycopg://wyceny:wyceny@localhost:5432/wyceny'
export SECRET_KEY='<długi losowy ciąg>'

# 2. Backend
cd backend
pip install -r requirements.txt
alembic upgrade head
python -m app.seed --admin-email admin@firma.pl --admin-password 'TwojeHaslo' --demo   # --demo = dane przykładowe
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 3. Frontend
cd ../frontend
npm install
npm run dev        # development: http://localhost:5173 (proxy /api → :8000)
npm run build      # produkcja: backend serwuje frontend/dist pod tym samym adresem
```

Bez `--demo` baza dostaje strukturę (kategorie, normy, czynniki, zestawy, szablony), ale **bez cen i ze stawkami 0**. Ceny i stawki wprowadza firma.

### Zmienne środowiskowe

| Zmienna | Opis |
|---|---|
| `DATABASE_URL` | adres bazy (domyślnie `sqlite:///./wyceny.db`) |
| `SECRET_KEY` | klucz JWT; bez niego generowany losowo przy starcie (wylogowuje po restarcie) |
| `TOKEN_HOURS` | ważność sesji, domyślnie 12 |
| `CORS_ORIGINS` | dozwolone adresy frontendu, rozdzielone przecinkami |
| `FRONTEND_DIST` | ścieżka do zbudowanego frontendu |

### Testy

```bash
cd backend && python -m pytest -q
```

### Kopie zapasowe

- Pełna baza: `pg_dump -Fc wyceny > wyceny_$(date +%F).dump`, odtworzenie: `pg_restore -d wyceny plik.dump`.
- Z panelu (admin): Ustawienia → Kopia zapasowa (JSON, bez haseł).

## Co działa (MVP)

- Logowanie, role admin / kosztorysant / podgląd, zmiana hasła, użytkownicy.
- Panel główny: wskaźniki, wykresy, szacowany przychód.
- Projekty: statusy, wyszukiwanie, duplikowanie, archiwum (miękkie usuwanie i przywracanie), warianty (ekonomiczny / standard / premium).
- Kreator wyceny: pusta, z sekcjami domyślnymi, z szablonu (ze skalowaniem do m²), z innego projektu.
- Kosztorys: sekcje, pozycje z zestawów / materiałów / robocizny, formuły ilości, piętro / pomieszczenie / etap, edycja składników, kopiowanie pozycji.
- Silnik: M/R/S/T/D, narzuty kolejne z wybieralną podstawą, rabaty, ryczałt, ceny stałe, VAT, czas pracy i ekipa.
- Biblioteki: materiały z historią cen per dostawca i waluta, import/eksport CSV/XLSX, normy robocizny z poziomami trudności, czynniki warunków, stawki, zestawy z wersjonowaniem i podglądem.
- Snapshot cen w pozycjach, jawne odświeżanie cen (najpierw tworzy wersję), porównanie dostawców.
- Wersje: tworzenie, przywracanie (z automatyczną kopią), porównanie, historia zmian.
- Kalkulator przewodów i rozdzielnicy.
- Oferty PDF (szczegółowa / uproszczona, PL / DE, logo, kolor, podpis, warunki) powiązane z zamrożoną wersją; koszty wewnętrzne ukryte, chyba że świadomie odkryte. Eksport XLSX.
- Tryb ciemny, układ responsywny, dziennik zdarzeń.
- 34 testy automatyczne, w tym ręcznie przeliczony projekt demo.

## Co zostało do zrobienia

- Przedmiar z rysunków PDF i liczenie symboli.
- Integracje z hurtowniami (API), import GAEB i Datanorm, KNR. **Nie są zaimplementowane i program nie deklaruje z nimi zgodności.**
- Moduł AI (architektura jest przygotowana, funkcji nie ma).
- Rozliczenie powykonawcze (rzeczywiste godziny i koszty).
- Raporty kosztów per piętro / pomieszczenie.
- Edytor szablonów ofert.
- Przywracanie pojedynczej usuniętej pozycji z historii (dane są w dzienniku, brak przycisku).
- Podział kodu frontendu (code splitting).

## Dane demo

Ceny, stawki i normy czasowe w danych demo są **fikcyjne**, oznaczone jako „DEMO” lub „przykładowy”. Nie są cenami rynkowymi ani oficjalnymi normatywami.
