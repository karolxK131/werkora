# ARCHITECTURE – Planer Instalacji

Stan: 2026-12-06, etap 1 (architektura docelowa MVP). Dokument opisuje stan zamierzony; sekcja „Stan implementacji” na końcu mówi, co faktycznie istnieje.

## 1. Założenia

- Jeden samodzielny produkt. Brak backendu, kont, płatności i integracji w MVP.
- **Local-first**: wszystko działa w przeglądarce, także jako zainstalowana aplikacja (PWA) na komputerze i tablecie, offline, bez płatnej infrastruktury. Dane projektu nigdy nie opuszczają komputera użytkownika.
- **Oryginalny PDF jest nienaruszalny**: przechowujemy jego bajty bez zmian (z sumą SHA-256), a wszystkie dane użytkownika żyją w osobnym modelu projektu.
- **Współrzędne względem strony PDF**, nigdy względem ekranu.
- Każda warstwa techniczna (renderer PDF, renderer nakładki, eksport) jest za interfejsem, żeby dało się ją wymienić bez przepisywania modelu.

## 2. Porównanie technologii

### 2.1 Platforma aplikacji

| Opcja | Plusy | Minusy | Ocena |
|---|---|---|---|
| **Web SPA local-first (React + TS + Vite), instalowalna jako PWA (D-23; wcześniej planowany Tauri 2)** | Zero infrastruktury, działa na każdym systemie, najprostsza dystrybucja (plik/URL/PWA), ten sam kod pod desktop | Dostęp do plików przez File System Access API tylko w Chromium (fallback: pobieranie pliku) | **Wybrane** |
| Electron | Pełny dostęp do plików, dojrzały | ~150 MB instalator, wyższe zużycie RAM | Odrzucone na MVP |
| Natywny desktop (Qt/C++, .NET WPF) | Najwyższa wydajność | Wolny rozwój UI, trudne testy e2e, jeden system | Odrzucone |
| Web z backendem (SaaS) | Współdzielenie | Wymaga serwera i kont, poza zakresem | Odrzucone (wykluczone przez zakres) |

### 2.2 Renderowanie PDF

| Biblioteka | Licencja | Jakość / wydajność | Utrzymanie | Ocena |
|---|---|---|---|---|
| **pdf.js (pdfjs-dist 6.x)** | Apache-2.0 | Bardzo dobra dla rysunków wektorowych, renderowanie w Web Workerze, renderowanie wycinków strony | Mozilla, wydania co miesiąc (6.5.438, 11.2026) | **Wybrane** |
| PDFium WASM (@embedpdf/pdfium 2.x) | MIT (+ BSD PDFium) | Silnik Chrome, często szybszy i wierniejszy przy ciężkich PDF z CAD | Aktywne, mniejsza społeczność | **Plan B** za tym samym interfejsem `PdfRenderer` |
| MuPDF.js | AGPL / komercyjna | Najlepsza wydajność | Aktywne | Odrzucone: AGPL blokuje przyszłą komercjalizację |
| Renderowanie po stronie serwera (np. Poppler) | GPL | Dobra | – | Odrzucone: wymaga serwera |

Wydajność dużych rzutów: renderujemy stronę w rozdzielczości dopasowanej do zoomu, a powyżej progu (np. 8 Mpx) tylko widoczne **kafelki** (`transform` + `viewport` pdf.js). Podczas zoomowania pokazujemy przeskalowaną poprzednią bitmapę, potem doostrzamy (debounce). Bitmapy kafelków trzymamy w cache LRU.

### 2.3 Edycja wektorowa (nakładka)

| Opcja | Plusy | Minusy | Ocena |
|---|---|---|---|
| **SVG renderowane przez React, jedna transformacja widoku** | Ostre przy każdym zoomie bez przerysowania, symbole jako SVG = **ta sama geometria w edytorze i w eksporcie PDF**, hit-testing przeglądarki, łatwe testy e2e (elementy w DOM) | Spada wydajność powyżej ~5–10 tys. elementów na stronie | **Wybrane na MVP** |
| Konva (canvas 2D) | Szybkie przy wielu obiektach, warstwy, transformer | Osobna definicja symboli dla eksportu, trudniejsze testy e2e, przerysowanie przy zoomie | Plan B (renderer nakładki za interfejsem) |
| Fabric.js | Dużo gotowych narzędzi edycji | Własny model obiektów miesza się z modelem domeny, cięższe | Odrzucone |
| PixiJS / WebGL | Najszybsze | Tekst i precyzyjne linie trudne, duży koszt implementacji | Odrzucone na MVP |

