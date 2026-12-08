# CHANGELOG

Format wg Keep a Changelog, wersjonowanie SemVer.

## [Unreleased] – UX i paleta „Grafit z bursztynem”
### Changed
- Jasny motyw w palecie „Grafit z bursztynem”: tło #FAFAF9, nagłówki #374151, akcent #D97706 (przycisk główny #B45309 dla kontrastu białego tekstu). Kontrast sprawdza `npm run check:contrast`.
- Ikony SVG zamiast emoji/znaków Unicode na pasku narzędzi i w panelu warstw; przyciski z nazwami dla czytników ekranu.
- Stan „włączony” (narzędzia, przyciąganie) odróżniony od akcji głównej; „Eksport PDF” jako akcja główna.
- Pasek stanu pokazuje aktywne narzędzie i podpowiedź, co dalej.
### Added
- Karta startowa z przyciskiem „Otwórz plik…” i czterema krokami pracy.
- Widoczny fokus klawiatury, podpis grupy „Przyciąganie”, napis przy przeciąganiu pliku.
### Fixed
- Na pustym obszarze roboczym warstwa interakcji przykrywała treść ekranu startowego.
- Szczegóły i lista „na później”: docs/UX_REVIEW.md.

## [0.2.1] – 2026-12-07
### Fixed
- Płynniejsze przesuwanie widoku z dużą liczbą elementów: na czas samego przesuwania warstwa strony jest warstwą kompozytora (`will-change: transform`), po 200 ms bezruchu wraca ostre rysowanie. Przy CPU spowolnionym 6× z 11 do 18–20 FPS; test wydajności na CI spadał do ~28 FPS (próg 30).
- Testy wydajności uruchamiane bez śledzenia Playwright (zawyżało czasy klatek).

## [0.2.0] – 2026-12-06 – Etap 12: pomieszczenia, piony, materiały
### Added
- Obrysy pomieszczeń (narzędzie ⌂, skrót U): nazwa, wysokość, powierzchnia i obwód z kalibracji; kolor pomieszczenia; warstwa „Pomieszczenia”; obrysy w eksporcie PDF.
- Automatyczne przypisanie punktów do pomieszczeń z obrysów (przy wstawianiu, przesuwaniu, zmianie kształtu i usuwaniu obrysu); ręczny wybór pomieszczenia ma pierwszeństwo, wyczyszczenie pola wraca do automatu.
- Długości przewodów z pionami: wysokość prowadzenia tras (projekt i pojedyncza trasa) kontra wysokość montażu punktów; zapas na podłączonych końcach; ostrzeżenie o punktach bez wysokości.
- Zestawienie materiałów: przewody z naddatkiem (zaokrąglone w górę do metra), puszki podtynkowe wg modułów, osprzęt; powierzchnie pomieszczeń; nowe kolumny w CSV i PDF.
- Ustawienia projektu (panel Właściwości, nic nie zaznaczone): wysokość tras, zapas na końcach, naddatek, skala symboli z przyciskiem „Zastosuj do wszystkich symboli”.
- Edycja kształtu: przeciąganie wierzchołków linii, tras (koniec przykleja się do portu symbolu lub odkleja), pomiarów i obrysów.
### Changed
- Schemat projektu v2 (migracja v1 → v2 automatyczna przy otwarciu: ustawienia domyślne i warstwa pomieszczeń).
- Testy: 74 jednostkowe/integracyjne, 32 e2e + 2 wydajnościowe.

## [0.1.0] – 2026-12-06 – MVP
### Added
- Import PDF (wielostronicowe, wiele plików w projekcie), miniatury stron, przełączanie stron, zoom do kursora 5–6400%, przesuwanie, dopasowanie do strony/szerokości, obrót widoku, ostre renderowanie przy dużym zoomie.
- Edytor: wstawianie symboli kliknięciem i przeciąganiem z biblioteki, zaznaczanie (klik, Shift, ramka okno/przecięcie, Ctrl+A), przesuwanie z przyciąganiem do siatki i punktów, obrót (R, [ ], uchwyt), skala (uchwyt, pole), kopiuj/wytnij/wklej/duplikuj, usuwanie, cofnij/ponów (500 kroków), strzałki do precyzyjnego przesuwania, pola X/Y.
- Biblioteka 50 symboli elektrycznych w 8 kategoriach z wyszukiwarką (bez polskich znaków).
- Właściwości punktów: numer (auto/ręczny), wysokość montażu, liczba modułów, zasilanie, obwód, pomieszczenie, uwagi, parametry dodatkowe; przenumerowanie z zachowaniem numerów ręcznych.
- Linie pomocnicze, trasy przewodów (przyklejone do symboli, obwód, typ przewodu, zapas), połączenia logiczne, opisy tekstowe, styl i kolor linii, kolory obwodów, legenda.
- Kalibracja skali (dwa punkty lub skala z opisu), pomiar odległości i powierzchni z oznaczeniem dokładności.
- Zestawienia na żywo (kategorie, typy, pomieszczenia, obwody, trasy, przewody) z eksportem CSV i PDF.
- Plik projektu `.planer` (oryginalne PDF bajt w bajt + dane), autozapis z odzyskiwaniem, wersje projektu, eksport gotowego PDF z legendą, zestawieniem i osadzonym projektem do ponownej edycji.
- Warstwy (widoczność, blokada), menu kontekstowe, okno skrótów (F1), ostrzeżenie przy zamykaniu z niezapisanymi zmianami.
- Testy: 58 jednostkowych/integracyjnych (Vitest), 29 e2e (Playwright) w tym testy wydajności; CI w GitHub Actions.
