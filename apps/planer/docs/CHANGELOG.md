# CHANGELOG

Format wg Keep a Changelog, wersjonowanie SemVer.

## [Unreleased] – Wykrywanie ścian 18.12
### Changed
- Przyklejanie do ścian: ściana rozpoznawana jako pas między dwoma równoległymi licami (D-33) – meble, wymiary, osie, napisy i grzejniki nie przyciągają już punktów. Symbol obraca się do pomieszczenia także wtedy, gdy kursor jest w murze. Pewne ściany przyciągają z dalszej odległości (30 px zamiast 18 px), a „Przyklej zaznaczone do ścian” poprawia też obrót punktów stojących już na licu.
- Ściany wykrywane od razu po otwarciu strony (wcześniej dopiero po wybraniu symbolu).
### Added
- Podgląd wykrytych ścian podczas wstawiania symbolu ściennego: zielone lica z kreską w stronę pomieszczenia, blade przerywane – ściany niepewne (przyciągają tylko z bliska). Komunikat, gdy punkt nie ma ściany w pobliżu albo wykrywanie jeszcze trwa.

## [Unreleased] – Obwody i liczenie przewodu 18.12
### Added
- Zakładka „Obwody”: nowy obwód z rodzaju (podpowiedź przewodu i zabezpieczenia), aktywny obwód (też nad planem obok Ulubionych) – wstawiane punkty i rysowane trasy trafiają do niego. Trasa od punktu do punktu (mostek) lub do rozdzielnicy (zasilanie) przypisuje obwód swoim końcom. Przy każdym obwodzie: punkty, metry przewodu (rzut + piony + zapasy) i ile zamówić z naddatkiem, rozdzielnica, spadek napięcia (gdy podano moc) i ostrzeżenia: punkt bez trasy, obwód nie dochodzi do rozdzielnicy, za duże zabezpieczenie do przekroju, przekroczony spadek napięcia (D-31).
- Zapas przy rozdzielnicy w ustawieniach projektu (domyślnie 100 cm). Katalog typowych przewodów (YDYp, YDY, N2XH, YKY, H07V-K, UTP, RG6, YTDY, LIYY).
- Zestawienie i „Do Wycen”: wyłączniki nadprądowe wg zabezpieczeń obwodów, robocizna za punkty i podłączenie obwodów (można wyłączyć przy wysyłce); okno wysyłki od razu wybiera zlecenie, do którego plan już trafił.
- Sposób ułożenia tras (projekt i pojedyncza trasa): bruzdy, peszel i korytka w metrach w zestawieniu i w Wycenach (D-32).
- Fazy obwodów L1/L2/L3: bilans obciążenia, asymetria, „Rozłóż na fazy”.
- Schemat rozdzielnicy z obwodów (różnicówki, rozłącznik, ogranicznik przepięć), PDF schematu i strona w PDF zestawienia; różnicówki, rozłącznik, SPD i obudowa w materiałach.
- Trasa narysowana dwoma kliknięciami prowadzi się sama po ścianach (przełącznik „Trasy”), przycisk „Poprowadź po ścianach” dla istniejących tras.
- Ustawienia Werkora → Projektowanie: domyślny zapas w puszce, przy rozdzielnicy i sposób ułożenia tras.
- UX obwodów: opisy tras na planie i w PDF („O3 · YDYp 3×2,5 · 4,2 m”, wyłączane „Opisy tras”), długość trasy przy kursorze w trakcie rysowania, wyróżnienie aktywnego obwodu (pozostałe przygaszone, przełącznik „Wyróżnij”), podświetlenie obwodu po najechaniu w panelu, ⌖ zaznacza punkty i trasy obwodu, kafelki podsumowania z liczbą punktów bez obwodu („zaznacz”), znacznik liczby ostrzeżeń, instrukcja pierwszych kroków, klawisze , i . zmieniają aktywny obwód.
### Fixed
- Wspólna bruzda kilku tras (ta sama ściana i wysokość) liczona raz.
- Trasa zaczęta od punktu, do którego dochodzi już inna trasa, łączy się z punktem (a nie tylko z końcem tamtej trasy).

## [Unreleased] – Zaległe poprawki 17.12
### Added
- „Przyklej zaznaczone do ścian” (menu pod prawym przyciskiem i panel właściwości): już wstawione gniazda, łączniki i kinkiety przesuwają się na najbliższe lico ściany i obracają do pomieszczenia; jedno Ctrl+Z cofa całość (D-30).
### Fixed
- Zdjęcia planów: wykrywane ściany kreskowane jasnymi, ukośnymi kreskami oraz plany na bladych, prześwietlonych zdjęciach (B-12, D-30).

