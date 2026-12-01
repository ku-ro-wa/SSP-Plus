# Kiosk check: PR #180, hourly database backup

Checks the backup timer from PR #180 on the real kiosk before it is merged. It never touches the
app's code or the live database: it only adds a few files, reads the database the way the
backup does, and puts everything back at the end. The kiosk app can keep running throughout.

**Time:** about 30 minutes, plus a look at the logs an hour or more later (step 7).

**If something goes wrong:** stop, do Part 8 (put everything back), and write down the command
and its output. Don't try to fix it on the kiosk. A failed check is a useful result.

**Never run the "Restore" steps from `docs/KIOSK_PI_SETUP.md` on the kiosk during this check.**
They replace the live database. Step 6 below tests a restore in `/tmp` instead.

Tick each box as you go and copy the results table (end of this page) into a comment on PR #180.

---

## 0. Before you start

- [ ] A terminal on the kiosk: connect as in Part 1 of `docs/kiosk-checks/README.md`, then
      `ssh group-c@aio-spark-kiosk.local`. The kiosk needs internet (step 1 fetches the PR).
- [ ] Nobody is mid-payment at the kiosk.

```bash
cd ~/SSP-Plus
git status --short          # write down anything listed; it should still be there at the end
git log --oneline -1        # write down the commit
df -h ~                     # note "Avail"; need well over 100 MB
ls -lh SSP/database/ssp_database.db
cp .env ~/.env.before-pr180 # a copy of .env, put back in Part 8
```

- [ ] Wrote down `git status`, the commit, free space and the database size.

## 1. Add the PR's files (without switching branch)

Switching the whole repo to the PR branch would change the app's code under the running app.
Instead, take only the backup files from the PR:

```bash
git fetch origin feature/db-backup
git diff --stat HEAD origin/feature/db-backup
```

- [ ] The list includes `scripts/backup_db.sh`, `scripts/install_backup_timer.sh` and the two
      `deploy/systemd/ssp-db-backup.*` files. Other files in the list (docs, or code if the
      kiosk is behind `main`) don't matter: the next command takes only those four.

```bash
git checkout origin/feature/db-backup -- scripts/backup_db.sh scripts/install_backup_timer.sh \
    deploy/systemd/ssp-db-backup.service deploy/systemd/ssp-db-backup.timer
ls -l scripts/backup_db.sh scripts/install_backup_timer.sh   # both must show x (executable)
```

- [ ] Both scripts are executable (`-rwxr-xr-x`).

## 2. A backup by hand, on the card only

No remote yet. Use a test folder so nothing lands in the real backup folder:

```bash
BACKUP_DIR=~/pr180-test BACKUP_REMOTE= scripts/backup_db.sh
ls -l ~/pr180-test
```

- [ ] It prints `Wrote /home/group-c/pr180-test/ssp_database-<date>-<time>.db.gz` and
      `BACKUP_REMOTE not set: ...`.
- [ ] One `.db.gz` file, a fraction of the database's size, owned by `group-c`.
- [ ] The touchscreen still responds (tap something harmless, e.g. open and close the voucher
      balance popup).
- [ ] `tail -n 20 SSP/logs/app.log` shows no new database errors (`database is locked` etc.).

## 3. Off-card copy, using the kiosk itself as the "remote"

Tailscale isn't set up yet, so there is no other machine to copy to. Copying to the kiosk over
SSH (`group-c@localhost`) uses exactly the same SSH key, rsync and settings; only the address
changes later.

```bash
command -v rsync || sudo apt install -y rsync
ls ~/.ssh/id_ed25519 2>/dev/null && echo "KEY EXISTS"
```

- [ ] **If it printed `KEY EXISTS`, skip the `ssh-keygen` line below.** Running it would ask to
      overwrite a key that may already be in use somewhere.

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519      # only if there was no key
cp ~/.ssh/authorized_keys ~/.ssh/authorized_keys.before-pr180 2>/dev/null || true
cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys
ssh group-c@localhost true          # first time: answer "yes" to "continue connecting?"
ssh -o BatchMode=yes group-c@localhost true && echo SSH-OK
```

- [ ] The last line prints `SSH-OK` with no password prompt. (`BatchMode` never asks, so
      without the line before it an unknown host fails with `Host key verification failed`.)

```bash
mkdir -p ~/pr180-remote
BACKUP_DIR=~/pr180-test BACKUP_REMOTE=group-c@localhost:/home/group-c/pr180-remote/ scripts/backup_db.sh
ls -l ~/pr180-test ~/pr180-remote
```

- [ ] Prints `Copied to group-c@localhost:/home/group-c/pr180-remote/`. **Don't go on to step 4
      without this line**: an SSH or rsync error here means the copy didn't happen.
- [ ] `~/pr180-remote` has the same files as `~/pr180-test`.

## 4. A failed copy is caught up by the next run

```bash
BACKUP_DIR=~/pr180-test BACKUP_REMOTE=nohost.invalid:/x/ scripts/backup_db.sh; echo "exit=$?"
ls ~/pr180-test | wc -l; ls ~/pr180-remote | wc -l
```

- [ ] An SSH/rsync error and a non-zero `exit=`. `pr180-test` has one file more than
      `pr180-remote`.

```bash
BACKUP_DIR=~/pr180-test BACKUP_REMOTE=group-c@localhost:/home/group-c/pr180-remote/ scripts/backup_db.sh
ls ~/pr180-test | wc -l; ls ~/pr180-remote | wc -l
```

- [ ] Both have the same number of files: the one the failed run missed went across too.

Pruning (keep only the newest N on the card, the remote keeps all):

```bash
BACKUP_DIR=~/pr180-test BACKUP_KEEP=2 BACKUP_REMOTE=group-c@localhost:/home/group-c/pr180-remote/ scripts/backup_db.sh
ls ~/pr180-test | wc -l; ls ~/pr180-remote | wc -l
```

- [ ] `pr180-test` has 2 files; `pr180-remote` has one more than before (the remote keeps
      everything).

Bad setting:

```bash
BACKUP_DIR=~/pr180-test BACKUP_KEEP=0 scripts/backup_db.sh; echo "exit=$?"
```

- [ ] `BACKUP_KEEP must be a whole number of at least 1, got '0'` and `exit=1`; no new file.

## 5. Install the timer

Settings now go in `.env`, as they would for real. Still the test folders. Add these three
lines at the end of `.env` (`nano .env`, paste, Ctrl+O, Enter, Ctrl+X):

```
BACKUP_DIR=/home/group-c/pr180-test   # test folder, PR #180 check
BACKUP_KEEP=48
BACKUP_REMOTE=group-c@localhost:/home/group-c/pr180-remote/
```

(The `# comment` is on purpose: the script must ignore it.)

