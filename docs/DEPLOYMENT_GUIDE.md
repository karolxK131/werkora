# DEPLOYMENT_GUIDE – instalacja, aktualizacja, kopie

Stan: MVP 0.1.0, 2026-12-05. Opisuje **to, co dziś działa**, oraz jasno oznacza, czego jeszcze brakuje. Produkcyjne wdrożenie serwerowe nie jest jeszcze przygotowane (PRODUCT_ROADMAP etap 6, TARGET_ARCHITECTURE §5).

## 1. Wariant A – komputer z Windows, SQLite (obecna instalacja Karola)

**Wymagania:** Windows 10/11, Python 3.12 (skrypt instaluje go przez `winget`, jeśli brak). Domyślny Python 3.15 nie ma gotowych pakietów dla części zależności, dlatego skrypt wymusza `py -3.12`. Node.js nie jest potrzebny, jeśli paczka zawiera zbudowany frontend (`frontend\dist`).

**Instalacja:**
1. Rozpakuj `wyceny-uruchom.zip`, np. do `C:\Users\<użytkownik>\Documents\wyceny`.
2. Uruchom `start.bat`. Skrypt tworzy środowisko `backend\.venv`, instaluje pakiety (log: `backend\start.log`), a przy pierwszym uruchomieniu tworzy bazę `backend\wyceny.db` z danymi DEMO.
3. Otwórz `http://localhost:8000`.

**Uwagi bezpieczeństwa (do czasu zadania E1-05):**
- Skrypt ustawia stały `SECRET_KEY` i konto `admin@example.com` / `Admin12345`. Zmień hasło od razu po pierwszym logowaniu (Ustawienia → Użytkownicy lub zmiana hasła).
- Serwer nasłuchuje tylko na `127.0.0.1`. **Nie zmieniaj tego na `0.0.0.0`**, dopóki nie zostaną zrobione zadania E1-05, E1-06 i E4-01 (MASTER_AUDIT H-04, H-02, M-14).

### Kopia zapasowa (stan obecny – ręcznie)

Do czasu zadania E1-03 (`backup.bat`):
1. Zamknij okno `start.bat` (zatrzymuje serwer).
2. Skopiuj plik `backend\wyceny.db` w bezpieczne miejsce (inny dysk, chmura), z datą w nazwie, np. `wyceny_2026-12-05.db`.
3. Odtworzenie: zatrzymaj serwer, podmień `backend\wyceny.db` na kopię, uruchom `start.bat`.

Eksport z panelu (Ustawienia → Kopia zapasowa) to plik JSON **bez logo i haseł**, którego **nie da się wczytać z powrotem** do programu. Traktuj go jako eksport danych, nie jako kopię.

### Aktualizacja (stan obecny – ręcznie)

`start.bat` uruchamia migracje tylko przy pierwszym starcie (MASTER_AUDIT C-03). Do czasu zadania E1-04:
1. Zatrzymaj serwer i zrób kopię `backend\wyceny.db` (jak wyżej).
2. Podmień pliki programu, **zachowując** `backend\wyceny.db`.
3. W katalogu `backend` uruchom: `.venv\Scripts\python.exe -m pip install -r requirements.txt`, potem `.venv\Scripts\python.exe -m alembic upgrade head`.
4. Uruchom `start.bat` i sprawdź, czy sumy kilku projektów są takie jak przed aktualizacją.
5. Wycofanie: przywróć poprzednie pliki programu i kopię bazy.

## 2. Wariant B – serwer Linux z PostgreSQL (development / przyszła produkcja)

Dziś dostępne: `docker-compose.yml` uruchamia **tylko** PostgreSQL 16 (hasło domyślne `wyceny` – tylko do developmentu).

```bash
docker compose up -d
export DATABASE_URL='postgresql+psycopg://wyceny:wyceny@localhost:5432/wyceny'
export SECRET_KEY="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
cd backend && pip install -r requirements.txt && alembic upgrade head
python -m app.seed --admin-email admin@firma.pl --admin-password '<silne hasło>'   # bez --demo: bez cen, stawki 0
cd ../frontend && npm ci && npm run build
cd ../backend && uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Kopia: `pg_dump -Fc wyceny > wyceny_$(date +%F).dump`, odtworzenie: `pg_restore -d wyceny plik.dump`.

**Uwaga:** aplikacja nie była testowana na PostgreSQL (MASTER_AUDIT H-07). Brak obrazu Docker aplikacji, HTTPS, monitoringu i automatycznych kopii. Do czasu etapu 6 nie zalecam wystawiania tego wariantu w internecie.

## 3. Czego brakuje do wdrożenia produkcyjnego

| Element | Zadanie |
|---|---|
| Automatyczna kopia i odtworzenie (SQLite) | E1-03 |
| Migracje przy aktualizacji | E1-04 |
| Losowe sekrety, wymuszenie zmiany hasła | E1-05 |
| Obraz Docker, reverse proxy z HTTPS | E6-01, E6-02 |
| Logi, health z bazą, monitoring | E6-04 |
| Kopie PostgreSQL z retencją i testem odtworzenia | E6-03 |
| Procedury aktualizacji, odtwarzania, incydentu | E6-06, E7-05 |
| Wdrażanie kolejnych firm | E3, E4-02 |
