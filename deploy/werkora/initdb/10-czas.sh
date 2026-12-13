#!/bin/sh
# Werkora – wspólna baza: Czas pracy ma w bazie Wycen własny schemat „czas”, rolę właściciela czas i rolę aplikacji czas_app (RLS).
# Uruchamiane przez obraz postgres tylko przy pierwszym starcie pustego wolumenu.
set -eu
psql -v ON_ERROR_STOP=1 -v pw="$CZAS_DB_PASSWORD" -v apppw="$CZAS_APP_DB_PASSWORD" -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
CREATE ROLE czas LOGIN PASSWORD :'pw';
CREATE SCHEMA czas AUTHORIZATION czas;
GRANT CONNECT ON DATABASE wyceny TO czas;
GRANT USAGE ON SCHEMA public TO czas;   -- dane wspólne (firmy, klienci, zlecenia) – uprawnienia do tabel w fazie 3
CREATE EXTENSION IF NOT EXISTS btree_gist SCHEMA public;
-- faza 2: aplikacja łączy się rolą, która NIE jest właścicielem tabel – wtedy działa RLS (izolacja firm w bazie);
-- czas (właściciel) służy tylko migracjom i poleceniom operatora
CREATE ROLE czas_app LOGIN PASSWORD :'apppw' NOSUPERUSER NOBYPASSRLS;
GRANT CONNECT ON DATABASE wyceny TO czas_app;
GRANT USAGE ON SCHEMA czas, public TO czas_app;
ALTER DEFAULT PRIVILEGES FOR ROLE czas IN SCHEMA czas GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO czas_app;
ALTER DEFAULT PRIVILEGES FOR ROLE czas IN SCHEMA czas GRANT USAGE, SELECT ON SEQUENCES TO czas_app;
ALTER DEFAULT PRIVILEGES FOR ROLE czas IN SCHEMA czas GRANT EXECUTE ON FUNCTIONS TO czas_app;
SQL
