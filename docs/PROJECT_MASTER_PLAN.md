# PROJECT MASTER PLAN – Planer Instalacji

Nazwa robocza: **Planer Instalacji**. Samodzielny program do projektowania instalacji (w MVP elektrycznych) na istniejących rzutach budowlanych w PDF.
Stan dokumentu: 2026-12-06 – **MVP (v0.1.0) zrealizowane**, czeka na test ręczny i akceptację Karola.

## 1. Analiza środowiska (etap 1)

| Obszar | Ustalenia |
|---|---|
| Repozytoria | `karolxK131/wyceny` (ESTIMATE) i `karolxK131/kadry-czas` (TIME) – aplikacje FastAPI + React/Mantine. Nowe, puste repo `karolxK131/planer-instalacji` na ten produkt. |
| Istniejący kod edytora planów | **Brak.** Przeszukano wszystkie gałęzie obu repo. Jedyne trafienia: `wyceny/backend/app/exports/pdf.py` (generator oferty PDF w reportlab) i `wyceny/frontend/src/pages/ProjectEditor.tsx` (formularz pozycji wyceny). Nie dotyczą rzutów ani grafiki wektorowej, więc nie ma czego audytować ani przenosić. Zgodnie z zakresem nie integrujemy się z tymi aplikacjami. |
| Narzędzia | Node 22/24, npm, Playwright z Chromium dostępne w środowisku budowania. Komputer Karola: Windows x64. |
| Infrastruktura | Brak i niepotrzebna: aplikacja local-first, bez serwera. GitHub Actions (darmowe minuty dla repo prywatnego) na CI. |

Wniosek: projekt startuje od zera, bez długu technicznego do spłacenia.

## 2. Rekomendowany stack (uzasadnienie w ARCHITECTURE.md §2, decyzje w DECISIONS.md)

- **Przeglądarka (Chromium) local-first, instalowalna jako aplikacja (PWA) na komputerze i tablecie (D-23, zamiast wcześniej planowanego Tauri 2).**
- React 19 + TypeScript + Vite, Zustand + immer (komendy z łatkami do cofania).
- pdf.js 6.x do renderowania (plan B: PDFium WASM za tym samym interfejsem).
- Nakładka edycyjna w SVG (plan B: canvas/Konva).
- @cantoo/pdf-lib + fontkit do eksportu PDF, własny CSV, fflate do pliku `.planer`.
- Vitest + Testing Library + Playwright.

## 3. Zakres MVP i kolejne wersje

### MVP (v0.1–v1.0)
1. Import PDF (wielostronicowe), miniatury stron, przełączanie stron.
2. Widok: zoom (kółko, przyciski, do kursora), przesuwanie, dopasuj do okna/szerokości, obrót widoku, ostre renderowanie przy dużym zoomie (kafelki), duże dokumenty.
3. Edytor: wstawianie symboli kliknięciem i przeciąganiem, zaznaczanie (klik, Shift, ramka), przesuwanie, obrót (15°/90°, dowolny), skala, kopiuj/wklej/duplikuj, usuń, cofnij/ponów, siatka i przyciąganie, precyzyjne pozycjonowanie (strzałki, pola X/Y w panelu).
4. Biblioteka symboli elektrycznych (ok. 35 symboli, kategorie, wyszukiwarka).
5. Właściwości elementów, własne zestawy parametrów, automatyczna i ręczna numeracja.
6. Linie: pomocnicze, połączenia (przyklejone do punktów), trasy z obwodem i typem przewodu; styl i kolor; legenda.
7. Kalibracja skali (dwa punkty lub skala deklarowana), pomiar odległości, długości trasy, powierzchni, z oznaczeniem dokładności.
8. Zestawienia na żywo (typy, pomieszczenia, obwody, trasy), eksport CSV i PDF.
9. Zapis/odczyt `.planer`, autozapis, wersje, eksport gotowego PDF (wektorowo, z legendą, z danymi do ponownej edycji).
10. UI w stylu CAD: pasek narzędzi, panele (biblioteka, właściwości, strony, warstwy, zestawienia), skróty, menu kontekstowe.