Typowy rzut mieszkania lub domu to 50–1000 elementów, czyli głęboko w strefie komfortu SVG. Model danych nie zależy od renderera, więc przejście na Konva/canvas to wymiana jednego modułu.

### 2.4 Stan i cofanie

- Własny model domeny w czystym TypeScript (`src/model`), bez zależności od Reacta.
- Magazyn stanu: **Zustand** (mały, bez boilerplate).
- Zmiany modelu wyłącznie przez **komendy** wykonywane przez `immer.produceWithPatches`; historia cofania przechowuje pary łatek (patch / inverse patch). Cofanie działa identycznie dla każdej operacji, także wsadowych (np. przesunięcie 50 elementów = jedna pozycja historii).
- Stan widoku (zoom, przesunięcie, obrót widoku, aktywne narzędzie) jest poza historią i poza plikiem projektu.

### 2.5 Eksport PDF i zestawienia

| Biblioteka | Uwagi | Ocena |
|---|---|---|
| **@cantoo/pdf-lib 2.x** | Utrzymywany fork pdf-lib (MIT), modyfikuje istniejący PDF, rysuje ścieżki SVG wektorowo, osadza czcionki (polskie znaki przez @pdf-lib/fontkit) | **Wybrane** |
| pdf-lib 1.17 | Brak wydań od 2022 | Odrzucone |
| jsPDF | Tworzy nowe PDF, słabo modyfikuje istniejące | Odrzucone |

Eksport: kopiujemy oryginalny dokument, na każdej stronie dopisujemy **nowy strumień treści** z symbolami i liniami jako wektory (oryginalna treść nietknięta), dodajemy legendę i opcjonalnie strony zestawień. Do wyeksportowanego PDF dołączamy `project.json` jako załącznik, żeby plik dało się ponownie otworzyć do edycji w aplikacji. Zestawienia CSV generujemy sami (UTF-8 z BOM, separator `;` dla polskiego Excela).

### 2.6 Plik projektu

- Format **`.planer`** = ZIP (fflate, MIT): `manifest.json`, `project.json`, `sources/<sha256>.pdf` (oryginalne bajty), `versions/<n>.json` (zapisane wersje).
- Autozapis do IndexedDB co kilka sekund po zmianie; jawny zapis do pliku (File System Access API lub pobranie).
- `schemaVersion` + migracje przy odczycie (testowane na plikach wzorcowych).

### 2.7 Testy

Vitest (jednostkowe i integracyjne, jsdom), Playwright (e2e w Chromium, prawdziwe PDF z fixtures), testy wydajności jako osobny projekt Playwright z progami czasowymi. Szczegóły w `TESTING.md`.

## 3. Struktura aplikacji

```
src/
  model/        typy domeny, schemat, migracje, fabryki – czysty TS
  geometry/     macierze, przeliczenia ekran <-> strona <-> PDF, snapping, pomiary
  commands/     komendy edycji (add/move/rotate/delete/...) na immer
  store/        Zustand: dokument + historia, stan widoku, zaznaczenie
  pdf/          PdfRenderer (pdf.js), cache kafelków, ładowanie plików
  symbols/      biblioteka symboli (definicje SVG, kategorie, wyszukiwanie)
  numbering/    reguły automatycznej numeracji
  reports/      zestawienia (czyste funkcje) + eksport CSV/PDF
  io/           zapis/odczyt .planer, autozapis, eksport PDF
  ui/           komponenty: Workspace, Toolbar, LibraryPanel, PropertiesPanel,
                PagesPanel, LayersPanel, ReportsPanel, ContextMenu, Shortcuts
  tools/        narzędzia interakcji (select, place, line, measure, calibrate, pan)
```

Zależności płyną w jedną stronę: `ui → tools → store → commands → model/geometry`. `model`, `geometry`, `numbering`, `reports` nie importują niczego z UI, więc testuje się je czysto jednostkowo.

## 4. Układy współrzędnych

1. **Przestrzeń strony (page space)** – jednostka: punkt PDF (1/72 cala), początek w lewym górnym rogu strony *tak jak strona jest wyświetlana* (z uwzględnieniem jej atrybutu `/Rotate` i przesunięcia CropBox), oś Y w dół. **Tylko w tej przestrzeni zapisujemy dane.**
2. **Przestrzeń widoku (view space)** – piksele CSS w obszarze roboczym. `view = M_view · page`, gdzie `M_view` = skala (zoom) · obrót widoku (0/90/180/270) · przesunięcie. Obrót widoku nie zmienia danych.
3. **Przestrzeń użytkownika PDF (PDF user space)** – oryginalny układ PDF (Y w górę, przed `/Rotate`). Używana tylko przy eksporcie; przeliczenie `page → pdfUser` uwzględnia `/Rotate` i CropBox i jest pokryte testami dla 0/90/180/270.