```bash
scripts/install_backup_timer.sh
```

- [ ] It asks for the sudo password, then shows the service status and a timer line with a
      `NEXT` time within the hour. No error.
- [ ] `journalctl -u ssp-db-backup -n 20 --no-pager` shows `Wrote ...` and `Copied to ...`,
      and the run finished successfully (`Deactivated successfully` / `Finished`).
- [ ] `ls -l ~/pr180-test ~/pr180-remote`: one more file in each, owned by `group-c` (not root).
- [ ] `systemctl list-timers ssp-db-backup.timer --no-pager` shows the next run.
- [ ] The touchscreen still responds, and the app still runs: `systemctl --user status ssp-kiosk`.

## 6. Test a restore, in /tmp only

```bash
NEWEST=$(ls -1t ~/pr180-remote/ssp_database-*.db.gz | head -1); echo "$NEWEST"
gunzip -c "$NEWEST" > /tmp/pr180-restore.db
command -v sqlite3 || echo "NO sqlite3 CLI"
.venv/bin/python - <<'PY'
import sqlite3
r = sqlite3.connect("/tmp/pr180-restore.db")
live = sqlite3.connect("file:SSP/database/ssp_database.db?mode=ro", uri=True)
print("integrity:", r.execute("PRAGMA integrity_check").fetchone()[0])
for t in ("transactions", "cash_inventory", "settings", "users"):
    print(t, r.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0],
          "live:", live.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
PY
rm /tmp/pr180-restore.db
```

- [ ] `integrity: ok`.
- [ ] Each table's count matches live (or is lower only by transactions made since the backup).
- [ ] Note whether it printed `NO sqlite3 CLI`. The restore steps in `KIOSK_PI_SETUP.md` use
      `sqlite3`; if it's missing, the docs need `sudo apt install sqlite3` or the Python check.

## 7. An hourly run happens on its own

Leave the timer installed and come back after the `NEXT` time from step 5 (up to ~65 minutes).

```bash
journalctl -u ssp-db-backup --since "2 hours ago" --no-pager | grep -E "Wrote|Copied|Failed|error"
systemctl list-timers ssp-db-backup.timer --no-pager
```

- [ ] A second `Wrote ...` / `Copied to ...` pair, at the scheduled time, with no error.
- [ ] `NEXT` has moved on to the following hour.

Optional, if a restart is fine right now: `sudo reboot`, reconnect, and check
`systemctl list-timers ssp-db-backup.timer` still lists the timer and the kiosk app came back.

- [ ] (Optional) Timer and app both back after reboot.

## 8. Put everything back

Until #180 is merged, take it all off again; after the merge, `git pull` and step 4 of
"Database backups" in `docs/KIOSK_PI_SETUP.md` install it for real.

```bash
cd ~/SSP-Plus
scripts/install_backup_timer.sh --uninstall
systemctl list-timers --all --no-pager | grep ssp-db-backup || echo "timer gone"
cp ~/.env.before-pr180 .env
PR_FILES="scripts/backup_db.sh scripts/install_backup_timer.sh deploy/systemd/ssp-db-backup.service deploy/systemd/ssp-db-backup.timer"
git reset -q -- $PR_FILES     # unstage what step 1 added
rm -f $PR_FILES
git status --short          # must match what you wrote down in step 0
rm -rf ~/pr180-test ~/pr180-remote
```

If you made a new SSH key in step 3, or added it to `authorized_keys`, put that back too:

```bash
if [ -f ~/.ssh/authorized_keys.before-pr180 ]; then
    mv ~/.ssh/authorized_keys.before-pr180 ~/.ssh/authorized_keys
else
    rm -f ~/.ssh/authorized_keys     # there was none before
fi
```

(Keep the key itself: it's needed for the real off-card copy once #180 is merged.)

- [ ] `timer gone`.
- [ ] `git status --short` matches step 0.
- [ ] The kiosk app is running and the touchscreen responds.
- [ ] `~/.env.before-pr180` can be deleted once you're sure `.env` is right: `rm ~/.env.before-pr180`.

---

## Results (paste into PR #180)

| Step | Result | Notes |
|---|---|---|
| 2. Backup by hand | | |
| 3. Off-card copy over SSH | | |
| 4. Missed copy caught up / pruning / bad setting | | |
| 5. Installer, first run, settings from `.env` | | |
| 6. Restore in /tmp (integrity, counts, `sqlite3` present?) | | |
| 7. Hourly run on its own (reboot optional) | | |
| 8. All put back | | |

Free space before: ____ Database size: ____ Snapshot size: ____