### v1.x (po MVP)
- ~~Wersja desktopowa Windows (Tauri)~~ → aplikacja instalowalna PWA na komputer i tablet, skojarzenie plików `.planer` (0.3.0).
- Obrysy pomieszczeń i automatyczne przypisanie punktów do pomieszczeń.
- Długości przewodów z zapasami i wysokościami (pion do puszki), zestawienie materiałów.
- Szablony projektów, własne symbole użytkownika (import SVG), style wydruku.
- Kolejne branże: niskoprądowe (LAN, TV, alarm), oświetlenie awaryjne, potem woda/kanalizacja/CO.

### v2+
- Wspomagane prowadzenie tras, wykrywanie ścian z PDF wektorowego, import DXF, porównywanie rewizji rzutu, praca zespołowa, ewentualna komercjalizacja i integracja z ekosystemem.

## 4. Etapy i harmonogram

**Stan 2026-12-06:** etapy 1–11 zrealizowane w wersji MVP (0.1.0). Etap 12 (0.2.0): pomieszczenia z obrysem i automatycznym przypisaniem, piony przewodów, zestawienie materiałów, skala symboli projektu, edycja wierzchołków. Kolejny krok: test ręczny Karola na prawdziwych rzutach, poprawki, potem v1.x (desktop Tauri, piony przewodów, pomieszczenia z obrysem).

Szacunki w dniach pracy agenta, przy założeniu pracy ciągłej; każdy etap kończy się raportem i PR do przeglądu.

| Etap | Zakres | Szac. | Wynik |
|---|---|---|---|
| 1 | Audyt, architektura, plan, dokumentacja | 0,5 | ten dokument |
| 2 | Szkielet (Vite/React/TS, lint, Vitest, Playwright, CI), import i widok PDF | 2 | przeglądarka PDF z zoomem, obrotem, stronami |
| 3 | Model, komendy, historia, edytor (zaznaczanie, przesuwanie, obrót, schowek, siatka) | 3 | edycja elementów niezależna od zoomu |
| 4 | Biblioteka symboli elektrycznych + SYMBOLS.md | 1,5 | ~35 symboli w kategoriach |
| 5 | Właściwości, parametry, numeracja | 1,5 | panel właściwości, auto-numeracja |
| 6 | Linie, połączenia, trasy, legenda | 2 | narzędzia linii |
| 7 | Kalibracja i pomiary | 1,5 | skala i pomiary z oznaczeniem dokładności |
| 8 | Zestawienia + CSV/PDF | 1,5 | panel zestawień |
| 9 | Zapis/odczyt, autozapis, wersje, eksport PDF | 2 | pełny cykl pracy |
| 10 | UX/UI dopracowanie, skróty, menu kontekstowe, warstwy | 1,5 | |
| 11 | Testy e2e, wydajność, stabilizacja, MVP 1.0 | 2 | MVP gotowe wg §6 |

Razem ok. 19 dni pracy do MVP. Kolejność etapów 3–9 można częściowo przeplatać; zawsze zaczynam od modelu i testów, potem UI.

## 5. Ryzyka

