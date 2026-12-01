#!/usr/bin/env bash
# Install the hourly database backup timer. Run on the kiosk as the repo's owner
# (not root; it asks for sudo):
#
#   scripts/install_backup_timer.sh              # install (safe to re-run)
#   scripts/install_backup_timer.sh --uninstall
#
# Set BACKUP_REMOTE in .env first, or copies stay on the same card.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
SYS=/etc/systemd/system
RUN_AS="$(id -un)"

if [ "${1:-}" = "--uninstall" ]; then
    sudo systemctl disable --now ssp-db-backup.timer 2>/dev/null || true
    sudo rm -f "$SYS/ssp-db-backup.timer" "$SYS/ssp-db-backup.service"
    sudo systemctl daemon-reload
    echo "Removed the backup timer."
    exit 0
fi

[ "$RUN_AS" != "root" ] || { echo "Run as the repo's owner, not root." >&2; exit 1; }
command -v rsync >/dev/null || echo "Note: rsync is not installed (sudo apt install rsync); needed for BACKUP_REMOTE." >&2
grep -q '^BACKUP_REMOTE=.' "$REPO/.env" 2>/dev/null || echo "Note: BACKUP_REMOTE is not set in .env; backups stay on this card." >&2

for f in ssp-db-backup.service ssp-db-backup.timer; do
    sed -e "s|@USER@|$RUN_AS|g" -e "s|@REPO@|$REPO|g" "$REPO/deploy/systemd/$f" | sudo tee "$SYS/$f" >/dev/null
done
sudo systemctl daemon-reload
sudo systemctl enable --now ssp-db-backup.timer
sudo systemctl start ssp-db-backup.service
systemctl --no-pager status ssp-db-backup.service | head -5 || true
systemctl list-timers ssp-db-backup.timer --no-pager
echo "Logs: journalctl -u ssp-db-backup"
