# Założenia ewidencji czasu pracy i urlopów do sprawdzenia (D-10)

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
| A9 | Od etapu 5 urlop, choroba i nieobecność trafiają do karty tylko z zatwierdzonego wniosku. W karcie te dni są tylko do odczytu i zmienia się je przez wniosek. | | |
| A10 | Zatwierdza przełożony z zespołu, administrator albo szef. Nikt nie zatwierdza własnej karty, oprócz szefa. Zbiorczo można zatwierdzić tylko karty **bez ostrzeżeń**. | | |
| A11 | Zatwierdzoną kartę może poprawić przełożony lub administrator, ale **tylko z powodem**. Stan sprzed zmiany zostaje w historii karty. Pracownik po zatwierdzeniu nic nie zmienia. | | |

## Urlopy i nieobecności (etap 5)

Reguły urlopów są w `backend/app/leave/accrual.py`. Limity poszczególnych rodzajów to dane w słowniku, nie stałe w kodzie.

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| U1 | Wymiar 20 albo 26 dni zależy od stażu. Staż to okresy wpisane w kartotece (poprzednie zatrudnienia, nauka, okresy z zaświadczeń ZUS) plus czas w firmie do końca roku. Kto osiągnie 10 lat w trakcie roku, ma 26 dni za cały rok. | 5 lat wcześniej i 5 lat w firmie w 2027 → 26 dni | |
| U2 | Przy początku lub końcu pracy w trakcie roku wymiar jest proporcjonalny: 1/12 za każdy miesiąc kalendarzowy, niepełny miesiąc liczony w górę. „Pierwszej pracy w życiu” (1/12 z dołu) system osobno nie liczy, więc kadry robią wtedy korektę z powodem. | start 15.03 → 10/12 × 20 = 16,67 → **17 dni** | |
| U3 | Przy niepełnym etacie wymiar to wymiar × etat, a niepełny dzień liczy się w górę. Przy zmianie etatu w roku system liczy według etatu na koniec roku, a różnicę kadry korygują z powodem. | ½ etatu → 10 dni | |
| U4 | Urlop zaległy: przy starcie systemu kadry wpisują go ręcznie. W kolejnych latach system przenosi go sam z salda poprzedniego roku. | | |
| U5 | Jeden dzień urlopu w wymiarze to 8 h. Dzień wolny zużywa normę dobową pracownika, czyli 8 h × etat. | ½ etatu: 10 dni = 80 h, dzień wolny = 4 h → 20 dni wolnych | |
| U6 | Limity: na żądanie 4 dni (wlicza się do wypoczynkowego), opieka nad dzieckiem 2 dni, urlop opiekuńczy 5 dni, siła wyższa 2 dni. Liczone w dniach. Wariant godzinowy (16 h) wymaga korekty, bo nie jest jeszcze obsłużony. | | |
| U7 | Chorobę (L4) i nieobecności wpisują kadry: szef, administrator i księgowość. Wpis jest od razu zatwierdzony. Kierownik L4 nie wpisuje. | | |
| U8 | Pracownik sam anuluje wniosek, dopóki urlop się nie zaczął. Później anuluje przełożony albo kadry, zawsze z powodem. | | |
| U9 | Współpracownicy z zespołu widzą w kalendarzu, że ktoś jest nieobecny, ale bez rodzaju nieobecności. Kierownik i kadry widzą rodzaj. | | |
| U10 | Wniosku nie da się złożyć na dzień, w którym karta czasu ma wpisane godziny pracy. Najpierw trzeba poprawić kartę. | | |
| U11 | Wnioski zespołu zatwierdza kierownik, a także administrator i szef. Własnego wniosku nie zatwierdza nikt poza szefem. | | |
| U12 | Zlecenie: dni wolne według umowy, proporcjonalnie do miesięcy współpracy w roku. Dzień liczy się jako 8 h, a dni wolne to pn–pt poza świętami. | 12 dni, start 1.07 → 6 dni | |

## Czas projektowy (etap 4b)

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| P1 | Godziny przypisuje się tylko do projektów, w których pracownik jest w zespole, ze statusem „planowany” lub „w realizacji”. Zespół projektu ustala kierownik, administrator albo szef. | | |
| P2 | Poza projektami są dwie pozycje: „Prace wewnętrzne” i „Inne”. Podział dotyczy tylko dni z pracą, nie urlopów i nieobecności. | pn 8 h = 6 h P-2026-07 + 2 h prace wewnętrzne | |
| P3 | Suma podziału nie może przekroczyć godzin przepracowanych w danym dniu. | 8 h pracy, podział 9 h → błąd | |
| P4 | Gdy włączone jest „wymagaj pełnego podziału” (Ustawienia firmy, domyślnie włączone), kartę z dniem podzielonym niepełnie można wysłać dopiero po uzupełnieniu podziału. Dotyczy to tylko osób, które należą do co najmniej jednego projektu (D-07). | 8 h, podział 6 h → „Rozdziel cały czas pracy: 30.11” | |
| P5 | Na projekcie liczą się godziny ze wszystkich kart. Osobno pokazujemy godziny z kart już zatwierdzonych. Budżet godzin jest tylko informacją i nie blokuje wpisów. | 6 h z 400 h, zatwierdzone 0 h | |

