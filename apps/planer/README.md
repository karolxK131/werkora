# Planer Instalacji

Samodzielny program do projektowania instalacji elektrycznych na rzutach budowlanych w PDF: import planu, symbole, numeracja, trasy, pomiary, zestawienia i eksport gotowego PDF. Działa lokalnie w przeglądarce (Chrome/Edge) albo jako zainstalowana aplikacja na komputerze i tablecie, także bez internetu – pliki nie opuszczają urządzenia.

## Uruchomienie
```
npm install
npm run dev        # http://localhost:5173
npm run build      # wersja do dystrybucji w dist/ (statyczne pliki + service worker)
npm run preview    # podgląd wersji z dist/ na http://localhost:4173
npm run icons      # ponowne wygenerowanie ikon PNG z public/icons/*.svg
```

## Instalacja jako aplikacja (komputer i tablet)
- **Komputer (Chrome/Edge):** otwórz adres programu i kliknij „Zainstaluj” w nagłówku (albo ikonę instalacji w pasku adresu). Planer dostaje ikonę na pulpicie i w menu Start, otwiera się we własnym oknie, działa bez internetu, a pliki `.planer` można otwierać „Otwórz za pomocą → Planer Instalacji”.
- **Tablet z Androidem (Chrome):** menu ⋮ → „Zainstaluj aplikację”.
- **iPad (Safari):** Udostępnij → „Do ekranu początkowego”.
- Bez hostingu, tylko na tym komputerze: `npm run build && npm run preview`, otwórz http://localhost:4173 i zainstaluj – potem program uruchamia się z ikony nawet bez działającego `npm`.

Na tablecie: dwa palce powiększają i przesuwają plan, jeden palec na pustym miejscu przesuwa widok, przytrzymanie otwiera menu, podwójne stuknięcie kończy trasę. Panele boczne otwierają przyciski w rogach nagłówka.

## Jak pracować
1. **Otwórz** (Ctrl+O) albo przeciągnij PDF z rzutem, zdjęcie lub skan (JPG, PNG) na okno. Można dodać kilka plików do jednego projektu – każdy jest osobną stroną. Na zdjęciu koniecznie skalibruj skalę na znanym wymiarze.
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
