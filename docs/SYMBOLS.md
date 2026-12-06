# SYMBOLS – konwencja oznaczeń

Stan: 2026-12-06, biblioteka elektryczna v1 (50 symboli). **Do weryfikacji przez praktykującego elektryka (Karol).**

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
Gniazda (9), Łączniki (9), Oświetlenie (9), Rozdzielnice i zasilanie (5), Punkty zasilania urządzeń (10), Czujniki i sterowanie (7), Wentylatory (3), Teletechnika (8). Pełna lista: zakładka „Biblioteka” lub `src/symbols/electrical.ts`.

## Rozbudowa
Nowa branża = nowy plik definicji (`SymbolDef[]` + kategorie) zarejestrowany przez `registerSymbols()`. Edytor, legenda, zestawienia i eksport PDF działają bez zmian, bo korzystają z tej samej definicji geometrii.

## Do potwierdzenia z Karolem
- Czy oznaczanie hermetyczności wypełnieniem odpowiada Twojej praktyce (alternatywa: dopisek IP44)?
- Wzorce numeracji (np. czy łączniki numerować „Ł1”, czy „W1”).
- Brakujące symbole, których używasz na co dzień.
