# Operator guide

How to look after the self-service printing kiosk. It is written for shop staff, not
developers.

The same guide is on the touchscreen (Kiosk Admin → **Guide**), on the Dashboard's
**Guide** page, and on this printed copy, which is the one to use when the app is down.
The developer version is `docs/CHEATSHEET.md`.

## Quick tasks

### The screen is black or the app won't start

1. Switch the kiosk off, wait 10 seconds, switch it on. The app starts by itself; give it 2
   minutes.
2. With SSH access, if the screen stays on the desktop, run `systemctl --user restart ssp-kiosk`.
3. Still nothing after 2 minutes: write down what you saw and call the developer. Don't
   reinstall anything.

### Refill paper

1. Fill the paper tray.
2. Kiosk Admin → **Paper** → **Refill** sets the count to 100. Loaded fewer sheets? Use −
   and + for the real number: the count is not a sensor.

### Refill ink

1. Fill the tank from its bottle.
2. Kiosk Admin → **Ink Tanks: enter what you see (0% = empty, stops the kiosk)**: tap a
   field, type the level on the tank's label with the keypad, tap **Update**. Repeat for
   Cyan, Magenta, Yellow and Black.
3. **Refresh** shows the newest estimate; a level falls as jobs print. Never leave a tank
   at 0 unless it is empty: the kiosk then stops printing for everyone.

### Refill the ₱1 and ₱5 hoppers

1. Fill both hoppers.
2. Kiosk Admin → **Coin Inventory**: **Refill All** sets ₱1 to 100 and ₱5 to 50, or use −
   and + for the real counts.
