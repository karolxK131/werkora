# Werkora

Jeden program dla firm instalacyjnych: **Czas pracy**, **Wyceny** i **Projektowanie** z jednym logowaniem
i przełącznikiem modułów u góry ekranu. Plan scalenia i decyzje: [`docs/PLAN_SCALENIA.md`](docs/PLAN_SCALENIA.md).

## Stan

| Krok | Zakres | Status |
|---|---|---|
| 1 | Jedno repozytorium z pełną historią trzech programów, wspólne CI z dotychczasowymi testami | zrobione |
| 2 | Platforma w backendzie Wycen: wspólne konta, moduły firmy (`tenant_modules`), role w modułach, `GET /api/platform/me`; przełącznik modułów i ekran logowania Werkora | zrobione |
| 3a | Czas pracy na wspólnym logowaniu (most: sesja platformy sprawdzana przez HTTP, jedna firma), niebieski akcent | zrobione |
| 3b | Czas pracy w pełni w platformie (UUID, RLS, jeden proces) | później – [D-W1](docs/DECISIONS.md) |
| 4 | Projektowanie w trybie Werkora: zielony akcent, przełącznik, licencja offline 7 dni | zrobione |
| 5 | Jedna domena: Caddy kieruje `/`, `/czas/`, `/plan/` ([`deploy/werkora`](deploy/werkora/README.md)); staging | konfiguracja gotowa, serwer – decyzja Karola |
| 6 | Licencje ze sklepu Werkora | – |

### Tryb Werkora

Każda aplikacja nadal buduje się samodzielnie (bez zmian dla obecnych użytkowników). Tryb wspólnego programu
włącza zmienna przy budowaniu `VITE_WERKORA=1` (Czas pracy pod `/czas/`, Projektowanie pod `/plan/`),
a w backendzie Czasu pracy `PLATFORM_URL` + `PLATFORM_TENANT_ID`. Przełącznik modułów to jeden komponent
w `packages/werkora-ui/`, kopiowany do aplikacji przez `node scripts/sync-werkora-ui.mjs` (CI pilnuje zgodności).

## Struktura

```
apps/wyceny/   Wyceny          (z repo wyceny, gałąź claude/project-thread-wethag = PR #10, nowy wygląd)
apps/czas/     Czas pracy      (z repo kadry-czas, main)
apps/planer/   Projektowanie   (z repo planer-instalacji, gałąź claude/project-thread-lrpfqj = PR #4 + #5, PWA)
packages/werkora-ui/  wspólne komponenty (przełącznik modułów)
deploy/werkora/  jedna domena: Caddy + Wyceny/platforma + Czas pracy + Projektowanie (compose, staging)
docs/          plan scalenia, decyzje (DECISIONS.md)
```

Historia każdego programu jest zachowana (`git subtree`): `git log -- apps/czas` pokazuje pełną historię Czasu pracy.
Instrukcje uruchomienia i testów każdego programu są w README w ich katalogach. Stare repozytoria zostają
jako archiwum.

## CI

Każdy program ma własny workflow (`.github/workflows/{wyceny,czas,planer}.yml`) z dokładnie tymi samymi testami
co w starym repozytorium, uruchamiany przy zmianach w jego katalogu. Publikacja obrazów Wycen do GHCR jest na razie
wyłączona – wróci we wspólnym wdrożeniu (krok 5).