| # | Ryzyko | Wpływ | Mitygacja |
|---|---|---|---|
| R1 | Ciężkie PDF z CAD (setki tysięcy ścieżek, rastry 600 dpi) renderują się wolno | Wysoki | Renderowanie w Workerze, kafelki, cache, progresywne doostrzanie; plan B PDFium WASM; testy wydajności na dużych plikach |
| R2 | Pomyłka w przeliczeniu współrzędnych przy `/Rotate`, CropBox lub obrocie widoku | Wysoki | Jedna tabela przekształceń w `geometry/`, testy dla 0/90/180/270 i niezerowych CropBox, test „round-trip” edytor → eksport → render |
| R3 | PDF bez skali, ze skalą niejednolitą lub skanem krzywo | Średni | Kalibracja per strona, flagi dokładności (dokładny / szacunkowy / brak), ostrzeżenia w zestawieniach |
| R4 | Symbole niezgodne z praktyką polskich projektantów | Średni | Konwencja oparta o PN-EN 60617-11, dokument SYMBOLS.md do weryfikacji przez elektryka (Karol), łatwa podmiana definicji |
| R5 | Wydajność nakładki SVG przy tysiącach elementów | Średni | Culling poza widokiem, memoizacja, test 5000 elementów; plan B renderer canvas |
| R6 | Ograniczenia przeglądarki w zapisie plików (Firefox/Safari bez File System Access API) | Niski | Oficjalnie wspieramy Chrome/Edge; fallback pobierania; zainstalowana aplikacja w Chrome/Edge zapisuje bezpośrednio do pliku |
| R7 | Utrata pracy (zamknięta karta, awaria) | Wysoki | Autozapis do IndexedDB, odzyskiwanie przy starcie, wersje w pliku |
| R8 | Polskie znaki w eksporcie PDF | Średni | Osadzona czcionka (Noto Sans/DejaVu, licencje OFL/wolne) przez fontkit, test eksportu z „ąćęłńóśźż” |
| R9 | PDF zaszyfrowane lub uszkodzone | Niski | Czytelny komunikat, obsługa hasła do odczytu w pdf.js; eksport tylko jeśli pdf-lib potrafi dokument zapisać |
| R10 | Rozrost zakresu (CAD-owe funkcje) | Średni | Trzymanie się definicji MVP, lista „po MVP” |

## 6. Kryteria akceptacji MVP

MVP jest gotowe, gdy każdy punkt poniżej działa i ma test automatyczny (e2e w Playwright, chyba że zaznaczono inaczej):

1. Aplikacja otwiera się w Chrome/Edge bez błędów w konsoli.
2. Import PDF 1- i wielostronicowego (przeciągnięcie pliku i przycisk); oryginalne bajty zachowane (test: SHA-256 źródła w pliku `.planer` = SHA-256 wejścia).
3. Przeglądanie: zoom 10–3200%, przesuwanie, dopasowanie, obrót widoku, przełączanie stron; tekst rzutu ostry przy 800% (test wizualny porównujący z referencją).
4. Dodanie symbolu z biblioteki kliknięciem i przeciąganiem; pozycja w przestrzeni strony identyczna (±0,01 pt) przy zoomie 25%, 100%, 400% i każdym obrocie widoku.
5. Przesuwanie (mysz, strzałki, pola X/Y), obrót (skrót R, pole kąta) pojedynczo i grupowo.
6. Edycja właściwości w panelu, własny zestaw parametrów.
7. Numeracja automatyczna według kategorii, ręczna zmiana numeru nie jest nadpisywana, ponowne przenumerowanie na żądanie.
8. Rysowanie linii pomocniczej, połączenia między punktami (podąża przy przesunięciu) i trasy z obwodem.
9. Zapis projektu do pliku `.planer`.
10. Ponowne otwarcie: projekt identyczny (test głębokiej równości modelu), cofanie zaczyna się od czystej historii.
11. Zestawienie: liczby według typów, pomieszczeń i obwodów zgodne ze stanem planu; aktualizacja po każdej zmianie; eksport CSV i PDF.
12. Eksport PDF: oryginalna treść nienaruszona, symbole w poprawnym miejscu i orientacji (test: render eksportu vs render edytora, różnica pozycji < 0,5 pt), legenda, polskie znaki, plik da się ponownie otworzyć do edycji.
13. Cofnij/ponów działa dla każdej operacji z punktów 4–8 (test jednostkowy na każdą komendę + e2e scenariusz).
14. Wydajność: PDF 50 stron A1 otwiera pierwszą stronę < 3 s; 2000 symboli na stronie, przesuwanie widoku ≥ 30 FPS na typowym laptopie (test wydajności z progiem).
15. Żaden test nie jest wyłączony ani pominięty.

## 7. Pytania do Karola (nie blokują pracy)

- Czy masz przykładowe rzuty PDF od architektów (różne programy: ArchiCAD, AutoCAD, Revit, skany), które mogę użyć do testów? Wrzuć je do wątku; nie trafią do repo bez Twojej zgody.
- Jaką konwencję oznaczeń stosujesz w praktyce (numeracja punktów, oznaczenia obwodów)? Domyślnie przyjmuję opisaną w SYMBOLS.md.
