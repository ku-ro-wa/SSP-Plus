#!/usr/bin/env bash
# Cancel print jobs left over from before a restart, at every boot (issue #181).
# Run on the kiosk from the repo (it asks for sudo):
#
#   scripts/install_print_cleanup_service.sh              # install (safe to re-run)
#   scripts/install_print_cleanup_service.sh --uninstall  # remove it
#
# Copies deploy/systemd/ssp-cancel-stale-print-jobs.service to
# /etc/systemd/system/ and enables it. It first runs at the next boot: running
# it now would cancel a job that is printing.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
NAME="ssp-cancel-stale-print-jobs.service"
UNIT="/etc/systemd/system/$NAME"

if [ "${1:-}" = "--uninstall" ]; then
    sudo systemctl disable "$NAME" 2>/dev/null || true
    sudo rm -f "$UNIT"
    sudo systemctl daemon-reload
    echo "Removed $UNIT."
    exit 0
fi

command -v cancel >/dev/null || { echo "No 'cancel' command: install CUPS first (KIOSK_PI_SETUP.md step 8)." >&2; exit 1; }

sudo install -m 644 "$REPO/deploy/systemd/$NAME" "$UNIT"
sudo systemctl daemon-reload
sudo systemctl enable "$NAME"
echo "Wrote $UNIT and enabled it; it runs at every boot from the next one."
echo "After a reboot:  journalctl -b -u ${NAME%.service}   (what it cancelled)"
echo "Boot order:      systemd-analyze critical-chain ipp-usb.service"