## [Unreleased] – Poprawki po teście z 15.12
### Fixed
- Zapis offline nie ginie po „Nowy” / otwarciu innego planu: zaległe zapisy mają własną kolejkę (IndexedDB, rekord na plan), wysyłaną po powrocie sieci niezależnie od autozapisu (B-04). Otwarcie planu z zaległym zapisem pyta, którą wersję wziąć.
- Rewizja bazowa planu jest per karta przeglądarki – druga karta nie nadpisuje cicho zmian pierwszej, tylko wywołuje okno konfliktu (B-03).
- Przeciągnięcie symbolu z biblioteki/Ulubionych na plan przykleja do ściany jak kliknięcie (B-02).
- Ściany malowane jednolitym szarym wypełnieniem są wykrywane; na zdjęciach odfiltrowane ramka obrazu, ciemne tło, krótkie odcinki i litery napisów (B-01, B-12).
- Serwer przyjmuje tylko poprawne pliki .planer (ZIP z manifest.json i project.json), z limitem liczby i rozmiaru po rozpakowaniu (B-07). „Do Wycen” dopasowuje pozycje do biblioteki także po początku nazwy, gdy jest jednoznaczny (R2 5).
- Wygasła sesja przy zapisie: okno z przyciskiem „Zaloguj ponownie”, plan zostaje w autozapisie (R2 15). Okno „Do Wycen”: wyszukiwanie zleceń i oznaczenie zablokowanych (R2 9).
- Obrys pomieszczenia samoprzecinający się jest odrzucany (B-09); kalibracja i „Skala z opisu” przyjmują skale 1:1–1:10000 (B-10); pozycja przewodu bez typu nazywa się „Przewód – typ nieokreślony” z ostrzeżeniem (B-06); komunikat dla pracownika bez roli w Projektowaniu (B-08); baner autozapisu pod oknami (B-11).
- Tablet w pionie: menu Projektowania startuje zwinięte, cele dotykowe ≥ 44 px (U-06). Numpad 1–9 wybiera ulubione (U-02), komunikat o pełnych Ulubionych (U-03), import pliku nie jest cofany (U-04), błąd otwarcia pliku w oknie (U-05), pusty CSV obwodów z adnotacją (U-09).

## [Unreleased] – Przyklejanie do ścian
### Added
- Gniazda, łączniki, kinkiety i inne symbole ścienne przyklejają się do ściany i same obracają się do pomieszczenia – przy wstawianiu i przy przeciąganiu. Ściany są brane z linii rysunku PDF (rzuty z programów CAD), z obrysów pomieszczeń i z linii pomocniczych (na skanach i zdjęciach wystarczy obrysować pomieszczenie). Ściana, do której symbol się przykleja, jest podświetlona. Przełącznik „Ściany” w grupie Przyciąganie; Alt chwilowo wyłącza przyklejanie (D-28).
- Ściany rozpoznawane automatycznie na każdym planie: w PDF z CAD tylko grube linie ścian (bez wymiarów, osi i napisów), na skanach i zdjęciach – z obrazu (także przechylonych i z cieniem), bez rysowania obrysów (D-29).

## [Unreleased] – Symbole PN-EN 60617 i ulubione
### Added
- 92 nowe symbole wg PN-EN 60617 (rysowane od nowa) w 8 grupach biblioteki „PN-EN 60617: …”: przewody i połączenia (N, PE, PEN, 3L+N+PE, piony, uziemienia, GSW), aparaty i zabezpieczenia (wyłącznik, nadprądowy, różnicowoprądowy, odłącznik, rozłącznik, stycznik, bezpieczniki, SPD), sprzęt instalacyjny, oświetlenie, odbiorniki, sygnalizacja i pomiary, elementy, maszyny i przekształtniki. Grupy są domyślnie zwinięte; wyszukiwarka przeszukuje wszystkie.
- Pasek „Ulubione” nad planem: gwiazdka przy symbolu w bibliotece albo przeciągnięcie na pasek dodaje symbol, × usuwa, przeciąganie zmienia kolejność, kliknięcie lub klawisze 1–9 wybierają symbol do wstawiania, przeciągnięcie z paska na plan wstawia go. Lista zapamiętana w przeglądarce (localStorage `werkora-planer-ulubione`), wspólna dla wszystkich planów.
- Kategoria zestawienia „Aparaty, pomiary i inne oznaczenia” (bez automatycznej numeracji) dla symboli schematowych.

## [0.3.0] – 2026-12-08 – Komputer i tablet
### Added
- Aplikacja instalowalna (PWA): ikona na pulpicie lub ekranie tabletu, własne okno, przycisk „Zainstaluj” (Chrome/Edge), praca bez internetu, komunikat o nowej wersji z przyciskiem „Odśwież”.
- Otwieranie plików .planer, .pdf, .jpg i .png z systemu („Otwórz za pomocą”) w zainstalowanej aplikacji (Chrome/Edge).
- Zdjęcia i skany JPG/PNG/WebP jako strony planu: przez „Otwórz” albo przeciągnięcie; orientacja zdjęcia z telefonu uwzględniona, duże zdjęcia zmniejszane do 6000 px; dalej działa kalibracja, symbole i eksport PDF. Na tablecie „Otwórz” pozwala od razu zrobić zdjęcie aparatem.
- Obsługa dotyku i pióra: szczypanie dwoma palcami (powiększanie i przesuwanie), przesuwanie jednym palcem po pustym miejscu, przytrzymanie – menu kontekstowe, podwójne stuknięcie kończy trasę/linię, większe tolerancje trafienia dla palca.
- Układ na tablet (≤ 1180 px): panele boczne wysuwane przyciskami w nagłówku, jeden przewijany rząd narzędzi, większe przyciski przy ekranie dotykowym.
- Test wydajności powiększania (szczypania) z 2000 symbolami (≥ 30 FPS).
### Changed
- Zamiast wersji desktopowej Tauri – aplikacja instalowalna z przeglądarki (D-23).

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
