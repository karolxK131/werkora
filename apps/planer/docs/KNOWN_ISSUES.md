# KNOWN ISSUES

Stan: 2026-12-08 (v0.3.0).

| # | Opis | Wpływ | Obejście / plan |
|---|---|---|---|
| KI-01 | Aplikacja testowana automatycznie w Chrome (Linux, tryb headless); brak testów ręcznych na Windows w Chrome/Edge | Możliwe drobne różnice (czcionki interfejsu, skalowanie DPI) | Test ręczny przez Karola; poprawki po zgłoszeniu |
| KI-02 | Firefox/Safari: brak File System Access API – „Zapisz” zawsze pobiera nowy plik zamiast nadpisać | Niewygoda | Używać Chrome/Edge (także jako zainstalowanej aplikacji). Na iPadzie (Safari) zapis zawsze jako pobranie do „Pliki” |
| KI-03 | Symbole mają stały rozmiar na wydruku (ok. 4–5 mm); na gęstych rzutach w małej skali mogą nachodzić na siebie | Czytelność | Skala elementu lub skala symboli projektu z „Zastosuj do wszystkich” (0.2.0) |
| KI-04 | Opisy tekstowe edytuje się w panelu właściwości (brak edycji bezpośrednio na planie) | Wygoda | Edycja w miejscu – po MVP |
| KI-05 | PDF zaszyfrowane hasłem do otwarcia nie są obsługiwane (komunikat o haśle) | Rzadkie | Odszyfrować PDF przed importem; obsługa hasła – po MVP |
| KI-06 | Piony (od 0.2.0) liczone są tylko dla końców tras przyklejonych do symboli | Trasa narysowana bez przyklejenia nie ma pionów | Rysować trasy od portu do portu (przyciąganie do punktów) |
| KI-07 | Etykieta obrysu pomieszczenia stoi w środku ciężkości i może nachodzić na napis architekta | Czytelność | Ukryć warstwę „Pomieszczenia” przy eksporcie; przesuwanie etykiety – później |
| KI-08 | Wierzchołki istniejącej linii/obrysu można przesuwać, ale nie dodawać ani usuwać | Wygoda | Narysować ponownie; dodawanie wierzchołków – później |
| KI-09 | Zdjęcia HEIC z iPhone/iPada nie są obsługiwane bezpośrednio | Przy wyborze z galerii iPadOS zwykle sam zamienia je na JPG | Wybierać zdjęcie przez „Otwórz” (konwersja systemowa) albo ustawić aparat na „Najbardziej zgodne” |
| KI-10 | Zdjęcie ściany zrobione pod kątem ma zniekształconą perspektywę – kalibracja jest dokładna tylko w płaszczyźnie i kierunku zmierzonego odcinka | Dokładność długości | Fotografować na wprost; prostowanie perspektywy – planowane |
| KI-11 | Otwieranie plików z systemu („Otwórz za pomocą”) i przycisk „Zainstaluj” działają w Chrome/Edge; na iPadzie instalacja przez Udostępnij → „Do ekranu początkowego” | Wygoda | Chrome/Edge na komputerze i Androidzie |
| KI-12 | Zaznaczanie ramką palcem niedostępne (palec przesuwa widok); działa myszą i piórem | Wygoda | Zaznaczać po kolei stuknięciami z Shift (klawiatura) albo piórem |
| KI-13 | Testy dotyku są automatyczne (emulacja w Chrome); brak testów na prawdziwym tablecie | Możliwe różnice w gestach | Test ręczny Karola na tablecie |
