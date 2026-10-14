#!/bin/sh
# Encrypted PostgreSQL + media backup (docs/ARCHITECTURE.md §18).
#
#   BACKUP_DIR=/srv/backups AGE_RECIPIENT=age1... ./deploy/backup/backup.sh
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

$COMPOSE exec -T postgres pg_dump -U mv_owner -d mauvote -Fc \
  | age -r "$AGE_RECIPIENT" > "$BACKUP_DIR/mauvote-$STAMP.dump.age"

$COMPOSE exec -T api tar -C /app -cf - media \
  | age -r "$AGE_RECIPIENT" > "$BACKUP_DIR/media-$STAMP.tar.age"

# Keep 14 days locally; the off-site copy has the longer schedule.
find "$BACKUP_DIR" -name '*.age' -mtime +14 -delete
echo "backup written: $BACKUP_DIR/mauvote-$STAMP.dump.age"
