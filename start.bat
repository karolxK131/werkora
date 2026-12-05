@echo off
setlocal
rem Uruchomienie lokalne na Windows (baza SQLite, bez PostgreSQL i bez Node.js). Wymaga Pythona 3.12.
rem Przy kazdym starcie: konfiguracja (.env), kopia bazy i migracje (python -m app.migrate), uruchomienie.
cd /d "%~dp0backend"
py -3.12 --version >nul 2>&1
if errorlevel 1 (
  echo Brak Pythona 3.12. Instaluje...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
)
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)" || rmdir /s /q .venv
)
if not exist .venv py -3.12 -m venv .venv
call .venv\Scripts\activate.bat
echo Instalacja pakietow (log: backend\start.log)...
python -m pip install -r requirements.txt >> start.log 2>&1
if errorlevel 1 ( echo BLAD instalacji pakietow - zobacz start.log & pause & exit /b 1 )

rem Klucz sesji: losowy, zapisany w backend\.env (poza repozytorium)
python -m app.setup_local
if errorlevel 1 ( echo BLAD konfiguracji backend\.env & pause & exit /b 1 )

set FIRST=0
if not exist wyceny.db set FIRST=1

rem Migracje: osobne polecenie (kopia bazy z weryfikacja + blokada + alembic upgrade head).
rem Przy bledzie kopii albo migracji program sie nie uruchamia, a baza zostaje bez zmian.
if "%FIRST%"=="0" (
  echo Kopia zapasowa bazy...
  python -m app.backup create --reason start
  if errorlevel 1 ( echo BLAD kopii zapasowej - program nie zostal uruchomiony, baza bez zmian & pause & exit /b 1 )
)
echo Sprawdzanie i aktualizacja struktury bazy...
python -m app.migrate --no-backup
if errorlevel 1 ( echo BLAD aktualizacji bazy - szczegoly powyzej. Kopia sprzed zmian jest w backend\backups & pause & exit /b 1 )

if "%FIRST%"=="1" (
  python -m app.seed --admin-email admin@example.com --generate-password --password-file pierwsze-logowanie.txt --demo >> start.log 2>&1
  if errorlevel 1 ( echo BLAD danych startowych - zobacz start.log & pause & exit /b 1 )
)
if exist pierwsze-logowanie.txt (
  echo.
  type pierwsze-logowanie.txt
  echo Plik z haslem startowym: backend\pierwsze-logowanie.txt - zostanie usuniety po zmianie hasla.
  echo.
)

echo Otworz http://localhost:8000
start "" http://localhost:8000
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
