# Przegląd UX i paleta „grafit z bursztynem” (2026-12-08)

Paleta (Karol): akcent **#D97706**, nagłówki **#374151**, tło **#FAFAF9**. Wartości są tylko w
`frontend/src/theme.ts` (palety `amber`, `graphite`, znaczenia `TONE`, zmienne `--app-*`);
komponenty używają nazw, nie kodów kolorów. `theme.test.ts` liczy kontrast WCAG i zatrzyma CI,
jeśli zmiana palety go zepsuje.

## Kontrast (WCAG 2.1 AA)

| Para | Kontrast | Decyzja |
|---|---|---|
| biały tekst na #D97706 | 3,2:1 ✗ | przycisk bursztynowy ma ciemny tekst #1C1917 – 5,5:1 |
| #D97706 jako tekst/link na tle | 3,1:1 ✗ | linki i tekst akcentu w amber-7 #B45309 – 4,8:1 |
| szary „dimmed” Mantine #868E96 na tle | 3,2:1 ✗ (88 miejsc) | #6B7280 – 4,6:1 |
| biały na morskim przycisku „Zatwierdź” | 2,6:1 ✗ | automatyczny ciemny tekst (autoContrast) |
| tekst odznak statusów (light) | 3–4:1 ✗ | ciemniejsze odcienie (8–9) – ≥ 4,5:1 |
| #374151 nagłówki na #FAFAF9 | 9,9:1 ✓ | |
| logo amber-5 na grafitowym pasku | 4,8:1 ✓ | |

## Znalezione problemy i co zrobiono

| # | Problem | Waga | Stan |
|---|---|---|---|
| 1 | Kolory wpisane na sztywno w ~60 miejscach (teal, blue, orange…), brak jednego źródła | wysoka | ✅ tokeny `TONE` + `theme.ts` |
| 2 | Niewystarczający kontrast: szary tekst pomocniczy, biały tekst na kolorowych przyciskach, odznaki | wysoka | ✅ (tabela wyżej) |
| 3 | Ostrzeżenie (pomarańcz) mylące się z nowym akcentem | średnia | ✅ czerwieńszy pomarańcz #EA580C dla ostrzeżeń |
| 4 | Menu: 15 płaskich pozycji, trudno znaleźć ekran | wysoka | ✅ grupy: Moja praca / Zespół / Rozliczenia / Administracja / Konto |
| 5 | Brak informacji, że coś czeka (karty, wnioski urlopowe) poza stroną Start | średnia | ✅ liczniki przy „Zatwierdzanie kart” i „Urlopy – decyzje” |
| 6 | Aktywna pozycja menu wyróżniona tylko kolorem; menu jako przyciski (bez „otwórz w nowej karcie”) | średnia | ✅ pasek + pogrubienie, linki `<a>`, `aria-current` |
| 7 | Kanban: karty zadań nieosiągalne z klawiatury | wysoka (dostępność) | ✅ Tab + Enter/Spacja |
| 8 | Kanban: puste kolumny bez treści, słabo widoczne miejsce upuszczenia | niska | ✅ „Brak zadań” / „Upuść tutaj”, przerywana ramka |
| 9 | Zadanie po terminie oznaczone tylko czerwoną datą | średnia | ✅ dopisek „po terminie” |
| 10 | Kalendarz: „dziś” niebieskie (spoza palety), weekendy nieodróżnione, brak powrotu do bieżącego miesiąca | średnia | ✅ bursztynowa ramka „dziś”, szare weekendy, przycisk „Dziś” |
| 11 | Widok zadań (lista/tablica/kalendarz) resetuje się po powrocie | niska | ✅ zapamiętany w przeglądarce |
| 12 | Przypomnienia na Start rozróżnione tylko kolorem kropki | średnia | ✅ ikony (pilne / uwaga / informacja) |
| 13 | Brak widocznego fokusu klawiatury w części elementów | średnia | ✅ bursztynowy obrys `:focus-visible` |
| 14 | Ikona w przeglądarce to logo Vite | niska | ✅ własna ikona (zegar, grafit + bursztyn), `theme-color` |
| 15 | Małe ikony-przyciski na telefonie (< 44 px) | średnia | ✅ min. 44 px na telefonie |

## Na później (propozycje)

1. **Kanban na telefonie i z klawiatury** – zmiana statusu bez przeciągania (menu „Przenieś do…” na karcie).
2. **Karta tygodniowa** – szybkie „jak wczoraj”/kopiuj dzień i podsumowanie tygodnia przyklejone na dole na telefonie.
3. **Puste stany z akcją** – np. „Brak pracowników → Dodaj pierwszego”, „Brak projektów → Utwórz projekt”.
4. **Okruszki/tytuł strony w nagłówku** – na telefonie nie widać, na którym ekranie się jest.
5. **Tabele na telefonie** (Pracownicy, Zatwierdzanie, Koszty) – układ kart zamiast przewijania w bok.
6. **Kalendarz zadań** – zaznaczanie świąt z ustawień firmy, „+N więcej” przy wielu zadaniach w dniu.
7. **Tryb ciemny** – dopracować grafitowe tła (obecnie domyślne ciemne Mantine z bursztynowym akcentem).
8. **Audyt czytnikiem ekranu** (NVDA/VoiceOver) i automatyczny axe w testach E2E.
