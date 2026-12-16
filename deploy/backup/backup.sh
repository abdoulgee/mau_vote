#!/bin/sh
# Encrypted PostgreSQL + media backup (docs/ARCHITECTURE.md §18).
#
#   BACKUP_DIR=/srv/backups AGE_RECIPIENT=age1... ./deploy/backup/backup.sh
#
# API-only VPS with Supabase: also set COMPOSE="docker compose -f compose.api.yaml"
# and MV_BACKUP_DATABASE_URL (deploy/api.env.example).
#
# Run nightly from cron on the VPS, and copy BACKUP_DIR off-site (rclone to
# S3/B2). Backups are encrypted with `age` before they touch the disk; keep
# the private key OFF the server. Retention (D12): backups taken while an
# election was open are deleted 30 days after its results are published.
set -eu
umask 077  # backup files readable by the owner only
: "${AGE_RECIPIENT:?set AGE_RECIPIENT to your age public key}"
BACKUP_DIR="${BACKUP_DIR:-/srv/backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
COMPOSE="${COMPOSE:-docker compose}"
mkdir -p "$BACKUP_DIR"

if [ -n "${MV_BACKUP_DATABASE_URL:-}" ]; then
  # Hosted database (Supabase, compose.api.yaml). pg_dump must be at least the
  # server's major version. Only the `public` schema is ours. The URL reaches
  # the container through its environment, not the command line (`ps`).
  ${CONTAINER:-docker} run --rm -e MV_BACKUP_DATABASE_URL \
    -v "$PWD/deploy/supabase/prod-ca-2021.crt:/etc/ssl/certs/supabase-ca.crt:ro,z" \
    docker.io/library/postgres:17-alpine \
    sh -c 'pg_dump -Fc --no-owner --no-privileges -n public -d "$MV_BACKUP_DATABASE_URL"' \
    | age -r "$AGE_RECIPIENT" > "$BACKUP_DIR/mauvote-$STAMP.dump.age"
else
  $COMPOSE exec -T postgres pg_dump -U mv_owner -d mauvote -Fc \
    | age -r "$AGE_RECIPIENT" > "$BACKUP_DIR/mauvote-$STAMP.dump.age"
fi

$COMPOSE exec -T api tar -C /app -cf - media \
  | age -r "$AGE_RECIPIENT" > "$BACKUP_DIR/media-$STAMP.tar.age"

# Keep 14 days locally; the off-site copy has the longer schedule.
find "$BACKUP_DIR" -name '*.age' -mtime +14 -delete
echo "backup written: $BACKUP_DIR/mauvote-$STAMP.dump.age"
