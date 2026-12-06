# DECISIONS – rejestr decyzji

Format: ID, data, decyzja, uzasadnienie, alternatywy, status.

| ID | Data | Decyzja | Uzasadnienie | Odrzucone alternatywy | Status |
|---|---|---|---|---|---|
| D-01 | 2026-12-06 | Osobne prywatne repo `karolxK131/planer-instalacji`, start od zera | W istniejących repo brak kodu edytora planów; produkt samodzielny | Kod w repo wyceny | Zatwierdzone przez Karola |
| D-02 | 2026-12-06 | Aplikacja local-first w przeglądarce (Chrome/Edge), później desktop Windows przez Tauri 2 z tego samego kodu | Zero infrastruktury, dane zostają u użytkownika, szybki rozwój i testy, jeden kod | Electron (ciężki), natywny desktop (wolny rozwój), SaaS (poza zakresem) | Rekomendacja, przedstawiona Karolowi |
| D-03 | 2026-12-06 | React 19 + TypeScript + Vite | Dojrzały ekosystem, testowalność, ta sama technologia co w innych projektach Karola (łatwiejsze utrzymanie) | Svelte, Vue, Angular | Przyjęte |
| D-04 | 2026-12-06 | Renderowanie PDF: pdf.js (pdfjs-dist 6.x), za interfejsem `PdfRenderer` | Apache-2.0, aktywnie rozwijany, Worker, renderowanie wycinków | PDFium WASM (plan B), MuPDF.js (AGPL – blokuje komercjalizację) | Przyjęte |
| D-05 | 2026-12-06 | Nakładka edycyjna w SVG | Ostrość przy każdym zoomie, wspólne definicje symboli z eksportem PDF, łatwe testy | Konva (plan B), Fabric.js, WebGL | Przyjęte |
| D-06 | 2026-12-06 | Stan: Zustand + komendy na immer z łatkami (undo/redo) | Jednolite cofanie dla wszystkich operacji, operacje wsadowe | Redux Toolkit, ręczne komendy z inwersją | Przyjęte |
| D-07 | 2026-12-06 | Współrzędne w przestrzeni strony (pt, początek lewy górny, z /Rotate strony) | Niezależność od ekranu, zoomu i obrotu widoku | Współrzędne ekranowe, znormalizowane 0..1 (gubią proporcje i skalę) | Przyjęte |
| D-08 | 2026-12-06 | Eksport PDF: @cantoo/pdf-lib + @pdf-lib/fontkit; nowe strumienie treści na oryginalnych stronach + załącznik project.json | MIT, utrzymywany fork, oryginał nienaruszony, możliwa ponowna edycja | pdf-lib 1.17 (porzucony od 2022), jsPDF | Przyjęte |
| D-09 | 2026-12-06 | Plik projektu `.planer` = ZIP (fflate): manifest, project.json, oryginalne PDF, wersje | Jeden plik do przenoszenia, oryginał bajt w bajt, migracje schematu | Osobne pliki JSON + PDF, baza SQLite | Przyjęte |
| D-10 | 2026-12-06 | Symbole własne, oparte o konwencję PN-EN 60617-11 | Spójny system, brak problemów licencyjnych | Kopiowanie symboli z internetu | Przyjęte, do weryfikacji przez Karola |
| D-11 | 2026-12-06 | Bez biblioteki komponentów UI (własne lekkie komponenty + CSS) | Interfejs w stylu CAD (gęsty, ciemny), mniej zależności, pełna kontrola nad zdarzeniami wskaźnika | Mantine, MUI | Przyjęte |
| D-12 | 2026-12-06 | Legenda jako element planu generujący treść z projektu | Przesuwanie/cofanie/zaznaczanie bez osobnej logiki, zawsze aktualna | Legenda jako osobna strona lub stały blok | Przyjęte |
| D-13 | 2026-12-06 | Wyeksportowany PDF zawiera plik projektu jako załącznik | Spełnia wymóg „nie spłaszczać danych” – z samego PDF da się wrócić do edycji | Tylko osobny plik .planer | Przyjęte (opcja w oknie eksportu) |
| D-14 | 2026-12-06 | Czcionka Liberation Sans (OFL) dla PDF | Polskie znaki, licencja pozwala na osadzanie i komercjalizację, metryki jak Arial | DejaVu Sans, Noto Sans | Przyjęte |
| D-15 | 2026-12-06 | Warstwa detalu zamiast siatki kafelków | Mniej kodu, ten sam efekt dla jednego widoku; kafelki można dodać przy problemach z wydajnością | Siatka kafelków z cache LRU | Przyjęte |
| D-16 | 2026-12-06 | Testy wydajności jako osobny projekt Playwright (`npm run e2e:perf`), uruchamiany sekwencyjnie | Stabilne pomiary bez wpływu równoległych testów | Wspólny przebieg | Przyjęte |