Wszystkie narzędzia przeliczają zdarzenia myszy przez `M_view⁻¹`, dlatego operacje działają identycznie przy każdym zoomie i obrocie widoku.

## 5. Model danych (MVP)

```ts
Project {
  schemaVersion: 1
  id, name, createdAt, updatedAt
  sources: SourceDocument[]          // PDF-y: id, fileName, sha256, pageCount
  pages: Record<PageKey, PageData>   // PageKey = `${sourceId}:${pageIndex}`
  layers: Layer[]                    // id, name, visible, locked, color
  elements: Record<ElementId, Element>
  order: ElementId[]                 // kolejność rysowania
  circuits: Circuit[]                // id, label ("O1"), name, protection, color
  rooms: Room[]                      // id, name (słownik; później obrysy)
  parameterSets: ParameterSet[]      // własne zestawy parametrów
  numbering: NumberingSettings       // wzorce numeracji per kategoria
  legend: LegendSettings
  versions: VersionMeta[]            // nazwa, data, opis (treść w pliku .planer)
}

PageData { widthPt, heightPt, intrinsicRotation, calibration?: Calibration, legendBox? }

Calibration {
  p1, p2: Point(page space), realLength: number (mm),
  mmPerPt: number, method: 'two-point' | 'declared-scale', note?
}

Element = SymbolElement | LineElement | TextElement | MeasureElement
Base { id, page: PageKey, layerId, locked?, createdAt }

SymbolElement {
  type: 'symbol', symbolId, x, y, rotation (deg), scale,
  number?: string, numberManual: boolean,
  props: { mountingHeightCm?, modules?, supply?, circuitId?, roomId?, notes?, custom: Record<string, string|number|boolean> }
}

LineElement {
  type: 'line', kind: 'auxiliary' | 'connection' | 'route',
  points: Point[], style: { color, width, dash },
  fromElementId?, toElementId?,        // logiczne połączenie punktów
  circuitId?, cableType?, label?,
  lengthOverride?, reserveMm?          // pod przyszłe zestawienia przewodów
}

TextElement { type: 'text', x, y, rotation, text, size }
MeasureElement { type: 'measure', kind: 'distance' | 'area', points: Point[] }
```

Zasady:
- Długości/pola liczone zawsze na żywo z geometrii i kalibracji strony; wynik ma flagę dokładności: `calibrated` (kalibracja dwupunktowa), `declared` (skala wpisana z opisu rysunku – szacunkowa), `none` (brak skali – pokazujemy tylko punkty PDF).
- Linia `auxiliary` nie wchodzi do zestawień; `connection` łączy dwa punkty logicznie (podąża za nimi przy przesuwaniu); `route` to trasa przewodu z długością, obwodem i typem przewodu.
- Numer punktu: `number` + `numberManual`. Automat nadaje numery tylko elementom bez ręcznego numeru; wzorzec per kategoria, np. `G{n}` dla gniazd, `Ł{n}` dla łączników, `L{n}` dla oświetlenia, opcjonalnie z prefiksem obwodu (`O3.{n}`).

## 6. Biblioteka symboli

`SymbolDef { id, trade: 'electrical', category, name, keywords[], svg: { viewBox, body }, anchor, defaultSize (mm na wydruku), countAs, paramSchema }`. Symbole projektujemy sami na bazie konwencji PN-EN 60617-11 (symbole graficzne na planach instalacji) i praktyki polskich projektów; opis konwencji w `SYMBOLS.md`. Branże dodaje się nowym plikiem definicji bez zmian w kodzie edytora.

## 7. Stan implementacji (2026-12-06, v0.1.0 – MVP)

