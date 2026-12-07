# KNOWN ISSUES

Stan: 2026-12-06 (v0.2.0).

| # | Opis | Wpływ | Obejście / plan |
|---|---|---|---|
| KI-01 | Aplikacja testowana automatycznie w Chrome (Linux, tryb headless); brak testów ręcznych na Windows w Chrome/Edge | Możliwe drobne różnice (czcionki interfejsu, skalowanie DPI) | Test ręczny przez Karola; poprawki po zgłoszeniu |
| KI-02 | Firefox/Safari: brak File System Access API – „Zapisz” zawsze pobiera nowy plik zamiast nadpisać | Niewygoda | Używać Chrome/Edge; docelowo wersja desktopowa (Tauri) |
| KI-03 | Symbole mają stały rozmiar na wydruku (ok. 4–5 mm); na gęstych rzutach w małej skali mogą nachodzić na siebie | Czytelność | Skala elementu lub skala symboli projektu z „Zastosuj do wszystkich” (0.2.0) |
| KI-04 | Opisy tekstowe edytuje się w panelu właściwości (brak edycji bezpośrednio na planie) | Wygoda | Edycja w miejscu – po MVP |
| KI-05 | PDF zaszyfrowane hasłem do otwarcia nie są obsługiwane (komunikat o haśle) | Rzadkie | Odszyfrować PDF przed importem; obsługa hasła – po MVP |
| KI-06 | Piony (od 0.2.0) liczone są tylko dla końców tras przyklejonych do symboli | Trasa narysowana bez przyklejenia nie ma pionów | Rysować trasy od portu do portu (przyciąganie do punktów) |
| KI-07 | Etykieta obrysu pomieszczenia stoi w środku ciężkości i może nachodzić na napis architekta | Czytelność | Ukryć warstwę „Pomieszczenia” przy eksporcie; przesuwanie etykiety – później |
| KI-08 | Wierzchołki istniejącej linii/obrysu można przesuwać, ale nie dodawać ani usuwać | Wygoda | Narysować ponownie; dodawanie wierzchołków – później |
