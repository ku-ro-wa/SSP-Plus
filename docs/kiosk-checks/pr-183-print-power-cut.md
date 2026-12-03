# Kiosk check: PR #183, power cut mid-print (issues #181, #182)

Checks two changes on the real kiosk before they are merged:

- **#181:** after a power cut, CUPS no longer reprints the cut-off job from page 1. A boot
  service cancels every leftover job before the printer connects.
- **#182:** a payment cut off mid-print owes only the sheets that didn't come out, by the
  printer's own page count, instead of the whole file.

This PR changes the app's code, so the kiosk runs the PR branch for the check and goes back
afterwards (Part 7).

**Time:** about 1 hour. **Paper:** about 30 sheets. **Cash:** about ₱110 in ₱20/₱50 bills (it
all goes into the cash box). **Files:** `docs/kiosk-checks/C-bw-5-pages.pdf` and
`F-color-10-pages.pdf` on a USB drive. Each page shows its number in large print.

**Cutting the power** means switching off the kiosk's mains (Pi *and* printer together), as a
real cut would. Wait 10 s before switching it back on.

**If something goes wrong:** stop, do Part 7 (put everything back), and write down the command
and its output, or take a photo of the screen. Don't try to fix it on the kiosk.

Tick each box as you go and copy the results table (end of this page) into a comment on PR #183.

---

## 0. Before you start

- [ ] A terminal on the kiosk (Part 1 of `docs/kiosk-checks/README.md`, then
      `ssh group-c@aio-spark-kiosk.local`). The kiosk needs internet for step 1.
- [ ] Nobody is using the kiosk. Paper in the tray (at least 30 sheets).
- [ ] Kiosk Admin → **Owed payments**: if the button is there, settle or note the payments
      it lists first, so the ones from this check are easy to tell apart.

```bash
cd ~/SSP-Plus
git status --short                    # write down anything listed
git log --oneline -1                  # write down the commit (Part 7 goes back to it)
cp SSP/database/ssp_database.db ~/ssp_database.before-pr183.db
curl -s http://localhost:60000/DevMgmt/ProductUsageDyn.xml | grep -m1 -o '"5082">[0-9]*'
```

- [ ] Wrote down the commit. The last command printed the page count (e.g. `"5082">1372`).

## 1. Run the PR branch

```bash
systemctl --user stop ssp-kiosk
git fetch origin feature/print-power-cut
git switch --detach origin/feature/print-power-cut
systemctl --user start ssp-kiosk
```

- [ ] The app is back on the panel within about 15 s.

The app reads the same count the `curl` above did. Check that it can, from the repo root:

```bash
PYTHONPATH=SSP .venv/bin/python -c "from managers.printer_counter import read_page_count as r; print(r())"
```

- [ ] It prints the same number as `curl` (e.g. `1372`), not `None`.

## 2. Install the boot service (#181)

```bash
scripts/install_print_cleanup_service.sh
systemd-analyze verify /etc/systemd/system/ssp-cancel-stale-print-jobs.service
systemctl is-enabled ssp-cancel-stale-print-jobs
```

- [ ] `verify` prints nothing (or only warnings about other units). `is-enabled` says `enabled`.

## 3. A normal print still works

Print `C-bw-5-pages.pdf` from the USB drive through the app, B&W, 1 copy, and pay.

- [ ] 5 sheets, in order, thank-you screen as usual.
- [ ] `grep -iE "page count|progress" SSP/logs/app.log | tail -5` shows no `WARNING` lines.
- [ ] No owed payment appears in Kiosk Admin.

## 4. Power cut mid-print, through the app

Write the page count down first:

```bash
curl -s http://localhost:60000/DevMgmt/ProductUsageDyn.xml | grep -m1 -o '"5082">[0-9]*'
```

Print `F-color-10-pages.pdf`, Color, 1 copy, and pay. **Cut the power after 3 sheets are out,
while the 4th is coming out.** Switch it back on and wait for the app.

- [ ] **Nothing reprints.** Watch the printer for 2 minutes after the app is back.
- [ ] Over SSH: `lpstat -o` prints nothing.
- [ ] `journalctl -b -u ssp-cancel-stale-print-jobs` shows the service ran. If the job was
      still queued it's listed on the `lpstat -o` line before `cancel`.