## Blokada miesiąca i miesięczna ewidencja (etap 4c)

Reguły ewidencji są w `backend/app/worktime/records.py` (wersja `2026.1`), blokada w `backend/app/worktime/periods.py`.

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| E1 | Wymiar (umowa o pracę) = 8 h × dni pn–pt − 8 h × każde święto w dniu innym niż niedziela, razy etat. Przy zatrudnieniu w trakcie miesiąca liczymy tylko dni zatrudnienia. | luty 2027 = 160 h; ½ etatu, 21 dni roboczych = 84 h | |
| E2 | Usprawiedliwiona nieobecność (urlop, choroba, nieobecność usprawiedliwiona) obniża wymiar o swoje godziny. Nieusprawiedliwiona go nie obniża. | 5 dni urlopu → wymiar 160 h − 40 h = 120 h | |
| E3 | Nadgodziny dobowe = praca ponad normę dobową harmonogramu (8 h) plus ponowna praca w tej samej dobie (A4). | 06:00–16:00 = 2 h nadgodzin dobowych | |
| E4 | Nadgodziny z przekroczenia przeciętnej tygodniowej liczymy w ostatnim miesiącu okresu rozliczeniowego: przepracowane − (wymiar − nieobecności) − nadgodziny dobowe. Okresy liczone od stycznia (np. 3 miesiące: sty–mar). | sobota 8 h bez dnia wolnego = 8 h nadgodzin 100% | |
| E5 | Dodatek 100%: nadgodziny z przeciętnej tygodniowej, nadgodziny dobowe w niedzielę i święto, nadgodziny dobowe w nocy (przybliżenie: mniejsza z liczb: nadgodziny dnia albo godziny nocne dnia). Pozostałe nadgodziny: 50%. System liczy godziny, nie kwoty. | | |
| E6 | System zadaniowy: dni pracy i nieobecności, bez nadgodzin. Zlecenie: sama liczba godzin, bez wymiaru, nocy i nadgodzin. | zlecenie 4 × 30 h = 120 h | |
| E7 | Niepełny etat: nadgodziny liczymy dopiero ponad wymiar pełnego etatu. Godziny między wymiarem etatu a pełnym wymiarem pokazujemy osobno („ponad wymiar etatu”), z ostrzeżeniem. Limit i dodatek wynikają z umowy (art. 151 § 5 KP). | ½ etatu, 160 h pracy → 80 h ponad wymiar etatu, 0 h nadgodzin | |
| E8 | Praca w niedzielę lub święto zawsze daje ostrzeżenie „udziel innego dnia wolnego”. System nie sprawdza, czy taki dzień udzielono. | | |
| B1 | Miesiąc blokuje administrator albo szef, i tylko po jego zakończeniu. Wymagane są zatwierdzone wszystkie karty z tygodni dotykających miesiąca. Pracownik na umowie o pracę musi mieć kartę za każdy tydzień z dniami roboczymi w tym miesiącu. | | |
| B2 | Po blokadzie dni miesiąca są tylko do odczytu w kartach i we wnioskach urlopowych. Karta z dniami w dwóch miesiącach blokuje się tylko w części zablokowanej. | tydzień 30.11–6.12 po blokadzie listopada: 30.11 zamknięty, 1–6.12 do korekty | |
| B3 | Blokada tworzy ewidencję każdego pracownika z umową w tym miesiącu. Ewidencję potwierdzają kadry (szef, administrator, księgowość). Pracownik widzi i pobiera tylko swoje potwierdzone ewidencje. | | |
| B4 | Odblokowanie wymaga powodu, który zostaje w historii miesiąca. Ewidencje stają się nieaktualne, a ponowna blokada tworzy ich nową wersję. | | |
| R1 | Przypomnienia są w aplikacji, na ekranie startowym, bez e-maili (D-04). Pracownik dostaje przypomnienie o niewysłanej lub zwróconej karcie za ostatnie 4 tygodnie. Przełożony: karty czekające na zatwierdzenie ponad 2 dni i wnioski urlopowe. Administrator i szef: niezablokowany poprzedni miesiąc. Kadry: ewidencje do potwierdzenia. | | |

