# SSP-Plus: Self-Service Printing Kiosk

A touchscreen kiosk (Raspberry Pi, PyQt5) that sells printing and scanning for cash. Customers bring a
file by USB stick, Wi-Fi upload or email, pay with coins or bills, and collect the printout and any
change. The kiosk can also scan and photocopy.

## What it does

* **Three ways in for PDFs**: a USB drive, an upload page on the kiosk's own Wi-Fi hotspot, or an email
  to the kiosk's inbox. Wi-Fi and email files wait under a 6-digit pickup code and a QR code (12 hours by
  default); the customer types or scans it at the kiosk.
* **Scanner and photocopier**: scan to print, or scan to a paid Digital Copy (download or email).
* **Several files per transaction**, each priced by copies and B&W or colour, printed through CUPS.
* **Cash payment**: coin and bill acceptors, coin hoppers for change. Change that can't be paid out
  (or a failed print) becomes a **Voucher**, a bearer credit redeemed by code or QR on a later visit.
  Cash left in at power loss is journaled and owed back to the customer.
* **Ink and paper tracking**: ink is estimated from each page's coverage; paper is a counter. The
  operator gets SMS alerts for low supplies, jams and failures.
* **Kiosk Admin** (touchscreen, behind a PIN) and an **Admin Dashboard** (a separate web app: revenue by
  source, kiosk state, logs, remote edits, an audit trail of operator actions).

The design decisions are written up in [`docs/adr/`](docs/adr/); the vocabulary (Session, Voucher, Source,
Carried Credit and so on) is in [`CONTEXT.md`](CONTEXT.md).

## Run it on a laptop

```bash
cp .env.example .env        # then set SIM_MODE=true
pip install -r requirements.txt
make run-sim                # GUI with no GPIO, CUPS printer or modem needed
make test                   # the test suite, no hardware or database needed
make lint                   # flake8
make run-admin-dashboard    # the Admin Dashboard, on its own port
make screenshots            # renders every screen to screenshots/
```

Run everything from the repo root: `.env` is read from the working directory.

## Where things are

| Path | What |
|---|---|
| `SSP/main_app.py` | Entry point; owns the screen stack |
| `SSP/screens/<name>/` | One folder per screen: `controller.py`, `model.py`, `view.py` |
| `SSP/managers/` | Hardware and background services, sessions, vouchers, accounting |
| `SSP/webapp/` | The Wi-Fi upload portal |
| `SSP/admin_dashboard/` | The Admin Dashboard |
| `SSP/database/` | SQLite schema and access |
| `tests/` | pytest suite |
| `deploy/`, `scripts/` | systemd units, install and check scripts |

## Docs

* [`CLAUDE.md`](CLAUDE.md): architecture and conventions (the most complete description of the code)
* [`docs/SETUP.md`](docs/SETUP.md): development and kiosk setup, hotspot, QR reader
* [`docs/KIOSK_PI_SETUP.md`](docs/KIOSK_PI_SETUP.md): building a kiosk Pi from a fresh OS
* [`docs/CHEATSHEET.md`](docs/CHEATSHEET.md): day-to-day commands
* [`docs/kiosk-checks/`](docs/kiosk-checks/): checklists run on the real kiosk
* [`docs/remaining-work.md`](docs/remaining-work.md): triage list