- [ ] Sheets in the tray, including any half-printed one, and which page numbers:
      ______
- [ ] The SMS (if a SIM is in) says `P.. at most owed`.

Open Kiosk Admin. While a payment is waiting for the page count, opening Kiosk Admin can take
a couple of seconds.

- [ ] **Owed payments** shows the payment. Write down the text about pages and the amount:
      ______
- [ ] Expected: `Printer's page count: 3 of 10 sheets came out (file 1: pages 10, 9, 8).` and the
      cost of the 7 sheets left (the half-printed one is owed back). If it says the printer
      "hasn't been asked yet", tap **Not now**, wait a minute, open Kiosk Admin again.
- [ ] `curl` the page count again: it is 3 more than before the job.
- [ ] Kiosk Admin's paper count went down by the sheets that came out plus one for the
      half-printed sheet (3 + 1 = 4), compared with before the job.
- [ ] Settle it: **Refunded in cash** (give the cash back from the box), or **Issue voucher**.

## 5. Power cut with the printer off when the kiosk comes back

As in Part 4 (`F-color-10-pages.pdf`, Color, cut after about 3 sheets), but **unplug the
printer's USB cable (or its power cable)** before switching the kiosk back on. Either works:
what matters is that the Pi can't reach the printer.

- [ ] Kiosk Admin → **Owed payments** says `At least N of 10 sheets came out ... The printer
      hasn't been asked yet`. N may be lower than the sheets in the tray: the app saves
      progress every few seconds. Amount: ______
- [ ] Tap **Not now** and note the paper count. Plug the printer back in, wait about a
      minute, leave Kiosk Admin and open it again: the text now starts `Printer's page count:`,
      the amount matches the sheets in the tray, and the paper count went down by those sheets
      plus one (the half-printed sheet).
- [ ] Nothing reprints once the printer is back. (CUPS may have resent the job before the
      app's own cancel. If it does, note it: the boot service ran before the printer was there.)
- [ ] Settle it as in Part 4.

## 6. Power cut on a job sent from the terminal (#181 alone)

This one has no payment, so only the boot service can cancel it (this is the test that
reprinted on 2026-12-01).

```bash
lp -d HP_Smart_Tank docs/kiosk-checks/F-color-10-pages.pdf
```

Cut the power after 3 sheets. Switch it back on.

- [ ] Nothing reprints within 2 minutes of the app being back.
- [ ] `journalctl -b -u ssp-cancel-stale-print-jobs` lists the job on the `lpstat -o` line.
- [ ] `systemd-analyze critical-chain ipp-usb.service` lists
      `ssp-cancel-stale-print-jobs.service` before `ipp-usb.service`. If it doesn't, copy the
      output into the PR.

## 7. Put everything back

```bash
systemctl --user stop ssp-kiosk
git switch --detach <the commit from Part 0>    # or: git switch main
systemctl --user start ssp-kiosk
```

- [ ] If every check passed, leave the boot service installed (it doesn't depend on the PR's
      app code). If Part 6 failed, remove it: `scripts/install_print_cleanup_service.sh --uninstall`
      (run that before switching back).
- [ ] Kiosk Admin has no owed payments from this check left.

The database keeps the test payments (as `interrupted`) and a few new empty columns, which the
old code ignores. Only put `~/ssp_database.before-pr183.db` back if something is broken, since
that also undoes any real sales made since Part 0.

---

## Results (copy into the PR)

| Check | Result |
|---|---|
| 1. App reads the page count (same as `curl`) | |
| 2. Boot service installed, `verify` clean | |
| 3. Normal print: 5 sheets, no warnings | |
| 4. Cut via app: reprint? | |
| 4. Sheets in tray / pages | |
| 4. Owed payments text and amount | |
| 4. Count went up by | |
| 4. Paper count went down by | |
| 5. Printer off: text before / after plugging in | |
| 5. Reprint once the printer was back? | |
| 6. Terminal job: reprint? | |
| 6. `critical-chain` order | |
