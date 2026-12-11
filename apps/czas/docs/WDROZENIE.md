# Wdrożenie na VPS (D-04: własny serwer w UE z Dockerem)

Wynik: aplikacja pod `https://twoja-domena` z automatycznym certyfikatem, codzienną kopią bazy, comiesięczną próbą odtworzenia i aktualizacją jednym poleceniem. Pliki są w katalogu `deploy/`.

Schemat: Internet → **Caddy** (HTTPS, porty 80/443) → **aplikacja** (FastAPI + interfejs) → **PostgreSQL**. Baza i aplikacja nie mają portów na zewnątrz.

## 1. Co kupić (robi Karol)

- **VPS w UE**: Ubuntu 24.04 LTS, co najmniej 2 vCPU, 2–4 GB RAM i 40 GB dysku. Do jednej firmy i kilkudziesięciu osób to wystarczy z zapasem. Przykłady dostawców z centrami danych w UE: Hetzner (Niemcy/Finlandia), OVHcloud (Francja/Polska). Wybierz lokalizację w UE, bo to dane osobowe pracowników (RODO).
- **Domena albo subdomena**, np. `kadry.twojafirma.pl`. W DNS ustaw rekord **A** na adres IP serwera.
- **Miejsce na kopie poza serwerem** (zalecane), np. Backblaze B2, Hetzner Storage Box albo OVH Object Storage. Wystarczy kilka GB.

## 2. Przygotowanie serwera (jednorazowo, ok. 30 min)

Zaloguj się jako root (`ssh root@IP`) i wykonaj:

```bash
# aktualizacje i automatyczne łatki bezpieczeństwa
apt update && apt -y upgrade && apt -y install unattended-upgrades ufw git curl
dpkg-reconfigure -plow unattended-upgrades

# zwykły użytkownik z kluczem SSH (logowanie hasłem i jako root wyłączone)
adduser --disabled-password --gecos "" kadry && usermod -aG sudo kadry
mkdir -p /home/kadry/.ssh && cp ~/.ssh/authorized_keys /home/kadry/.ssh/ && chown -R kadry:kadry /home/kadry/.ssh
sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication no/; s/^#\?PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config
systemctl restart ssh

# firewall: tylko SSH, HTTP i HTTPS
ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable

# Docker
curl -fsSL https://get.docker.com | sh && usermod -aG docker kadry
```

Uwaga: Docker sam otwiera porty 80 i 443 Caddy, co jest zamierzone. Baza nie publikuje żadnego portu.

## 3. Instalacja aplikacji

Jako `kadry` (`ssh kadry@IP`):

```bash
sudo mkdir -p /srv/kadry/backups && sudo chown kadry:kadry /srv/kadry && sudo chown 999:999 /srv/kadry/backups
# repozytorium jest prywatne: dodaj klucz serwera jako „Deploy key” (tylko odczyt) w ustawieniach repo na GitHubie
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519 && cat ~/.ssh/id_ed25519.pub
git clone git@github.com:karolxK131/kadry-czas.git /srv/kadry/app
cd /srv/kadry/app/deploy
cp .env.example .env && chmod 600 .env
nano .env        # DOMAIN, SECRET_KEY, POSTGRES_PASSWORD (polecenia do wygenerowania kluczy są w pliku)
```

Pierwsze uruchomienie:

```bash
docker compose build
docker compose up -d db
docker compose run --rm app python -m app.migrate
docker compose run --rm app python -m app.setup --company "Nazwa firmy" --owner-email szef@firma.pl --owner-name "Imię Nazwisko"
docker compose up -d
```

`app.setup` wypisze **jednorazowe hasło szefa**. Zaloguj się na `https://twoja-domena`. Przy pierwszym logowaniu aplikacja wymusi zmianę hasła. Certyfikat HTTPS Caddy pobiera sam w ciągu kilkunastu sekund, o ile rekord A już działa.

