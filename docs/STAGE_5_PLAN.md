# Plan etapu 5 – historia i niezmienność kosztorysów

Stan: **zaakceptowany 2026-12-05 z rekomendacjami H-1…H-6**; 5a scalona jako 0.6.0; 5b wykonana 2026-12-06 (raport w IMPLEMENTATION_STATUS) – czeka na akceptację. Interpretacja H-3: blokada we wszystkich statusach po wysłaniu oferty. Wersja bazowa: 0.5.0 (`main`, etap 4a scalony). Gałąź: `etap-5`.
Etap 4b (rejestracja, zaproszenia, reset e-mailem) odłożony decyzją Karola z 2026-12-05 – wrócimy do niego,
gdy będzie domena i DNS dla EmailLabs.

## 1. Cel

Wystawiona oferta i zatwierdzona wersja kosztorysu nigdy się nie zmieniają: ani po zmianie cen, stawek,
narzutów, VAT i danych firmy, ani po poprawce w silniku. Każdą zmianę ustawień, które wpływają na
wyceny, da się prześledzić (kto, kiedy, poprzednia wartość).

## 2. Stan wyjściowy (0.5.0) – sprawdzony w kodzie

| Obszar | Teraz | Problem |
|---|---|---|
| Pozycje kosztorysu | składniki kopiowane z cenami i normami w chwili dodania (snapshot) | działa – zostaje bez zmian |
| Wersje projektu | `project_versions`: pełny stan JSON + sumy; brak statusu | wersji nie da się „zatwierdzić”; projekt po wysłaniu oferty można dalej edytować bez śladu w statusie |
| Oferta PDF | przy pobraniu **generowana od nowa** z zamrożonej wersji, ale z **bieżącymi danymi firmy i logo** (H-01) i bieżącym silnikiem | ponowne pobranie może dać inny dokument niż wysłany klientowi |
| Warianty w ofercie | sumy wariantów liczone przy pobraniu z **bieżących** projektów | stara oferta pokazuje dzisiejsze ceny wariantów – znalezione przy przeglądzie do tego planu |
| Pliki | logo w bazie; brak magazynu plików | nie ma gdzie trzymać archiwum dokumentów |
| Zestawy | numer wersji rośnie przy zmianie, ale **poprzedni skład nie jest zapisywany** | nie da się odtworzyć, z jakiego składu zestawu powstała pozycja |
| Stawki, współczynniki, narzuty domyślne, VAT | zmiana nadpisuje wartość; w dzienniku tylko „update” | brak poprzedniej wartości (W-3) |
| Ceny materiałów | historia tylko dopisywana | działa – zostaje |

## 3. Zadania

| ID | Zadanie | Kryterium ukończenia | Testy |
|---|---|---|---|
| E5-01 | Moduł dokumentów: tabela `documents` (firma, rodzaj, SHA-256, rozmiar, typ, autor, data), magazyn przez adapter: **dysk lokalny** (Windows, dev) i **S3-kompatybilny** (produkcja; w dev i CI MinIO). Pliki tylko przez backend z kontrolą firmy i roli; klucz obiektu nie zawiera danych osobowych | plik innej firmy = 404; uszkodzony plik (inny SHA-256) = błąd, nie podmiana | testy izolacji plików (generowane jak w 3b), test obu adapterów |
| E5-02 | Archiwalna oferta: przy wystawieniu PDF zapisywany w `documents` razem z opcjami (rodzaj, język, rozbicie, warianty) i kopią danych firmy; ponowne pobranie = **te same bajty** (sprawdzany SHA-256). Warianty zamrażane w chwili wystawienia. Rozbicie kosztów (wewnętrzne) – osobny dokument, tylko dla ról z kosztami | zmiana danych firmy, logo, cen, stawek lub silnika nie zmienia pobranej oferty | test API: wystaw → zmień wszystko → pobierz → identyczny SHA-256 |
| E5-03 | Zatwierdzanie wersji: status wersji `draft/approved`, zatwierdza Kosztorysant/Admin; zatwierdzona wersja tylko do odczytu (także dla operatora przez API). Wystawienie oferty zatwierdza wersję. Projekt w statusie „wysłana”/„zaakceptowana” – edycja zablokowana; „Wróć do wyceny” zmienia status z wpisem w dzienniku (wysłane oferty zostają nietknięte) | zatwierdzonej wersji nie da się zmienić ani usunąć; edycja zablokowanego projektu = 409 z komunikatem | testy API + macierz ról |
| E5-04 | Historia składu zestawów: każda zmiana zapisuje pełny skład poprzedniej wersji (`assembly_versions`); pozycja kosztorysu wskazuje wersję zestawu, z której powstała (`source_version` już istnieje) | każdą wersję zestawu można wyświetlić; pozycja → właściwa wersja | testy API |
| E5-07 | Historia ustawień wpływających na wyceny: stawki robocizny, współczynniki trudności, domyślne narzuty, stawki VAT, warunki firmy – tabela zmian (co, stara → nowa wartość, kto, kiedy) zapisywana w tej samej transakcji; widok „Historia zmian” w interfejsie (bez kosztów dla Pracownika) | każda zmiana ma datę, autora i poprzednią wartość | testy API |
| E5-05 | Testy niezmienności: zmiana cen materiałów, stawek, narzutów domyślnych, VAT, danych firmy, składu zestawu, a nawet podmiana silnika na „zepsuty” → istniejące wersje, sumy i pobrane oferty bez zmian co do grosza i bajtu; odtworzenie wersji daje te same sumy | wszystkie zielone na SQLite, PostgreSQL, PostgreSQL + RLS | `pytest` |
| E5-08 | Interfejs: znacznik „zatwierdzona” i blokada edycji, przycisk „Wróć do wyceny”, lista dokumentów oferty z SHA-256, podgląd wersji zestawu, historia zmian ustawień | – | Vitest + test w przeglądarce |