## Waluty i koszty pracy (etap 7)

Sprawdza: **szef** (tylko on widzi stawki i kwoty, D-06). Obliczenia są w `backend/app/costs/calc.py` (wersja `2026.1`), kursy w `backend/app/currency/rates.py`.

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| K1 | Pensja miesięczna: koszt godziny = stawka kosztu ustawiona przez pracodawcę (D-05). Gdy jej brak: pensja / wymiar godzin miesiąca przy pełnym etacie („stawka domyślna”, oznaczona w raporcie). Różnica między pensją a sumą godzin × stawka to „koszt nieprzypisany” (może być ujemna). | 8000 zł, listopad 160 h → 50 zł/h; 150 h w projektach → 7500 zł w projektach, 500 zł nieprzypisane | |
| K2 | Zmiana pensji w trakcie miesiąca: kwota proporcjonalnie do dni kalendarzowych obowiązywania. | | |
| K3 | Stawka dzienna: za każdy dzień z godzinami pracy, w dniu dzielona proporcjonalnie do minut projektów. | | |
| K4 | Czas pracy nierozdzielony na projekty liczymy po tej samej stawce jako „bez projektu”. | | |
| K5 | Składnik stały: proporcjonalnie do dni obowiązywania. Jednorazowy: w miesiącu daty obowiązywania. Oba bez przypisania do projektu. | | |
| K6 | Kurs: średni NBP (tabela A, a gdy waluty tam nie ma, tabela B) z ostatniego dnia z tabelą do końca miesiąca włącznie. Gdy NBP nie ma kursu, używamy kursu ręcznego firmy. Dla bieżącego miesiąca raport jest szacunkiem po dzisiejszym kursie. | listopad 2026 → tabela z 30.11 | |
| K7 | Kursy NBP pobieramy na żądanie (przy raporcie albo przyciskiem), bez zadań w tle. Gdy brak kursu przy blokadzie miesiąca, blokada się nie uda, aż ktoś pobierze kurs albo wpisze go ręcznie. | | |
| K8 | Przy blokadzie miesiąca koszty są zamrażane razem z kursem. Zmiana stawek lub kursów potem ich nie zmienia. Odblokowanie oznacza je jako nieaktualne, a ponowna blokada liczy je od nowa. | | |
| K9 | Koszt pracodawcy (narzut z warunków zatrudnienia) liczymy w PLN od kwoty po przeliczeniu. System nie liczy listy płac ani składek. | 7480 zł × 1,20 = 8976 zł | |

## Zadania w projektach (etap 6a)

Sprawdzają: **szef, kierownik**. Reguły są w `backend/app/projects/tasks.py`.

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| Z1 | Zadanie zawsze należy do projektu. Widzi je każdy, kto widzi projekt (zespół, kierownik projektu, szef, administrator, księgowość). Zadań „wewnętrznych” bez projektu w MVP nie ma. | | |
| Z2 | Zadania tworzy, zmienia i usuwa kierownik projektu, administrator albo szef. | | |
| Z3 | Wykonawca to jedna osoba z zespołu projektu albo nikt. | osoba spoza zespołu → „Wykonawca musi należeć do zespołu projektu” | |
| Z4 | Wykonawca sam zmienia status swojego zadania (do zrobienia, w toku, do sprawdzenia, zrobione). Anulować może tylko kierownik. Czasu nie wpisuje się na zadania, tylko na projekty (karta tygodniowa). | | |
| Z5 | Komentuje każdy, kto widzi projekt. Komentarz poprawia autor, usuwa autor albo kierownik projektu. Historia zmian zadania (kto, kiedy, co) jest zapisywana automatycznie. Wykonawca dostaje przypomnienie o zadaniach po terminie na ekranie startowym. | | |

## Pulpit szefa i kadr (podstawowe raporty MVP)

Sprawdza: **szef**. Liczenie w `backend/app/dashboard/service.py`. Pulpit widzą szef, administrator i księgowość. Kwoty kosztów widzi tylko szef (D-06).

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| PU1 | Nadgodziny miesiąca bierzemy z ewidencji, gdy miesiąc jest zablokowany. W otwartym miesiącu to szacunek z zatwierdzonych kart (te same reguły E1–E7). | | |
| PU2 | „Blisko budżetu” to projekty, które mają ≥ 80% budżetu godzin. Liczą się godziny ze wszystkich kart, także niezatwierdzonych. | 330 h z 400 h → 83%, na pulpicie | |
| PU3 | Pulpit nie pobiera kursów z NBP, żeby ekran startowy się nie zawieszał. Przy braku kursu pokazuje ostrzeżenie, a kurs pobiera się w raporcie kosztów. | | |

