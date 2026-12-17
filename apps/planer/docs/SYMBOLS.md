# SYMBOLS – konwencja oznaczeń

Stan: 2026-12-06, biblioteka elektryczna v1 (60 symboli podstawowych; razem z PN-EN 60617 – 92 symbole – 152). **Do weryfikacji przez praktykującego elektryka (Karol).**

## Podstawa
- Symbole graficzne na planach instalacyjnych wg **PN-EN 60617-11** (IEC 60617, część 11: „Schematy i plany instalacyjne”) oraz typowa praktyka polskich projektów wykonawczych.
- Symbole są narysowane od nowa (własna geometria), żeby uniknąć problemów licencyjnych i zapewnić spójność kresek, proporcji i opisów.

## Zasady rysunku
| Zasada | Wartość |
|---|---|
| Jednostka | mm na wydruku (przy skali elementu 1) – symbol ma tę samą wielkość na wydruku niezależnie od skali rzutu |
| Typowy rozmiar | 4–5 mm (oprawy liniowe i rozdzielnice większe) |
| Grubość linii | 0,25 mm |
| Kolor domyślny | czerwony (#c00000), a gdy punkt ma obwód – kolor obwodu |
| Symbole ścienne | punkt wstawienia = lico ściany, symbol rysowany do wnętrza pomieszczenia (w stronę −Y); obrót R / uchwyt ustawia go do ściany |
| Symbole sufitowe | punkt wstawienia = środek symbolu |
| Wypełnienie | wypełniony symbol = wykonanie hermetyczne (IP44) |
| Krotność | cyfra nad symbolem gniazda (2, 3) |
| Opisy literowe | dla punktów zasilania urządzeń (PI – płyta indukcyjna, PK – piekarnik, ZM – zmywarka, PR – pralka, B – bojler, KL – klimatyzacja, EV – ładowarka, M – napęd, OG – ogrzewanie) i czujników (S, CO, W, t°, LX) |
| Numeracja | wzorce: G{n} gniazda, Ł{n} łączniki, L{n} oświetlenie, RG{n} rozdzielnice, C{n} czujniki, U{n} urządzenia, T{n} teletechnika |

## Kategorie
Gniazda (9), Łączniki (9), Oświetlenie (9), Rozdzielnice i zasilanie (5), Punkty zasilania urządzeń (10), Czujniki i sterowanie (7), Wentylatory (3), Teletechnika (8) – razem 60. Uzupełnienie PN-EN 60617: przewody (16), aparaty (17), sprzęt instalacyjny (9), oświetlenie (10), odbiorniki (6), pomiary (10), elementy (12), maszyny (12) – razem 92. Pełna lista: zakładka „Biblioteka” lub `src/symbols/electrical.ts`.

## Rozbudowa
Nowa branża = nowy plik definicji (`SymbolDef[]` + kategorie) zarejestrowany przez `registerSymbols()`. Edytor, legenda, zestawienia i eksport PDF działają bez zmian, bo korzystają z tej samej definicji geometrii.

## Do potwierdzenia z Karolem
- Czy oznaczanie hermetyczności wypełnieniem odpowiada Twojej praktyce (alternatywa: dopisek IP44)?
- Wzorce numeracji (np. czy łączniki numerować „Ł1”, czy „W1”).
- Brakujące symbole, których używasz na co dzień.

## Uzupełnienie PN-EN 60617 (2026-12-14)
Plik `src/symbols/pnen60617.ts`, identyfikatory `pn.*`, grupy `pn-*`. Źródło listy: tablica „Symbole graficzne wg PN-EN 60617” (załącznik RT4, Viessmann) – z tablicy wzięto wyłącznie nazwy; geometria jest własna.
- Przyjęte: symbole przydatne na planach i schematach instalacji (przewody i połączenia, aparaty, sprzęt instalacyjny, oświetlenie, odbiorniki, sygnalizacja i pomiary, elementy, maszyny i przekształtniki).
- Pominięte celowo: symbole już obecne w bibliotece podstawowej (gniazdo, łącznik jedno- i dwubiegunowy, schodowy, krzyżowy, ściemniacz, przycisk, wypust, kinkiet, wentylator, dzwonek), linie przesyłowe i telekomunikacyjne (rysuje się je narzędziem linii), stacje i elektrownie, symbole rozróżniające, sposoby uruchamiania, przekaźniki pomiarowe i funkcje wejść/wyjść sygnałów (opisy do schematów, nie punkty na planie).
- Symbole schematowe (aparaty, elementy, pomiary) leżą poziomo z wyprowadzeniami na osi x; obrót R jak dla innych symboli. W zestawieniu trafiają do kategorii „Aparaty, pomiary i inne oznaczenia” (countAs `other`) i nie dostają numerów automatycznych.
- Do weryfikacji przez Karola: łącznik grupowy, łącznik krańcowy, gniazdo telekomunikacyjne, oprawa ewakuacyjna z obwodu specjalnego, oprawa z 5 świetlówkami.

## Ulubione
Pasek nad planem (`ui/FavoritesBar.tsx`, stan `ui/favorites.ts`). Lista do 24 symboli w localStorage przeglądarki (`werkora-planer-ulubione`), nie w pliku projektu. Domyślnie: gniazdo pojedyncze i podwójne, łącznik jednobiegunowy i schodowy, wypust, oczko.
