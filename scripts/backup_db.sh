#!/usr/bin/env bash
# Snapshot the kiosk database. Run by ssp-db-backup.timer, or by hand from the repo:
#   scripts/backup_db.sh
#
# Uses SQLite's online backup API, so it is safe while the app is writing (a plain
# cp is not). Keeps the newest BACKUP_KEEP snapshots in BACKUP_DIR, and, if
# BACKUP_REMOTE is set (e.g. user@host:/srv/ssp-backups/kiosk1/), copies each new
# snapshot there with rsync over SSH. A copy on the same card does not survive a
# dead card; the remote copy is the one that does.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DB="$REPO/SSP/database/ssp_database.db"
DIR="${BACKUP_DIR:-$HOME/ssp-backups}"
KEEP="${BACKUP_KEEP:-48}"
OUT="$DIR/ssp_database-$(date +%Y%m%d-%H%M%S).db"

[ -f "$DB" ] || { echo "No database at $DB" >&2; exit 1; }
mkdir -p "$DIR"

python3 - "$DB" "$OUT" <<'PY'
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True, timeout=30)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
src.close(); dst.close()
if ok != "ok":
    sys.exit(f"integrity_check failed: {ok}")
PY
gzip -f "$OUT"
echo "Wrote $OUT.gz"

# Prune: keep the newest $KEEP.
ls -1t "$DIR"/ssp_database-*.db.gz 2>/dev/null | tail -n +"$((KEEP + 1))" | xargs -r rm -f --

if [ -n "${BACKUP_REMOTE:-}" ]; then
    rsync -a -e "ssh -o BatchMode=yes -o ConnectTimeout=20" "$OUT.gz" "$BACKUP_REMOTE"
    echo "Copied to $BACKUP_REMOTE"
else
    echo "BACKUP_REMOTE not set: this copy is on the same card only." >&2
fi
