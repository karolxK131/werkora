# TECHNICAL DEBT

Stan: 2026-12-06 (v0.1.0).

| ID | Opis | Powód zaciągnięcia | Plan spłaty |
|---|---|---|---|
| TD-01 | Czcionki w eksporcie PDF osadzane w całości (+ok. 0,8 MB na plik) | Subsetting w @pdf-lib/fontkit zgłasza błąd dla Liberation Sans | Sprawdzić nowszy fontkit lub inną czcionkę z działającym subsettingiem; test „rozmiar eksportu < X MB” |
| TD-02 | Moduł eksportu (pdf-lib + fontkit) ma ok. 1,3 MB (590 kB gzip) | Biblioteki PDF są duże | Już ładowany leniwie przy pierwszym eksporcie; ewentualnie Web Worker |
| TD-03 | Stan narzędzi rysowania (punkty polilinii, połączenie w toku) trzymany w zmiennych modułów | Szybka implementacja | Przenieść do `store/transient` dla pełnej testowalności jednostkowej narzędzi |
| TD-04 | Testy e2e używają punktów `__planer` / `__planerPageToScreen` na `window` | Asercje na modelu i precyzyjne klikanie w punkty strony | Zostawić (tylko do diagnostyki), ewentualnie ukryć za flagą builda testowego |
| TD-05 | Nakładka SVG renderuje wszystkie elementy strony (bez cullingu) | Wystarczająca wydajność (2000 symboli ≈ 60 FPS lokalnie; na runnerze CI ~28–30 FPS przed 0.2.1, przesuwanie korzysta teraz z warstwy kompozytora) | Culling poza widokiem lub renderer canvas, jeśli pojawią się rzuty z >5000 elementów |
