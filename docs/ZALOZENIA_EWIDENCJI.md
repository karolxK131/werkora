# Założenia ewidencji czasu pracy do sprawdzenia (D-10)

Sprawdzają: **szef, kierownik, administrator**. Karty działają według poniższych założeń. Każde można zmienić
bez przebudowy (reguły są w jednym miejscu: `backend/app/worktime/rules.py`, wersja `2026.1`).
Przy każdym punkcie wpiszcie „OK” albo poprawkę.

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| A1 | Przerwa wpisana jako liczba minut **nie wlicza się** do czasu pracy. 15-minutowej przerwy z art. 134 KP (wliczanej) się nie wpisuje. | 07:00–16:00, przerwa 30 min = **8:30 h** | |
| A2 | Przerwa pomniejsza najpierw godziny dzienne, potem nocne (nie pytamy o godzinę przerwy). | 18:00–23:00, przerwa 30 min = 4:30 h, w tym noc 1:00 h | |
| A3 | Pora nocna to 8 godzin od ustawionej godziny (domyślnie **22:00–06:00**, Ustawienia firmy). | 22:00–06:00 = 8 h, w tym 8 h w nocy | |
| A4 | Doba pracownicza liczy się 24 h od rozpoczęcia pracy. Ponowne rozpoczęcie w tej samej dobie = możliwe nadgodziny. W karcie tygodniowej to tylko **ostrzeżenie**. Formalne nadgodziny policzy miesięczna ewidencja (etap 4c). | pn 14–22, wt 08–16 → 6 h możliwych nadgodzin i ostrzeżenie o odpoczynku | |
| A5 | Odpoczynek tygodniowy 35 h sprawdzamy w obrębie tygodnia karty (pn 00:00 – nd 24:00). | praca pn–sb do 15:00 → ostrzeżenie (33 h) | |
| A6 | Kontrole odpoczynku, nocy i nadgodzin dotyczą tylko **umowy o pracę**. Przy zleceniu liczymy same godziny. | zlecenie: 12 h w sobotę → bez ostrzeżeń | |
| A7 | Godziny liczone w czasie rzeczywistym, więc zmiana czasu ma znaczenie. | nocka 22–06 w październiku = 9 h, w marcu = 7 h | |
| A8 | Wysłać można kartę, w której każdy dzień roboczy z harmonogramu ma wpis: pracę, nieobecność albo wolne. Święta i dni poza umową są pomijane. Zlecenie nie ma tego wymogu. | brak czwartku → „Uzupełnij dni robocze: 26.11” | |
| A9 | Do etapu 5 (urlopy) pracownik sam oznacza w karcie urlop, chorobę czy nieobecność. Potem te dni będą przychodzić z zatwierdzonych wniosków. | | |
| A10 | Zatwierdza przełożony z zespołu, administrator albo szef. Nikt nie zatwierdza własnej karty, oprócz szefa. Zbiorczo można zatwierdzić tylko karty **bez ostrzeżeń**. | | |
| A11 | Zatwierdzoną kartę może poprawić przełożony lub administrator, ale **tylko z powodem**. Stan sprzed zmiany zostaje w historii karty. Pracownik po zatwierdzeniu nic nie zmienia. | | |
