# Umowa powierzenia przetwarzania danych osobowych – PROJEKT DO PRZEGLĄDU PRZEZ PRAWNIKA

> Projekt techniczny przygotowany na podstawie faktycznego działania aplikacji. Nie jest poradą prawną. Docelowo
> akceptowany przy zakładaniu firmy w aplikacji (E7-05b, etap 7b) jako załącznik do regulaminu.

**Strony:** Firma korzystająca z aplikacji („Administrator”) oraz […nazwa, adres, NIP…] („Podmiot przetwarzający”).

## § 1. Przedmiot i czas trwania
1. Administrator powierza Podmiotowi przetwarzającemu przetwarzanie danych osobowych w celu świadczenia usługi
   aplikacji do wycen i ofert elektrycznych („Usługa”) na zasadach regulaminu.
2. Umowa obowiązuje przez czas korzystania z Usługi oraz okres potrzebny do usunięcia danych zgodnie z § 9.

## § 2. Charakter, cel, rodzaj danych i kategorie osób
1. Charakter i cel: przechowywanie, porządkowanie, udostępnianie Administratorowi, tworzenie dokumentów (wyceny,
   oferty PDF, zestawienia XLSX), kopie zapasowe i odtwarzanie, usuwanie.
2. Kategorie osób: klienci Administratora (inwestorzy i ich osoby kontaktowe), pracownicy i współpracownicy
   Administratora korzystający z aplikacji.
3. Rodzaje danych: imię i nazwisko lub nazwa, adres, adres inwestycji, e-mail, telefon, NIP, notatki; dane kont:
   e-mail, imię i nazwisko, rola, dane logowania (skrót hasła, zaszyfrowany sekret TOTP), historia logowań (IP,
   przeglądarka).
4. Administrator nie wprowadza danych szczególnych kategorii (art. 9 i 10 RODO). **Do prawnika:** sformułowanie.

## § 3. Obowiązki Podmiotu przetwarzającego (art. 28 ust. 3)
1. Przetwarza dane wyłącznie na udokumentowane polecenie Administratora – poleceniem są działania Administratora
   w aplikacji (np. wpisanie, eksport, anonimizacja, wniosek o usunięcie firmy) oraz niniejsza umowa.
2. Zapewnia, że osoby upoważnione do przetwarzania zobowiązały się do zachowania tajemnicy.
3. Stosuje środki z art. 32 opisane w załączniku nr 1 (SRODKI_ART32.md).
4. Korzysta z dalszych podmiotów przetwarzających na zasadach § 5.
5. Pomaga Administratorowi wywiązać się z obowiązku odpowiadania na żądania osób – aplikacja udostępnia: eksport
   danych klienta (JSON + oferty PDF), anonimizację klienta, eksport wszystkich danych firmy.
6. Pomaga w zapewnieniu zgodności z art. 32–36 (bezpieczeństwo, zgłaszanie naruszeń, ocena skutków) – w zakresie
   informacji o Usłudze.
7. Po zakończeniu Usługi usuwa dane zgodnie z § 9.
8. Udostępnia informacje niezbędne do wykazania zgodności i umożliwia audyty na zasadach § 7.

## § 4. Naruszenia ochrony danych
1. Podmiot przetwarzający zgłasza Administratorowi naruszenie bez zbędnej zwłoki, nie później niż w ciągu
   **[…24…] godzin** od jego stwierdzenia, przekazując informacje z art. 33 ust. 3 w zakresie, w jakim je posiada
   (szablon: PROCEDURA_INCYDENTU.md, załącznik B).
2. **Do prawnika:** termin (24 h / 36 h / 48 h) – Administrator ma 72 h na zgłoszenie do PUODO.

## § 5. Dalsi podmioci przetwarzający
1. Administrator udziela ogólnej zgody na korzystanie z podmiotów wymienionych w załączniku nr 2
   (PODPRZETWARZAJACY.md).
2. O zamiarze zmiany Podmiot przetwarzający informuje z wyprzedzeniem […30…] dni (e-mail do Właściciela firmy /
   komunikat w aplikacji). Administrator może zgłosić sprzeciw; brak porozumienia uprawnia do wypowiedzenia Usługi.
3. Dalszy podmiot jest związany obowiązkami ochrony danych nie mniejszymi niż w tej umowie.

## § 6. Miejsce przetwarzania
Dane przechowywane są w Europejskim Obszarze Gospodarczym. Przekazanie poza EOG tylko na podstawie rozdziału V RODO
i po poinformowaniu Administratora. **Do prawnika:** Sentry (USA, region danych UE, bez danych osobowych).

## § 7. Audyt
Podmiot przetwarzający udostępnia na żądanie: opis środków bezpieczeństwa, raport z ostatniego testu bezpieczeństwa
(skan OWASP ZAP, test penetracyjny – po etapie 7b), wyniki testów odtwarzania kopii. Audyt na miejscu – po
uzgodnieniu terminu z wyprzedzeniem […14…] dni, na koszt Administratora, nie częściej niż raz w roku, chyba że
wystąpiło naruszenie. **Do prawnika:** zakres i koszty.

## § 8. Odpowiedzialność
**Do prawnika** – zgodnie z regulaminem i art. 82 RODO.

## § 9. Usunięcie lub zwrot danych
1. Administrator może w każdej chwili pobrać pełny eksport danych firmy (JSON + wszystkie dokumenty) – funkcja
   w aplikacji (Ustawienia → Bezpieczeństwo i dane firmy).
2. Wniosek Właściciela o usunięcie firmy rozpoczyna okres karencji **30 dni** (można go cofnąć); po jego upływie
   wszystkie dane firmy są usuwane z bazy i magazynu dokumentów. Konta użytkowników należących także do innych firm
   pozostają (bez danych tej firmy).
3. Dane w kopiach zapasowych wygasają wraz z cyklem kopii: […14…] kopii pełnych i odpowiadające im dzienniki WAL,
   najpóźniej po […35…] dniach (blokada obiektów w magazynie kopii uniemożliwia wcześniejsze usunięcie – ochrona przed
   ransomware). Do tego czasu kopie są zaszyfrowane i nie są używane do innych celów niż odtworzenie po awarii.
   **Do prawnika:** czy taki opis wystarcza (art. 28 ust. 3 lit. g).

Załączniki: 1 – SRODKI_ART32.md, 2 – PODPRZETWARZAJACY.md.
