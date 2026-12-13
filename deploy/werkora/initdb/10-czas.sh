#!/bin/sh
# Werkora – wspólna baza (faza 1): Czas pracy ma w bazie Wycen własną rolę i własny schemat „czas”.
# Uruchamiane przez obraz postgres tylko przy pierwszym starcie pustego wolumenu.
set -eu
psql -v ON_ERROR_STOP=1 -v pw="$CZAS_DB_PASSWORD" -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
CREATE ROLE czas LOGIN PASSWORD :'pw';
CREATE SCHEMA czas AUTHORIZATION czas;
GRANT CONNECT ON DATABASE wyceny TO czas;
GRANT USAGE ON SCHEMA public TO czas;   -- dane wspólne (firmy, klienci, zlecenia) – uprawnienia do tabel w fazie 3
CREATE EXTENSION IF NOT EXISTS btree_gist SCHEMA public;
SQL
