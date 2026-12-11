# Raport: syntetyczne kosztorysy referencyjne S02–S13

**Status: SYNTETYCZNE. Wszystkie ceny, stawki i normy są fikcyjne.** To nie są kosztorysy firmy.
Przygotowane 2026-12-05 na prośbę Karola („wypełnij go samodzielnie, użyj fikcyjnych cen”).
**Nie zastępują walidacji na prawdziwych kosztorysach – E1-10b pozostaje otwarte.**

## Jak liczono wynik oczekiwany

- Każdy przypadek ma rachunek krok po kroku (pole `hand_calculation` w JSON, arkusz „Założenia” w XLSX),
  który można sprawdzić kalkulatorem.
- Liczby policzył osobny rachunek kontrolny `backend/tests/reference/synthetic_cases.py`, napisany od zera
  według reguł z `docs/SILNIK.md`. Nie importuje silnika aplikacji (pilnuje tego test).
- Ograniczenie niezależności: rachunek kontrolny i silnik opierają się na tym samym opisie reguł. Test wykrywa błędy
  implementacji (arytmetyka, zaokrąglenia, kolejność narzutów, sumowanie), ale **nie wykryje reguły źle
  zaprojektowanej** – to może pokazać tylko porównanie z kosztorysem policzonym w firmie.
- Jedna reguła wymagała interpretacji opisu: „każdy składnik pozycji jest zaokrąglany do grosza” przyjęto jako
  zaokrąglenie sumy M (R, S, T, D) pozycji, nie każdej linii materiału osobno.
- Test ma „zęby”: celowa zmiana zaokrąglania na bankowe w rachunku kontrolnym daje różnice w S03, S10 i S13.

## Wynik porównania (aplikacja vs rachunek kontrolny)

| ID | Przypadek | Netto | VAT | Brutto | rbh | Zgodne wartości | Maks. różnica |
|---|---|---|---|---|---|---|---|
| S02 | Mieszkanie 48 m², osprzęt – narzuty wykonawcze, VAT 8% | 2645,03 | 211,60 | 2856,63 | 18,2500 | 10/10 | 0,00 |
| S03 | Okablowanie – długości z ułamkami, odpad 5%, narzuty kosztorysowe PL | 3665,81 | 843,14 | 4508,95 | 18,1178 | 10/10 | 0,00 |
| S04 | Rozdzielnica mieszkaniowa – M, R, S, T, D i cztery narzuty | 1632,68 | 375,52 | 2008,20 | 7,5000 | 10/10 | 0,00 |
| S05 | Rabat – narzut ujemny od wcześniejszych narzutów | 3041,20 | 699,48 | 3740,68 | 9,9000 | 10/10 | 0,00 |
| S06 | Zaokrąglenie ceny jednostkowej – ilości niepodzielne | 247,00 | 56,81 | 303,81 | 1,6900 | 10/10 | 0,00 |
| S07 | Pozycja z ceną stałą obok pozycji liczonych (reguła M-01) | 1197,96 | 275,53 | 1473,49 | 3,0400 | 10/10 | 0,00 |
| S08 | Wycena ryczałtowa – kwota wpisana ręcznie | 9800,00 | 2254,00 | 12054,00 | 20,4000 | 10/10 | 0,00 |
| S09 | Dom 140 m² – trzy sekcje, VAT 8% | 11148,21 | 891,86 | 12040,07 | 59,1500 | 10/10 | 0,00 |
| S10 | Zaokrąglenie połówek w górę (0,005 → 0,01) | 54,78 | 12,60 | 67,38 | 0,4300 | 10/10 | 0,00 |
| S11 | Pozycja o ilości 0 obok zwykłej | 212,85 | 48,96 | 261,81 | 1,0000 | 10/10 | 0,00 |
| S12 | Hala – oświetlenie LED, podnośnik (S), transport (T), pomiary (D), narzuty kosztorysowe PL | 35471,48 | 8158,44 | 43629,92 | 64,6000 | 10/10 | 0,00 |
| S13 | Duże ilości – budynek wielorodzinny (klatka schodowa ×4) | 33550,06 | 2684,00 | 36234,06 | 114,3500 | 10/10 | 0,00 |

Wszystkie 12 przypadków zgodne co do grosza (tolerancja 0,00 zł). Porównywane wartości: M, R, S, T, D,
koszty bezpośrednie, netto, VAT, brutto, roboczogodziny.

## Co pokrywają

| Obszar | Przypadki |
|---|---|
| VAT 8% / 23% | S02, S09, S13 / pozostałe |
| Odpad materiału | S02, S03, S05, S06, S08, S09, S12, S13 |
| Narzuty wykonawcze (NM, NR) | S02, S05, S06, S08, S09, S11, S13 |
| Narzuty od sprzętu i transportu (NS, NT) | S04 |
| Narzuty kosztorysowe PL (Kz, Kp od R+S, Z od R+S+Kp) | S03, S07, S12 |
| Rabat (narzut ujemny od wcześniejszych narzutów) | S05 |
| Sprzęt, transport, koszty dodatkowe (S, T, D) | S03, S04, S07, S12 |
| Zaokrąglenie ceny jednostkowej (netto ≠ koszty + narzuty) | S06, S07 |
| Zaokrąglenie połówek w górę (0,005 → 0,01) | S10 |
| Cena stała pozycji – obecna reguła M-01 (bez zmiany) | S07 |
| Ryczałt | S08 |
| Ilość 0 | S11 |
| Kilka sekcji, duże kwoty | S09, S12, S13 |

## Czego nie pokrywają

- Poziomów trudności, warunków montażu i wydajności ekipy (nie ma ich w szablonie).
- VAT per pozycja i §13b (etap 5, H-05).
- Prawdziwych cen, norm i praktyki kalkulacyjnej firmy – do tego potrzebne są kosztorysy Karola (D-14).

## Pliki

- `backend/tests/reference/cases/S02-syntetyczny.json` … `S13-syntetyczny.json`
- `docs/reference-cases/syntetyczne/S02_SYNTETYCZNY.xlsx` … `S13_SYNTETYCZNY.xlsx` (wypełniony szablon)
- Regeneracja: `python -m tests.reference.synthetic_cases --xlsx ../docs/reference-cases/syntetyczne`
- Raport z silnika: `python -m tests.reference.case`