**Poza tym etapem:** E5-06 (VAT 8/23 na pozycji, ceny stałe wobec narzutów) – nadal czeka na księgowego
(D-11, zmiana obliczeń wymaga testów porównawczych i Twojej zgody; M-01 nietknięty).

Nakład (roadmapa, bez E5-06): ok. 8–11 osobodni. Proponuję dwie części z raportem cząstkowym:
**5a** – E5-01, E5-02 (archiwum ofert, naprawa H-01 i wariantów); **5b** – E5-03, E5-04, E5-07, E5-05, E5-08.

## 4. Ważne skutki

- **Oferty wystawione przed 0.6.0** nie mają zapisanego oryginału PDF – nie da się go odtworzyć zgodnie
  z prawdą. Proponuję: przy pierwszym pobraniu po aktualizacji generujemy dokument z zamrożonej wersji
  (jak dziś), zapisujemy go z oznaczeniem „odtworzona po aktualizacji, nie oryginał wysłany klientowi”
  i od tej chwili zwracamy te same bajty (H-4). Baza produkcyjna startuje pusta (D-07), więc dotyczy to
  tylko Twoich danych testowych.
- **Windows (SQLite):** archiwum w katalogu `backend\documents` obok bazy; kopia zapasowa (`app.backup`)
  obejmie ten katalog – inaczej odtworzenie bazy bez plików zgubiłoby oryginały ofert.
- Projekt po wysłaniu oferty trzeba świadomie „cofnąć do wyceny”, żeby go zmienić – to celowe (H-3).

## 5. Decyzje do potwierdzenia

| Nr | Pytanie | Rekomendacja |
|---|---|---|
| H-1 | Magazyn plików | **adapter: dysk lokalny + S3-kompatybilny**; w dev/CI MinIO (w realizacji: SeaweedFS – MinIO Community przestał publikować obrazy; kod używa standardowego API S3). Konkretnego dostawcę S3 w UE wybieramy w etapie 6 razem z serwerem (D-01) – kod się nie zmieni. |
| H-2 | Co archiwizujemy | **PDF dla klienta zawsze**; wersję wewnętrzną z rozbiciem kosztów – też jako dokument, ale pobierają ją tylko role z kosztami. |
| H-3 | Blokada po wysłaniu | **blokada edycji w statusach „wysłana” i „zaakceptowana”**, odblokowanie przyciskiem „Wróć do wyceny” (Kosztorysant/Admin, wpis w dzienniku). Alternatywa: tylko zatwierdzanie wersji bez blokady projektu. |
| H-4 | Oferty sprzed 0.6.0 | **odtworzenie przy pierwszym pobraniu z wyraźnym oznaczeniem**, bez udawania oryginału. |
| H-5 | Historia ustawień | **jedna tabela zmian** (stara/nowa wartość, autor, czas) zamiast wersjonowania każdej tabeli; wyceny i tak mają własne kopie wartości. |
| H-6 | Podział | **5a teraz (archiwum ofert, H-01), 5b po raporcie cząstkowym.** |

## 6. Kryteria akceptacji etapu 5

1. Wszystkie dotychczasowe testy zielone (SQLite, PostgreSQL, PostgreSQL + RLS); testy złote i referencyjne bez zmian.
2. Ponowne pobranie oferty zwraca identyczne bajty po zmianie danych firmy, logo, cen, stawek, narzutów, VAT, wariantów i silnika.
3. Zatwierdzonej wersji nie da się zmienić ani usunąć żadną trasą; macierz ról to potwierdza.
4. Każda wersja zestawu i każda zmiana ustawień z punktu E5-07 jest odtwarzalna (wartość, autor, czas).
5. Pliki izolowane per firma (test generowany); uszkodzony plik wykrywany po SHA-256.
6. Kopia zapasowa i odtworzenie obejmują pliki (ćwiczenie odtworzenia na SQLite i PostgreSQL).
7. Raport etapu i Twoja akceptacja przed scaleniem (0.6.0) i etapem 6.

## 7. Ryzyka

| Ryzyko | Zabezpieczenie |
|---|---|
| plik w magazynie i wiersz w bazie rozjadą się (awaria w połowie zapisu) | zapis pliku przed zatwierdzeniem transakcji, SHA-256 w bazie, polecenie sprawdzające spójność (`python -m app.documents check`) |
| kopia bazy bez plików | `app.backup` obejmuje katalog dokumentów; w S3 wersjonowanie obiektów (etap 6) |
| blokada utrudni codzienną pracę | „Wróć do wyceny” jednym kliknięciem; nowe oferty to nowe wersje, stare zostają |
| zmiana silnika zmieni stare sumy | oferty jako zapisane PDF + sumy w wersji; test z „zepsutym” silnikiem |

## 8. Wycofanie

Każda migracja z downgrade; kopia bazy (i katalogu dokumentów) przed migracją. Kod: `git revert`
scalenia `etap-5`. Wycofanie nie usuwa zapisanych plików ofert.
