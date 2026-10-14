#!/bin/sh
# Restore drill (docs/RUNBOOK.md §5): prove a backup can actually be restored.
#
#   AGE_IDENTITY=~/mauvote-backup.key ./deploy/backup/restore-drill.sh [backup.dump.age]
#
# Decrypts the newest (or the given) database backup, restores it into a
# throwaway database next to the live one, then checks the restored copy:
# the audit hash chain, and every counted election's ballots against its
# stored results. The live database is never touched. The scratch database
# is dropped at the end, pass or fail.
#
# Run it on the server (or a staging copy) before every election season.
# The age private key is needed only for the duration of the drill: keep it
# off the server and remove it again afterwards.
set -eu
: "${AGE_IDENTITY:?set AGE_IDENTITY to the age private key file}"
BACKUP_DIR="${BACKUP_DIR:-/srv/backups}"
COMPOSE="${COMPOSE:-docker compose}"
DRILL_DB="mauvote_restore_drill"
# MV_DB_OWNER_PASSWORD comes from the production .env next to compose.yaml.
if [ -z "${MV_DB_OWNER_PASSWORD:-}" ] && [ -f .env ]; then set -a; . ./.env; set +a; fi

DUMP="${1:-$(ls -1t "$BACKUP_DIR"/mauvote-*.dump.age 2>/dev/null | head -n 1)}"
[ -n "$DUMP" ] && [ -f "$DUMP" ] || { echo "No backup found in $BACKUP_DIR" >&2; exit 1; }
echo "Restoring $DUMP into $DRILL_DB ..."

psql_owner() { $COMPOSE exec -T postgres psql -U mv_owner -d mauvote -v ON_ERROR_STOP=1 -q "$@"; }
cleanup() { psql_owner -c "DROP DATABASE IF EXISTS $DRILL_DB WITH (FORCE)" || true; }
trap cleanup EXIT

cleanup
psql_owner -c "CREATE DATABASE $DRILL_DB OWNER mv_owner"
age -d -i "$AGE_IDENTITY" "$DUMP" \
  | $COMPOSE exec -T postgres pg_restore -U mv_owner -d "$DRILL_DB" --exit-on-error

# Same image and settings as the live API, pointed at the restored copy.
check() {
  $COMPOSE run --rm --no-deps -T \
    -e MV_DATABASE_URL="postgresql+psycopg://mv_owner:${MV_DB_OWNER_PASSWORD:?set MV_DB_OWNER_PASSWORD}@postgres:5432/$DRILL_DB" \
    api python -m app.cli "$@"
}
check verify-audit-chain
check verify-results
check audit-anchor

echo "Restore drill PASSED. Compare the audit-anchor hash above with your off-site record."
