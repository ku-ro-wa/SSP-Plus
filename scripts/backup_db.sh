#!/usr/bin/env bash
# Snapshot the kiosk database. Run by ssp-db-backup.timer, or by hand from anywhere:
#   scripts/backup_db.sh
#
# Uses SQLite's online backup API, so it is safe while the app is writing (a plain
# cp is not). Keeps the newest BACKUP_KEEP snapshots in BACKUP_DIR, and, if
# BACKUP_REMOTE is set (e.g. user@host:/srv/ssp-backups/kiosk1/), copies them there
# with rsync over SSH. A copy on the same card does not survive a dead card; the
# remote copy is the one that does.
#
# BACKUP_DIR, BACKUP_KEEP and BACKUP_REMOTE are read from the repo's .env, the same
# way config.py reads it (inline "# comments" and quotes stripped). A variable
# already set in the environment wins, as it does for the app.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DB="$REPO/SSP/database/ssp_database.db"
ENV_FILE="$REPO/.env"

# Print KEY's value from .env (last occurrence), or nothing.
env_value() {
    [ -f "$ENV_FILE" ] || return 0
    sed -n "s/^[[:space:]]*$1[[:space:]]*=//p" "$ENV_FILE" | tail -n 1 \
        | sed -e 's/#.*//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' \
              -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}
for key in BACKUP_DIR BACKUP_KEEP BACKUP_REMOTE; do
    [ -n "${!key+set}" ] || printf -v "$key" '%s' "$(env_value "$key")"
done

DIR="${BACKUP_DIR:-$HOME/ssp-backups}"
DIR="${DIR/#\~/$HOME}"
KEEP="${BACKUP_KEEP:-48}"
REMOTE="${BACKUP_REMOTE:-}"

if ! [[ "$KEEP" =~ ^[0-9]+$ ]] || [ "$KEEP" -lt 1 ]; then
    echo "BACKUP_KEEP must be a whole number of at least 1, got '$KEEP'" >&2
    exit 1
fi
[ -f "$DB" ] || { echo "No database at $DB" >&2; exit 1; }
mkdir -p "$DIR"

OUT="$DIR/ssp_database-$(date +%Y%m%d-%H%M%S).db"
TMP="$OUT.tmp"
# A failed snapshot leaves nothing behind (pruning only sees *.db.gz).
trap 'rm -f "$TMP" "$TMP.gz"' EXIT

python3 - "$DB" "$TMP" <<'PY'
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True, timeout=30)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
src.close(); dst.close()
if ok != "ok":
    sys.exit(f"integrity_check failed: {ok}")
PY
gzip -f "$TMP"
mv "$TMP.gz" "$OUT.gz"
echo "Wrote $OUT.gz"

# Prune: keep the newest $KEEP on this card.
ls -1t "$DIR"/ssp_database-*.db.gz 2>/dev/null | tail -n +"$((KEEP + 1))" | xargs -r rm -f --

if [ -n "$REMOTE" ]; then
    # Send every snapshot still here, not just the new one, so any a failed run
    # missed go now. No --delete: the remote keeps snapshots pruned from the card.
    rsync -a -e "ssh -o BatchMode=yes -o ConnectTimeout=20" \
        "$DIR"/ssp_database-*.db.gz "$REMOTE"
    echo "Copied to $REMOTE"
else
    echo "BACKUP_REMOTE not set: this copy is on the same card only." >&2
fi
