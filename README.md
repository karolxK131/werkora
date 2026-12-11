# Werkora

Jeden program dla firm instalacyjnych: **Czas pracy**, **Wyceny** i **Projektowanie** z jednym logowaniem
i przełącznikiem modułów u góry ekranu. Plan scalenia i decyzje: [`docs/PLAN_SCALENIA.md`](docs/PLAN_SCALENIA.md).

## Stan

| Krok | Zakres | Status |
|---|---|---|
| 1 | Jedno repozytorium z pełną historią trzech programów, wspólne CI z dotychczasowymi testami | zrobione |
| 2 | Platforma: wspólne konta, firmy, role w modułach, powłoka z logowaniem i przełącznikiem; Wyceny w platformie | następny |
| 3 | Czas pracy w platformie (UUID, RLS, wspólne konta) | – |
| 4 | Projektowanie (Planer) w powłoce, praca offline, instalacja na komputerze (PWA) | – |
| 5 | Migracja danych i wspólne wdrożenie (staging) | – |
| 6 | Licencje ze sklepu Werkora | – |

## Struktura

```
apps/wyceny/   Wyceny          (z repo wyceny, gałąź claude/project-thread-wethag = PR #10, nowy wygląd)
apps/czas/     Czas pracy      (z repo kadry-czas, main)
apps/planer/   Projektowanie   (z repo planer-instalacji, gałąź claude/project-thread-lrpfqj = PR #4 + #5, PWA)
docs/          plan scalenia i dokumentacja wspólna
```

Historia każdego programu jest zachowana (`git subtree`): `git log -- apps/czas` pokazuje pełną historię Czasu pracy.
Na tym etapie programy działają tak jak dotąd, każdy osobno – instrukcje uruchomienia i testów są w README
w ich katalogach. Stare repozytoria zostają jako archiwum.

## CI

Każdy program ma własny workflow (`.github/workflows/{wyceny,czas,planer}.yml`) z dokładnie tymi samymi testami
co w starym repozytorium, uruchamiany przy zmianach w jego katalogu. Publikacja obrazów Wycen do GHCR jest na razie
wyłączona – wróci we wspólnym wdrożeniu (krok 5).
