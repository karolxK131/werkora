# Przegląd UX – v0.3 (2026-12-08)

Przegląd na podstawie zrzutów z v0.2.0 i kodu `src/ui`. Priorytety: **P1** – utrudnia pracę lub dostępność, **P2** – wyraźnie poprawia wygodę, **P3** – dopracowanie.

## Wdrożone w tej wersji
| # | Prio | Problem | Zmiana |
|---|---|---|---|
| 1 | P1 | Ciemny motyw „CAD” z niebieskim akcentem nie pasował do ciepłej identyfikacji; tekst pomocniczy #8a93a0 na #22262c miał ~4,6:1, ale brak spójnej skali odcieni | Paleta „Grafit z bursztynem” jako zmienne CSS (`src/ui/app.css`); kontrast sprawdzany skryptem `npm run check:contrast` (wszystkie pary ≥ WCAG AA) |
| 2 | P1 | Ikony narzędzi z emoji i znaków Unicode (⬉ ✋ ╱ ⌇ ⇄ 📏 ▱ ⌂ ⇔) – różny wygląd w systemach, część nieczytelna | Jednolity zestaw ikon SVG (`src/ui/icons.tsx`), grupy: nawigacja / rysowanie / pomiary; każdy przycisk ma nazwę dla czytników ekranu (`aria-label`) |
| 3 | P1 | Przełączniki „Siatka”/„Punkty” i aktywne narzędzie wyglądały jak przyciski akcji (pełny niebieski) | Stan „włączony” = jasny bursztyn z obramowaniem; pełny kolor tylko dla akcji głównej („Eksport PDF”, „Eksportuj”, „Zastosuj”) |
| 4 | P1 | Brak widocznego fokusu klawiatury na przyciskach | Obwódka bursztynowa `:focus-visible` (2 px) na przyciskach i polach |
| 5 | P1 | Ekran startowy: sam tekst; przycisk nie dało się kliknąć, bo warstwa interakcji przykrywała obszar | Karta startowa z przyciskiem „Otwórz plik…” i 4 krokami (otwórz → skalibruj → wstaw → eksportuj); karta nad warstwą interakcji |
| 6 | P2 | Nie wiadomo, które narzędzie jest aktywne i co dalej kliknąć (podpowiedzi tylko w dymkach) | Pasek stanu: ikona i nazwa aktywnego narzędzia + krótka podpowiedź („Enter lub dwuklik kończy…”); opisy narzędzi w jednym miejscu (`src/ui/toolInfo.ts`) |
| 7 | P2 | Grupa przyciągania bez etykiety | Podpis „Przyciąganie” przy „Siatka / krok / Punkty” |
| 8 | P2 | Ucięty placeholder wyszukiwarki („Szukaj symbolu… (np. gniazdc”) | Krótki placeholder, przykłady w dymku |
| 9 | P2 | Ikony warstw z emoji (👁 🔒) | Ikony SVG oka i kłódki z opisem dla czytników |
| 10 | P3 | Nagłówki sekcji (KATEGORIE, PARAMETRY…) w kolorze tekstu pomocniczego – słaba hierarchia | Nagłówki w kolorze #374151, pogrubione; tytuł panelu właściwości większy |
| 11 | P3 | Liczby w tabelach i polach „skaczą” przy zmianie | Cyfry o stałej szerokości (`tabular-nums`) w tabelach, polach liczbowych, pasku stanu |
| 12 | P3 | Okna i menu kontekstowe bez akcentu | Okna z bursztynowym paskiem u góry, menu z jasnym bursztynem przy najechaniu, klawisze w pomocy jako „klawisze” |
| 13 | P3 | Brak komunikatu przy przeciąganiu pliku | Napis „Upuść plik, aby go otworzyć” na obszarze roboczym |

## Świadomie bez zmian
- **Kolory treści planu** (symbole czerwone, kolory obwodów, kolory pomieszczeń, legenda, eksport PDF) – to treść dokumentu, nie interfejs; zmiana zmieniłaby wydruki.
- **Zaznaczenie na planie pozostaje niebieskie** – na rzucie dominują czerwone/pomarańczowe symbole i obwody (np. #b05f00), bursztynowe zaznaczenie zlewałoby się z nimi. Bursztyn dostał tylko znacznik przyciągania do punktu.
- **Wartości domyślne** (D-19: trasa 250 cm, zapas 20 cm, naddatek 5%) – czekają na potwierdzenie Karola.
- Formatowanie X/Y (4 miejsca po przecinku) – zaokrąglenie w polu zmieniałoby pozycję przy samym wyjściu z pola; wymaga osobnej zmiany logiki `NumField`.

## Propozycje na później
| Prio | Propozycja |
|---|---|
| P2 | Etykieta pomieszczenia nakłada się na opisy z PDF (np. „KUCHNIA” i „Kuchnia”) – możliwość przesunięcia etykiety lub automatyczne odsunięcie |
| P2 | Pola X/Y w cm/m po kalibracji zamiast pt |
| P2 | Pasek narzędzi w jednym wierszu na ekranach ≥ 1600 px; zwijane panele boczne na laptopach |
| P3 | Tryb ciemny jako opcja (zmienne CSS są gotowe) |
| P3 | Ulubione / ostatnio używane symbole na górze biblioteki |

## Przed i po
| Przed (v0.2.0) | Po |
|---|---|
| ![](img/ux/przed-1-pusty.png) | ![](img/ux/po-1-pusty.png) |
| ![](img/ux/przed-2-pomieszczenie.png) | ![](img/ux/po-2-pomieszczenie.png) |
| ![](img/ux/przed-4-zestawienie.png) | ![](img/ux/po-4-zestawienie.png) |
