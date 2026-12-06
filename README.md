# Planer Instalacji

Samodzielny program do projektowania instalacji elektrycznych na rzutach budowlanych w PDF: import planu, symbole, numeracja, trasy, pomiary, zestawienia i eksport gotowego PDF. Działa lokalnie w przeglądarce (Chrome/Edge), bez serwera – pliki nie opuszczają komputera.

## Uruchomienie
```
npm install
npm run dev        # http://localhost:5173
npm run build      # wersja do dystrybucji w dist/ (statyczne pliki)
```

## Jak pracować
1. **Otwórz** (Ctrl+O) albo przeciągnij PDF z rzutem na okno. Można dodać kilka PDF do jednego projektu.
2. Ustaw **skalę strony**: panel Właściwości (nic nie zaznaczone) → „Kalibruj (2 punkty)” i wskaż odcinek o znanej długości, albo wpisz skalę z opisu (1:50 – wynik szacunkowy).
3. Wybierz symbol w **Bibliotece** i klikaj na planie (R obraca wstawiany symbol, Esc kończy) albo przeciągnij symbol na plan.
4. Zaznacz punkt i uzupełnij **właściwości**: numer, wysokość, obwód (np. O3), pomieszczenie, uwagi.
5. Rysuj **trasy** (T) od punktu do punktu, **połączenia** (C) między dwoma symbolami, **linie pomocnicze** (L), **opisy** (O), **pomiary** (M, P).
6. Narysuj **obrysy pomieszczeń** (U): punkty w środku dostaną pomieszczenie automatycznie, a zestawienie pokaże powierzchnie. W ustawieniach projektu (Właściwości, nic nie zaznaczone) ustaw wysokość prowadzenia tras, zapas i naddatek – długości przewodów obejmą piony do puszek. Kształt linii i obrysu zmienisz, przeciągając wierzchołki.
7. Wstaw **legendę**, sprawdź **Zestawienie** (prawy panel), wyeksportuj CSV/PDF.
8. **Zapisz** (Ctrl+S) projekt `.planer`, zapisuj **wersje**, a na koniec **Eksport PDF** (Ctrl+Shift+E).

Pełna lista skrótów: F1 w programie.

## Dokumentacja
[PROJECT_MASTER_PLAN](docs/PROJECT_MASTER_PLAN.md) · [ARCHITECTURE](docs/ARCHITECTURE.md) · [DECISIONS](docs/DECISIONS.md) · [SYMBOLS](docs/SYMBOLS.md) · [TESTING](docs/TESTING.md) · [KNOWN_ISSUES](docs/KNOWN_ISSUES.md) · [TECHNICAL_DEBT](docs/TECHNICAL_DEBT.md) · [CHANGELOG](docs/CHANGELOG.md)

Czcionka eksportu: Liberation Sans (SIL Open Font License 1.1) – `public/fonts/`.