Zrealizowane zgodnie z architekturą powyżej. Odstępstwa i doprecyzowania:
- **Legenda jest elementem** (`LegendElement`), a nie ustawieniem projektu – dzięki temu przesuwa się, zaznacza i cofa jak każdy element; treść jest generowana z projektu (`reports/legend.ts`).
- **Renderowanie PDF**: zamiast siatki kafelków – warstwa bazowa (cała strona, do 4 Mpx) + jedna warstwa detalu renderowana dla widocznego fragmentu w rozdzielczości ekranu (debounce 120 ms, podwójne buforowanie). Prostsze niż kafelki, ograniczona pamięć, ostrość przy każdym zoomie.
- **Eksport PDF**: strony kopiowane do nowego dokumentu (`copyPages`), elementy dopisane wektorowo; tekst rysowany z jawną macierzą (pdf-lib ignoruje opcję `matrix` w `drawText`). Pozycje zweryfikowane testem z pdf.js dla stron z `/Rotate 90` i przesuniętym CropBox.
- **Ponowna edycja z PDF**: wyeksportowany PDF zawiera załącznik `projekt.planer`; otwarcie takiego PDF proponuje otwarcie projektu.
- **Czcionka eksportu**: Liberation Sans (SIL OFL 1.1, metryki zgodne z Arial, którego używa edytor), osadzana w całości (patrz TECHNICAL_DEBT TD-01).
- Moduły: `src/model` (typy, migracje), `geometry` (macierze, widok, przestrzeń PDF, trafienia, przyciąganie, pomiary), `commands`, `store` (edytor, historia, stan przejściowy), `pdf`, `symbols`, `numbering`, `reports` (zestawienia, CSV, legenda), `io` (format .planer, autozapis, eksport PDF), `tools` (zaznaczanie, wstawianie, linie, pomiary, kalibracja, opisy), `ui`.

## 8. Etap 12 (v0.2.0) – pomieszczenia, piony, materiały

- `model/types.ts`: `RoomElement` (obrys), `Room.heightCm`, `SymbolProps.roomManual`, `LineElement.routeHeightCm`, `ProjectSettings` (`routeHeightCm`, `endReserveCm`, `cableWastePercent`, `symbolScale`). Schemat v2, migracja w `model/migrate.ts`.
- `commands/rooms.ts`: pomieszczenie dla symbolu (środek obrysu symbolu → punkt wstawienia → najbliższy obrys w tolerancji 12 pt; przy zagnieżdżeniu najmniejszy). `reassignRooms` wywoływane z `addElements`, `deleteElements`, `moveElements`, `rotateElements`, `setRotation`, `setScale`, `updateElement` (punkty obrysu) i `moveVertex`. Automat zarządza tylko pomieszczeniami, które mają obrys.
- `geometry/symbolGeom.ts`: `symbolMatrix` wydzielone z komend (unika cyklu importów).
- `reports/summary.ts`: `RouteRow.verticalM`, zapas = końce + ręczny, `RoomRow.areaM2`, `MaterialRow[]`.
- Narzędzie `room` (`tools/room.ts`), widok `ui/RoomView.tsx` (obrysy pod pozostałymi elementami), panel `ui/RoomProps.tsx` (pomieszczenie + ustawienia projektu), uchwyty wierzchołków w `tools/handles.ts` / `tools/select.ts`.

## 9. Komputer i tablet – aplikacja instalowalna (v0.3.0)

- **PWA**: `public/manifest.webmanifest` (nazwa, ikony z `public/icons`, `display: standalone`, `file_handlers` dla .planer/.pdf/.jpg/.png), `src/pwa/pwa.ts` (rejestracja service workera tylko w buildzie produkcyjnym, przycisk „Zainstaluj” z `beforeinstallprompt`, baner nowej wersji, `launchQueue` – pliki otwarte z systemu trafiają do `openFiles`).
- **Service worker** generowany przy `npm run build` przez `scripts/pwa-plugin.mjs` z szablonu `scripts/sw-template.js`: lista wszystkich plików z `dist/` + wersja = skrót ich treści. Strategia: wszystko z pamięci podręcznej (cache-first), nawigacja zawsze na `index.html`. Nowa wersja czeka na „Odśwież” (komunikat `skip-waiting`), stare pamięci są usuwane przy aktywacji. Projekty nie przechodzą przez service worker (IndexedDB + pliki).
- **Dotyk i pióro** (`src/ui/InteractionLayer.tsx`): śledzenie palców po `pointerId`; dwa palce – szczypanie (`zoomBy` wokół środka) + przesuwanie; pierwszy palec jest wstrzymywany 90 ms, żeby drugi zdążył zamienić stuknięcie w gest; przytrzymanie 550 ms – menu kontekstowe; podwójne stuknięcie – `dblclick` narzędzia. `src/tools/pointer.ts` podaje mnożnik tolerancji (`slop()`) dla trafień, uchwytów, progu przeciągania i przyciągania.
- **Układ tabletu** (CSS, ≤ 1180 px): panele boczne jako wysuwane szuflady w tej samej komórce siatki co plan, jeden przewijany rząd narzędzi; `@media (pointer: coarse)` – cele dotyku ≥ 40–44 px.
- **Zdjęcia** (`src/io/imageImport.ts`): `createImageBitmap` (orientacja EXIF) → canvas (białe tło, max 6000 px) → JPEG 0,9 lub PNG → jednostronicowy PDF (@cantoo/pdf-lib) → zwykły `importPdf` (D-25).
