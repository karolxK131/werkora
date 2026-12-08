# TESTING

## Poziomy testów
| Poziom | Narzędzie | Co obejmuje | Gdzie |
|---|---|---|---|
| Jednostkowe | Vitest | macierze i przeliczenia widoku (zoom 0,25–16 × obrót 0/90/180/270), przestrzeń PDF vs pdf.js (/Rotate + CropBox), historia cofania, komendy edycji (każda: wykonanie + cofnięcie = stan wyjściowy), numeracja, biblioteka symboli, pomiary i kalibracja, zestawienia, CSV | `src/**/*.test.ts` |
| Integracyjne | Vitest (node) | format `.planer` (zapis/odczyt, suma SHA-256, migracje, odrzucanie błędnych plików), eksport PDF (pozycje elementów odczytane przez pdf.js, strony obrócone, nienaruszony oryginał, załącznik projektu, polskie znaki) | `src/io/*.test.ts` |
| End-to-end | Playwright (Chromium) | przeglądarka PDF, edytor, linie/pomiary/legenda, pełny cykl MVP, wersje, autozapis, menu kontekstowe | `e2e/*.spec.ts` |
| Wydajność | Playwright, projekt `perf` | 50 stron A1, 2000 symboli (FPS przesuwania, czas cofania) | `e2e/performance.spec.ts` |

## Zasady
- Żadnych `skip`/`only` – CI kończy się błędem, gdy je wykryje (`forbidOnly` + grep).
- Każda komenda edycji ma test cofania.
- PDF testowe generowane skryptem `npm run fixtures` – brak cudzych dokumentów w repo.

## Uruchamianie
```
npm test            # Vitest (jednostkowe + integracyjne)
npm run e2e         # Playwright (wymaga: npx playwright install chromium)
npm run e2e:perf    # testy wydajności
PW_CHROME_PATH=/usr/bin/google-chrome npm run e2e   # z lokalnie zainstalowanym Chrome
```

## Wyniki (2026-12-08, v0.3.0 – komputer i tablet)
| Zestaw | Wynik |
|---|---|
| Vitest | 76/76 ✔ (nowe: rozpoznawanie i zmniejszanie zdjęć) |
| Playwright e2e | 41/41 ✔ – nowe `e2e/tablet.spec.ts` (ekran 1024×768 z dotykiem, gesty przez CDP `Input.dispatchTouchEvent`: szuflady paneli i cele ≥ 40 px, szczypanie, przesuwanie palcem, stuknięcie wstawia symbol, przeciąganie symbolu, przytrzymanie = menu, trasa zakończona podwójnym stuknięciem) i `e2e/pwa.spec.ts` (JPG jako strona + kalibracja + eksport PDF, PNG i zmniejszanie dużego zdjęcia, manifest i ikony, uruchomienie bez internetu z service workera) |
| Wydajność | 2/2 ✔ – 2000 symboli: przesuwanie ~60 FPS, powiększanie klatka po klatce (szczypanie) ~54 FPS (próg 30) |
| Kontrast | 13/13 ✔ |

Testy dotyku działają na emulacji w Chrome; prawdziwy tablet trzeba sprawdzić ręcznie (KI-13).

## Wyniki (2026-12-08, UX i paleta „Grafit z bursztynem”)
| Zestaw | Wynik |
|---|---|
| Vitest | 74/74 ✔ |
| Playwright e2e | 34/34 ✔ (nowe w `e2e/ux.spec.ts`: ekran startowy z przyciskiem otwierania, pasek stanu z aktywnym narzędziem i nazwy przycisków) |
| Wydajność | 2/2 ✔ – 2000 symboli: przesuwanie ~60 FPS (próg 30) |
| Kontrast | `npm run check:contrast` – 13/13 par ≥ WCAG AA |

## Wyniki (2026-12-06, v0.2.0 – etap 12)
| Zestaw | Wynik |
|---|---|
| Vitest | 74/74 ✔ (nowe: `commands/rooms.test.ts`, piony/materiały w `summary.test.ts`, obrys w eksporcie PDF, migracja v1→v2) |
| Playwright e2e | 32/32 ✔ (nowe: `e2e/rooms.spec.ts` – obrys i zestawienie, edycja wierzchołka z cofaniem, ustawienia projektu i skala symboli) |
| Wydajność | 2/2 ✔ – pierwsza strona 50×A1 ~0,4 s; 2000 symboli: przesuwanie ~60 FPS, cofnięcie ~30 ms |

Uwaga: test F1 czeka na atrybut `html[data-ready]` (skróty rejestrowane w efekcie Reacta) – wcześniej mógł nacisnąć klawisz przed rejestracją.

## Wyniki (2026-12-06, v0.1.0)
| Zestaw | Wynik |
|---|---|
| Vitest | 58/58 ✔ (13 plików) |
| Playwright e2e | 29/29 ✔ (27 funkcjonalnych + 2 wydajnościowe) |
| Wydajność | pierwsza strona z 50×A1: ~0,5 s (próg 3 s); 5 przełączeń stron: ~0,2 s; 2000 symboli: render ~0,27 s, przesuwanie 40–55 FPS (próg 30), cofnięcie ~40 ms |

Pokrycie kryteriów akceptacji MVP (PROJECT_MASTER_PLAN §6): wszystkie 15 punktów mają testy automatyczne; pkt 3 (ostrość przy 800%) sprawdzany przez rozdzielczość warstwy detalu (≥ zoom × DPR), bez porównania obrazów z referencją.
