# PostgreSQL 18 z WAL-G (etap 6a, E6-03a; decyzja I-3): ciągła archiwizacja WAL i kopie pełne do magazynu
# S3 innego dostawcy (I-2), odtwarzanie do punktu w czasie. Plik binarny WAL-G sprawdzany sumą SHA-256.
# syntax=docker/dockerfile:1

FROM scratch AS walg
ADD --checksum=sha256:03ead332e08282be8e57dc10762fd2c418ba6a38262f6e3d096252ef45339fd5 \
    https://github.com/wal-g/wal-g/releases/download/v3.0.10/wal-g-pg-24.04-amd64.tar.gz /wal-g.tar.gz

FROM postgres:18
COPY --from=walg /wal-g.tar.gz /tmp/wal-g.tar.gz
RUN tar -xzf /tmp/wal-g.tar.gz -C /tmp \
 && install -m 0755 /tmp/wal-g-pg-24.04-amd64 /usr/local/bin/wal-g \
 && rm -f /tmp/wal-g.tar.gz /tmp/wal-g-pg-24.04-amd64 \
 && wal-g --version \
 && mkdir -p /ops && chown postgres /ops
COPY wyceny-backup.sh wyceny-restore.sh wyceny-db-start.sh /usr/local/bin/