Dalej w aplikacji:
1. Ustawienia firmy, czyli pora nocna i okres rozliczeniowy.
2. Organizacja: zespoły i harmonogramy.
3. Pracownicy z warunkami zatrudnienia.
4. Konta użytkowników („Utwórz konto” w kartotece pracownika).

## 4. Kopie bazy i plików

```bash
crontab -e
# codziennie 2:30 – kopia; 1. dnia miesiąca 4:00 – próba odtworzenia
30 2 * * * /srv/kadry/app/deploy/backup.sh >> /srv/kadry/backup.log 2>&1
0 4 1 * * /srv/kadry/app/deploy/restore-test.sh >> /srv/kadry/backup.log 2>&1
```

- `backup.sh` tworzy `pg_dump` w `/srv/kadry/backups` oraz archiwum plików `kadry-files-…tar.gz` (dokumenty pracowników i załączniki zadań z woluminu `files`), oba z uprawnieniami 600. Usuwa kopie starsze niż `BACKUP_KEEP_DAYS` (domyślnie 30 dni). Archiwum plików to każdorazowo pełna kopia: przy kilkuset skanach to kilkadziesiąt MB dziennie, więc warto co jakiś czas zerknąć na wolne miejsce (`df -h`).
- **Kopia poza serwerem**: zainstaluj `rclone` (`sudo apt install rclone`) i skonfiguruj zdalne miejsce (`rclone config`). Potem dopisz do `.env` na przykład `RCLONE_REMOTE=b2:kadry-kopie`. Od tej chwili każda kopia trafia też tam. Bez tego awaria dysku albo konta u dostawcy oznacza utratę danych.
- `restore-test.sh` odtwarza najnowszą kopię do tymczasowej bazy, porównuje liczbę kont, pracowników i kart z produkcją, sprawdza, że archiwum plików ma co najmniej tyle plików, ile jest w bazie, a potem tymczasową bazę usuwa. Wynik jest w `/srv/kadry/backup.log`. Warto zajrzeć tam po pierwszym miesiącu.
- **Awaria**: `./restore.sh /srv/kadry/backups/kadry-RRRR-MM-DD_GGMMSS.dump` zastępuje bazę wybraną kopią, a pliki archiwum z tej samej chwili (jeśli istnieje). Skrypt pyta o potwierdzenie.

Pierwszą próbę odtworzenia zrób ręcznie od razu po instalacji: `./backup.sh && ./restore-test.sh`.

## 5. Aktualizacja do nowej wersji

```bash
cd /srv/kadry/app/deploy && ./update.sh
```

Skrypt kolejno:
1. robi kopię,
2. pobiera kod (`git pull`),
3. buduje obraz,
4. uruchamia migracje,
5. restartuje aplikację,
6. sprawdza `/api/health`.

Przerwa trwa kilka sekund. Aktualizuj po scaleniu zmian do `main`.

## 6. Monitoring

- `https://twoja-domena/api/health` zwraca 200, gdy działają aplikacja i baza. Dodaj ten adres do darmowego monitora dostępności, np. UptimeRobot albo Better Stack, z powiadomieniem e-mail.
- Logi: `docker compose logs -f app` i `docker compose logs caddy`.
- Stan usług: `docker compose ps`. Usługi same wstają po restarcie serwera (`restart: unless-stopped`).

## 7. Sprawdzone przed oddaniem

Cały stos (Caddy, aplikacja, PostgreSQL 18) uruchomiłem lokalnie z tych samych plików. Działały:
- migracje, `app.setup` i logowanie przez HTTPS z wymuszoną zmianą hasła;
- ciasteczka sesji z flagami `Secure` i `HttpOnly`;
- nagłówki bezpieczeństwa i HSTS;
- przekazywanie prawdziwego IP klienta do limitu logowań;
- `backup.sh`, `restore-test.sh` i pełne `restore.sh`.

Prawdziwy certyfikat publiczny sprawdzi się dopiero na serwerze z domeną.
