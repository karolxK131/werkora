# CHANGELOG

Format wg Keep a Changelog, wersjonowanie SemVer.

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
