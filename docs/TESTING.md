# TESTING

## Poziomy testów
| Poziom | Narzędzie | Co obejmuje | Gdzie |
|---|---|---|---|
| Jednostkowe | Vitest | geometria i przekształcenia współrzędnych, komendy i cofanie, numeracja, zestawienia, pomiary, serializacja i migracje | `src/**/*.test.ts` |
| Integracyjne | Vitest + jsdom + Testing Library | store + narzędzia + komponenty (np. wstawienie symbolu przez narzędzie zmienia model) | `src/**/*.test.tsx` |
| End-to-end | Playwright (Chromium) | scenariusze z kryteriów akceptacji MVP na prawdziwych PDF | `e2e/*.spec.ts` |
| Wydajność | Playwright, osobny projekt `perf` | otwarcie dużego PDF, 2000+ symboli, FPS przy przesuwaniu | `e2e/perf/*.spec.ts` |

## Zasady
- Żadnych `skip`/`only` w repo; CI kończy się błędem, gdy je wykryje.
- Każda komenda edycji ma test: wykonanie, cofnięcie, ponowienie, a stan po cofnięciu jest równy stanowi wyjściowemu.
- Współrzędne testowane przy zoomie 0,25 / 1 / 4 / 16 i obrocie widoku 0/90/180/270 oraz dla stron z `/Rotate` i przesuniętym CropBox.
- PDF testowe generowane skryptem (`scripts/make-fixtures`) – brak cudzych dokumentów w repo.

## Uruchamianie
```
npm test          # Vitest
npm run e2e       # Playwright
npm run e2e:perf  # testy wydajności
```

## Wyniki
Brak (etap 1, brak kodu).