3. Change is given only up to these counts; anything else becomes a Voucher.
4. Old-design ₱5 coins land in the cash box, not the hopper: keep them out of the ₱5 count.
5. A hopper jammed or not paying out? Kiosk Admin → **Switch hoppers off** (or the same
   button on the Dashboard's **Kiosk** page). No coins are paid out and all change becomes a
   Voucher until you tap **Switch hoppers on**.

### Collect cash

1. Kiosk Admin → **Collect cash**.
2. The dialog lists every coin and bill with its count, and the total. **Collect** records
   it and sets every count to 0; **Cancel** changes nothing.
3. Fill the hoppers and set their counts again, or the kiosk gives no change.
4. The counts are what is in the machine, not what was paid in: count the cash box
   yourself, old ₱5 coins included.
5. Dashboard **Kiosk** → **Collect cash…** does the same, and refuses if the counts moved.

### Clear a paper jam

1. Open the printer and remove the jammed sheet.
2. Set **Paper Count** in Kiosk Admin (**Refill** or − and +).
3. The customer's job is refunded as a Voucher, so nothing else is needed.
4. If **Device Status → Printer:** is red, note it down and call the developer.

### Settle "Owed payments" after a power cut

1. Kiosk Admin → **Owed payments (N, ₱X)** at the bottom; it appears only while something is
   owed.
2. The dialog shows when it happened, what the customer put in, and what is owed.
3. With the customer there, **Issue voucher**: the code shows once, so write it down.
   **Refunded in cash** if you paid by hand. **Not now** leaves it owed.
4. Only settle for the customer who paid: ask what they paid and when, and compare the
   times.
5. Dashboard **Kiosk** lists them and can mark **Refunded in cash**; vouchers are issued on
   the touchscreen only.

### Mark errors resolved

- Kiosk Admin → **View Data Logs** → **Error Log**: tap the row, then **Mark selected resolved**.
- Dashboard: **Logs** → **Error log** → **Mark resolved**, or **Kiosk** → **Unresolved
  errors**.
- An error stays until a person marks it resolved; a later success does not clear it.

### What the warnings mean

| Warning | Where | What to do |
|---|---|---|
| "This kiosk is low on change." banner | idle and home | Refill the hoppers and set the counts. Change it can't give becomes a Voucher. |
| Paper yellow (≤50), red (≤20) | Kiosk Admin, **Kiosk** | Refill and set the count. At 3 sheets or fewer the kiosk stops. |
| Ink yellow, Low (≤25%); red, Critical (≤10%) | Kiosk Admin, **Kiosk** | Refill and enter what you see. At 0% the kiosk stops. |

<!-- print-break -->

## Details

### Reaching Kiosk Admin

1. On the idle or home screen, tap **Admin**.
2. The **Admin access** dialog opens. Type the PIN on the keypad and tap ✓ to enter. **C**
   clears a wrong digit; **Cancel** leaves without doing anything.
3. Five wrong PINs lock the keypad for 5 minutes, and the dialog shows the time left.
   **Cancel** still works.
4. Kiosk Admin has no timeout: it stays open until you leave it.

What is on it, top to bottom: **Paper** (**Paper Count**, −, +, **Refill**); **Coin
Inventory** (**₱1 Coins**, **₱5 Coins**, −, +, **Refill All**, **Collect cash**); **Ink
Tanks**; **Device Status** (**Printer:**, **QR Reader:**, **Errors:**); and the bottom row
**Back to Main Screen**, **Owed payments**, **Reports**, **Settings**, **Guide**, **View
Data Logs**.

### The Admin Dashboard

The Dashboard is a separate website for reports and for checking the kiosk from a laptop.
It runs on the kiosk itself and answers only on the kiosk, so a laptop reaches it through
an SSH tunnel.

1. On the laptop, run `ssh -L 8100:127.0.0.1:8100 <user>@<kiosk-host>` and leave that
   window open. Nothing is installed on the laptop.
2. Open `http://127.0.0.1:8100/login` in the laptop's browser.
3. Sign in with your own account. Accounts are made on the kiosk by the developer; there
   is no sign-up page and you can't reset your own password.
4. Five wrong passwords lock the account for 15 minutes. A session with no activity for
   10 hours signs you out (`ADMIN_DASHBOARD_SESSION_HOURS`); sign in again.

Two roles: **admin** can change things, **operator** can only read. Give **admin** only to
people who really need to change paper, coins, ink or settings.

| Page | What it is for | operator | admin |
|---|---|---|---|
| **Guide** | This guide, printed from the browser | read and print | read and print |
| **Kiosk** | The kiosk now: last seen, paper, ₱1/₱5 coins, ink, printer, QR reader, unresolved errors | read | set or refill paper, coins and ink; Collect cash; mark errors resolved; settle owed payments in cash |
| **Accounting** | Revenue and transaction counts per Source (usb, wifi, email, scanner), change and Vouchers, cash collections | read | read |
| **Logs** | Transactions, cash inventory, errors and Admin Actions | read | read; mark errors resolved |
| **Settings** | The settings in the table below | read | change and save |

### Settings and what they mean

There are two ways to change a setting: Kiosk Admin → **Settings** (tap a field, type on
the keypad, **Save**) and the Dashboard's **Settings** page (type the value, **Save**).
Both show the allowed range for each field.

A saved change applies straight away: the kiosk reads each setting when it needs it, so no
restart is needed. A value outside its range is refused and nothing is saved. Every saved
change is written to Admin Actions with who changed it and the old and new value.

| Setting | Unit | Allowed | Default | What it does |
|---|---|---|---|---|
| Voucher expiry | days | 1–365 | 30 | How long a Voucher can be used after it is issued. |
| Voucher lockout | minutes | 1–1440 | 5 | How long wrong Voucher codes lock checking and applying. |
| Pickup window | minutes | 1–10080 | 720 (12 hours) | How long an uploaded or scanned file can be picked up with its code. |
| Count change up to | ₱ | 0–1000 | 50 | Change counted as available for the low-change warning and the payment suggestions. It does not limit the change given. |
| Warn when ₱1 coins fall to | coins | 0–1000 | 0 | Show a low-coin warning at this count. Warning only: change still uses every coin the hopper holds. |
| Warn when ₱5 coins fall to | coins | 0–1000 | 0 | Same, for the ₱5 hopper. |
| Low-change warning | ₱ | 0–1000 | 20 | Warn customers when the change available falls below this. |
| Digital Copy fee | ₱ | 0–100 | 5 | Flat fee for the digital copy (download or email) of a scan. |

### Vouchers

A Voucher is credit the kiosk issues instead of cash. It is a code and a QR. At payment
the customer types the code (or scans the QR) to take its value off the price.

The kiosk issues one when:

- it can't give the customer all their change;
- a print failed, so the whole job is refunded;
- a multi-file print partly printed, so the files that didn't print are refunded;
- the customer cancels printing, for the sheets that didn't come out;
- a paid Digital Copy can't be made;
- a customer walks away leaving cash in the machine;
- an operator settles an interrupted payment (the **Owed payments** task above).

The code is shown once, on the Voucher screen, with its QR and the date it is valid
until. A Voucher stops working after **Voucher expiry** days. Wrong codes lock for
**Voucher lockout** minutes. The Dashboard's **Accounting** page shows how much Voucher
value is outstanding. Kiosk Admin → **Reports** shows the same figures, for **Today**,
**This week**, **This month** or **All time**.

### SMS alerts

The kiosk sends a text to the operator's number for:

- the printer running out of paper;
- a paper jam;
- a printing error;
- an ink tank reaching the low-ink alert level (20%).

Texts go out one at a time from the kiosk's own modem, so one can take up to a minute.

If texts stop arriving, check the Error log for rows with type **SMS**: the modem's own
reason is in the message, for example a prepaid SIM with no load. The modem reads the SIM
only when it starts, so after changing a SIM switch the kiosk off and on again.

### The QR reader

Kiosk Admin's **Device Status** row shows **QR Reader:** as Connected, Not connected, Not
configured or Starting. The Dashboard's **Kiosk** page shows the same text.

- **Not connected**: check the reader's USB cable. The app retries every 5 seconds and
  resumes on its own, and it writes one Error log row (type **QR Reader**) for the loss and
  one for the recovery.
- **Not configured**: this kiosk has no reader set up. Customers can still type their codes.
- **Starting**: the reader is being set up; give it a few seconds.

### Logs

- Touchscreen: Kiosk Admin → **View Data Logs**. Tabs **Transactions**, **Cash Inventory**,
  **Error Log** and **Admin Actions**, with **Newer**, **Older** and **Refresh Data**.
- Dashboard: **Logs**, with the same tables 25 rows per page and Older/Newer. **Kiosk**
  shows the newest unresolved errors.
- **Admin Actions** is the record of operator changes: time, who, where, the action and the
  old and new value. Every edit made on the Dashboard or in Kiosk Admin writes one. An
  edit made directly in the database does not, so use the two screens.
- Kiosk Admin's **Errors:** count and the Dashboard's "Unresolved errors" are the same
  number.
- The kiosk also keeps its own log files on the card; a developer reads those.

### Backups

The kiosk copies its database every hour and keeps the newest copies on its own card, and
sends a copy off the kiosk when that has been set up. Ask the developer for a copy before
any repair, and never edit the database by hand.

### If something else goes wrong

Write down what you saw and the time it happened, take a photo of the screen, and tell the
developer. If a customer is involved, note the reference number shown on the Owed payments
dialog or the Voucher screen.