## Eksport do płac (po MVP)

Sprawdzają: **szef, księgowość / biuro rachunkowe**. Kod w `backend/app/worktime/payroll.py`. Pobierają szef, administrator i księgowość, kwoty wynagrodzeń widzi tylko szef (D-06).

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| PL1 | Jeden wiersz na pracownika, który ma ewidencję w miesiącu. Liczby są te same co w ewidencji (PDF/XLSX). Ewidencje powstają przy blokadzie miesiąca, więc w otwartym miesiącu plik jest pusty. | | |
| PL2 | Każdy rodzaj nieobecności, który wystąpił w miesiącu, ma dwie kolumny: dni i godziny. | L4 26–27.10 → „Choroba (L4) [dni]” = 2, „[h]” = 16 | |
| PL3 | Wynagrodzenie to składnik podstawowy ważny na koniec miesiąca (przy zmianie w trakcie miesiąca: późniejszy). Dodatki i premie nie wchodzą do zestawienia. | | |
| PL4 | Plik da się pobrać także przed blokadą i potwierdzeniem, ale wtedy ma na górze ostrzeżenie. | | |
| PL5 | Godziny dziesiętne z dwoma miejscami po przecinku (7 h 30 min = 7,50). CSV: średnik, przecinek dziesiętny, UTF-8 z BOM. Czy biuro potrzebuje innego układu (np. import do konkretnego programu płacowego)? | | |
| PL6 | Każde pobranie jest w dzienniku zdarzeń (kto, kiedy, miesiąc, czy z kwotami). | | |

## Kanban i kalendarz zadań (etap 6b)

Sprawdzają: **szef, kierownik**. Reguły w `backend/app/projects/tasks.py`.

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| KB1 | Tablica ma cztery kolumny: do zrobienia, w toku, do sprawdzenia i zrobione. Zadania anulowane nie są na tablicy (widać je na liście „Wszystkie”). | | |
| KB2 | Przeciągać może ten, kto może zmienić status (Z4). Przeniesienie do innej kolumny to zmiana statusu i trafia do historii zadania. Sama zmiana kolejności w kolumnie nie trafia do historii. | | |
| KB3 | Nowe zadanie i zadanie, którego status zmieniono inaczej niż przeciąganiem, trafia na koniec kolumny. | | |
| KB5 | Załączniki zadania dodaje każdy, kto widzi projekt (jak komentarze). Usuwa autor albo kierownik projektu. Usunięcie zadania usuwa jego pliki z serwera. | | |
| KB4 | Kalendarz pokazuje zadania z terminem (bez anulowanych) ze wszystkich projektów, które użytkownik widzi. W „Moich zadaniach” są tylko moje. Zakres jednego zapytania to najwyżej 100 dni. | | |

## Dokumenty pracownika (po MVP)

Sprawdzają: **szef, administrator**. Reguły w `backend/app/documents/service.py`.

| Nr | Założenie | Przykład | Decyzja |
|---|---|---|---|
| DP1 | Dokumenty prowadzą kadry: szef, administrator i księgowość. | | |
| DP2 | Umowy i aneksy zawierają wynagrodzenie, więc widzi je i dodaje tylko szef (D-06). Pracownik widzi wszystkie swoje dokumenty, także umowy, ale ich nie zmienia. Kierownik widzi tylko terminy badań lekarskich i szkoleń BHP swojego zespołu (ekran „Terminy dokumentów” i przypomnienie), bez plików i bez listy dokumentów w kartotece. | | Karol 2026-12-07: kierownik widzi terminy badań i BHP zespołu |
| DP3 | Przypomnienie przychodzi 30 dni przed końcem ważności i po terminie. Liczy się najnowszy dokument danego rodzaju (badania, BHP) albo o tej samej nazwie (uprawnienia, certyfikaty, inne). Tylko osoby, które nadal współpracują z firmą. | badania do 19.12, nowe do 2028 → przypomnienie znika | |
| DP4 | Wpis może nie mieć pliku (np. papierowy oryginał w teczce). Plik można dodać później. | | |
| DP5 | Pliki: PDF, JPG, PNG, DOCX, XLSX, najwyżej 10 MB, typ sprawdzany po zawartości. | zdjęcie z telefonu JPG – tak; HEIC – nie (telefon zwykle zapisuje JPG przy wysyłce) | |
| DP6 | Dodanie, zmiana, usunięcie i każde pobranie dokumentu zapisują się w dzienniku zdarzeń. | | |
| DP7 | Usunięcie dokumentu usuwa plik z serwera. Zostaje w kopiach zapasowych z wcześniejszych dni (do 30 dni). | | |
