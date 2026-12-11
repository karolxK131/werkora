# Kosztorysy referencyjne (D-14, zadanie E1-10b)

Cel: porównać wynik programu z 10–15 kosztorysami policzonymi ręcznie przez firmę. Program nie
dostaje ręcznego wyniku do obliczeń – liczy sam, a raport pokazuje różnicę.

## Jak dostarczyć kosztorys

1. Skopiuj `SZABLON_KOSZTORYSU_REFERENCYJNEGO.xlsx` – jeden plik na kosztorys.
2. Wypełnij arkusze:
   - **Założenia** – ID, źródło, kto i kiedy liczył, VAT, metoda, założenia, opis obliczenia ręcznego,
   - **Narzuty** – kod, nazwa, %, podstawa, rodzaj (koszt / zysk),
   - **Pozycje** – jeden wiersz na składnik (M/R/S/T/D) z ilością, odpadem, ceną/stawką i normą,
   - **Wynik ręczny** – M, R, S, T, D, koszty bezpośrednie, netto, VAT, brutto, roboczogodziny.
3. Prześlij plik (i ewentualnie arkusz z obliczeniem ręcznym) w wątku projektu.

Wzór wypełnienia: `PRZYKLAD_SYNTETYCZNY_S01.xlsx`. To **przykład techniczny, nie kosztorys firmy**.

Więcej wzorów: `syntetyczne/S02_SYNTETYCZNY.xlsx` … `S13_SYNTETYCZNY.xlsx` – 12 wypełnionych szablonów z
**fikcyjnymi cenami** (status `synthetic`), opis i wyniki w `RAPORT_SYNTETYCZNY.md`. Sprawdzają poprawność
obliczeń programu, ale **nie zastępują** kosztorysów firmy.

## Co dzieje się z plikiem

```bash
cd backend
python -m tests.reference.xlsx_template convert PLIK.xlsx --status real   # -> tests/reference/cases/<ID>.json
python -m pytest tests/test_reference.py                                 # różnica > tolerancji = błąd testu
python -m tests.reference.case                                           # raport: oczekiwany / aplikacja / różnica
```

Każdy przypadek zawiera: dane wejściowe, założenia, ręczne obliczenie, oczekiwany wynik, a raport
dokłada wynik aplikacji i różnicę. Status `real` mają wyłącznie kosztorysy od firmy; przykłady
techniczne mają status `synthetic` i nie liczą się do akceptacji E1-10b.

## Ograniczenia obecnej wersji (świadome)

- Jedna stawka VAT na kosztorys (VAT per pozycja – etap 5, E5-06).
- Pozycje z ceną stałą: narzuty kosztowe nie obciążają ich kosztu (M-01). Jeśli Twoje ręczne
  obliczenie robi to inaczej, różnica wyjdzie w raporcie. **Algorytm M-01 nie zostanie zmieniony
  bez Twojej akceptacji.**
- Poziomy trudności i warunki montażu nie są jeszcze w szablonie; jeśli ich używasz, opisz je
  w założeniach – dodam kolumny.
