# Silnik kalkulacji – zasady

Kod: `backend/app/engine/`. Wszystkie obliczenia na `Decimal`, zaokrąglanie `ROUND_HALF_UP`.

## Koszty bezpośrednie pozycji

Pięć składników: **M** materiały, **R** robocizna, **S** sprzęt, **T** transport, **D** inne koszty.
Każdy składnik pozycji jest zaokrąglany do grosza.

### Robocizna

```
godziny/jedn. = (nadpisanie dla poziomu trudności, jeśli jest) albo (norma × współczynnik poziomu)
godziny/jedn. × iloczyn czynników warunków (każdy czynnik liczony raz) ÷ wydajność ekipy
R = godziny × ilość × stawka zawodu
```

Ekipa: czas trwania w dniach = godziny łącznie ÷ (osoby × godziny dziennie). Liczba osób potrzebna na termin = godziny ÷ (dni × godziny dziennie), zaokrąglona w górę.

## Narzuty

- Lista narzutów jest stosowana **kolejno**. Każdy ma kod, procent, rodzaj (`cost` – koszt lub `profit` – zysk) i podstawę.
- Podstawa to zbiór składników bezpośrednich (M/R/S/T/D) i/lub kodów **wcześniejszych** narzutów. Walidacja odrzuca odwołania cykliczne, do późniejszych narzutów i duplikaty, więc nic nie jest liczone dwa razy.
- Ujemny procent = rabat.
- Udział pozycji w narzucie = podstawa pozycji × procent.

Gotowe zestawy (Ustawienia → Narzuty): „wykonawczy” (NM, NR, NS, NT), „kosztorysowy PL” (Kz, Kp od R+S, Z od R+S+Kp), „Kp + rezerwa + marża”. Wartości procentowe w zestawach są przykładowe i edytowalne.

## Cena jednostkowa i suma

```
cena jedn. = zaokr((koszty bezpośrednie + udziały w narzutach) / ilość)
wartość    = cena jedn. × ilość
netto      = suma wartości (+ korekta ryczałtowa)
VAT        = netto × stawka VAT
```

Różnica wynikająca z zaokrągleń cen jednostkowych jest pokazywana jawnie w podsumowaniu.

- Pozycje z **ceną stałą** (cena jednostkowa wpisana ręcznie) nie wchodzą do podstaw narzutów.
- **Ryczałt**: cena końcowa jest wpisana, różnica względem kalkulacji pojawia się jako korekta. Oferta nie pokazuje wtedy cen pozycji.
- Metody: szczegółowa, uproszczona, ryczałtowa, cena jednostkowa, indywidualna.

## Kalkulator przewodów

```
na obwód   = trasa + odgałęzienia × długość odgałęzienia + punkty × zejście + zakończenia × zapas końcowy
zakończenia = punkty + odgałęzienia + 1
razem      = na obwód × liczba obwodów × (1 + rezerwa), w górę do pełnych metrów
mocowania  = ceil(długość / rozstaw) + 1 + odgałęzienia
```

## Kalkulator rozdzielnicy

Suma modułów aparatów + rezerwa → liczba obudów i zapełnienie, z ostrzeżeniami. To pomoc przy doborze obudowy, nie zatwierdzenie projektu elektrycznego.
