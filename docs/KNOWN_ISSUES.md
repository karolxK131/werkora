# KNOWN ISSUES

Stan: 2026-12-06 (v0.1.0).

| # | Opis | Wpływ | Obejście / plan |
|---|---|---|---|
| KI-01 | Aplikacja testowana automatycznie w Chrome (Linux, tryb headless); brak testów ręcznych na Windows w Chrome/Edge | Możliwe drobne różnice (czcionki interfejsu, skalowanie DPI) | Test ręczny przez Karola; poprawki po zgłoszeniu |
| KI-02 | Firefox/Safari: brak File System Access API – „Zapisz” zawsze pobiera nowy plik zamiast nadpisać | Niewygoda | Używać Chrome/Edge; docelowo wersja desktopowa (Tauri) |
| KI-03 | Symbole mają stały rozmiar na wydruku (ok. 4–5 mm); na gęstych rzutach w małej skali mogą nachodzić na siebie | Czytelność | Skala elementu (uchwyt, pole „Skala”); planowana globalna skala symboli projektu |
| KI-04 | Opisy tekstowe edytuje się w panelu właściwości (brak edycji bezpośrednio na planie) | Wygoda | Edycja w miejscu – po MVP |
| KI-05 | PDF zaszyfrowane hasłem do otwarcia nie są obsługiwane (komunikat o haśle) | Rzadkie | Odszyfrować PDF przed importem; obsługa hasła – po MVP |
| KI-06 | Długość trasy to długość narysowanej linii w rzucie (bez pionów do puszek); zapas trzeba wpisać ręcznie | Zestawienie przewodów zaniżone o piony | Automatyczne doliczanie pionów z wysokości montażu – v1.x |
