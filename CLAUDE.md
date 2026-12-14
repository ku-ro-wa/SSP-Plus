# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Run everything from the **repo root** (`SSP-Plus/`), not from `SSP/`:

```bash
make test      # pytest tests/ -v  (~1300 tests, no hardware/DB required)
make test-hotspot   # hotspot firewall/dnsmasq checks in a Linux container (needs Docker)
make lint      # flake8 SSP/ scripts/  (config in .flake8)
make run-sim   # launches the GUI with SIM_MODE=true (no GPIO/CUPS/modem needed)
make run       # launches the GUI against real hardware (kiosk only)
make run-admin-dashboard   # launches the Admin Dashboard (separate process, own port — see below)
make screenshots   # renders every screen to screenshots/<screen>.png as the 1920×1080 kiosk shows it
```

Run a single test: `python -m pytest tests/test_payment_algorithm.py::TestCalculateChangeBreakdown::test_mixed -v`

`make` auto-detects Python (falls back to `python3`, or the first Windows Python with `pytest` installed when invoked from WSL — see `Makefile`). Override with `make PYTHON=/path/to/python test`.

First-time setup: `cp .env.example .env` and set `SIM_MODE=true` for laptop development. `.env` **must live at the repo root** — `config.py`'s `Config` class resolves it relative to the process's working directory (`.env` by default), and both Makefile targets invoke `python SSP/main_app.py` from the repo root. Running `main_app.py` directly from inside `SSP/` will fail because `.env` isn't there. If `.env` is missing, `config.py` calls `sys.exit(1)` immediately.

SIM_MODE (set via `.env` or as a shell var, which takes precedence — see `make run-sim`) disables GPIO, the CUPS printer submission, and the GSM modem, replacing them with console-logged simulation. It also makes `USBFileManager.get_usb_drives()` (`managers/usb_file_manager.py`) report a fake USB drive instead of doing real OS-level detection, so the `usb` screen auto-navigates to `file_browser` without a physical drive — the fake drive is a local directory (`SIM_USB_DIR` in `.env`, default `SSP/database/sim_usb_drive`) auto-seeded with a placeholder PDF on first run.

## Architecture

### Screen navigation (MVC + QStackedWidget)

`PrintingSystemApp` (`SSP/main_app.py`) owns a `QStackedWidget` and navigates via `show_screen(screen_name)`. `SCREEN_MAP` maps name → index: `idle`, `usb`, `file_browser`, `printing_options`, `payment`, `admin`, `settings`, `data_viewer`, `thank_you` (plus the others in `main_app.py`). Always navigate through `show_screen()` — it calls `on_leave()` on the outgoing screen and `on_enter()` on the incoming one, and (except for `admin`/`thank_you`) redirects to `thank_you` with an error if paper is low (`paper_count <= 3`) or an operator has marked any ink tank empty (0%; low ink alone never stops the kiosk, `main_app._empty_ink_cartridges`).

Each screen under `screens/<name>/` follows MVC with three files:
- `controller.py` — wires view signals to model methods, calls `show_screen()` for navigation
- `model.py` — business logic, hardware interaction, data
- `view.py` — PyQt5 widgets and layout

Customer flow: `idle` → `usb` → `file_browser` → `printing_options` → `payment` → `thank_you`. `admin` and `data_viewer` are side-paths reached via a PIN dialog (`screens/dialogs/pin_dialog/`).

### Inactivity timeout

One timeout for the whole kiosk: `main_app.timeouts` (`managers/timeout_manager.py`), not a timer per screen. A screen declares a `timeout_policy()` on its controller (a `TimeoutPolicy`: seconds, the `action` to run on expiry, an optional `busy()` check, `warn`, `taps_reset`); `show_screen()` hands it over via `_enter_timeout()`. No `timeout_policy()` means no timeout and no label: `idle`, `thank_you`, `admin`, `data_viewer`, `settings`, `reports`. The "Remaining Time" label and the expiry read the same deadline, so they can't drift apart, and an expiry only acts if its screen is still the one showing (`_on_screen_timeout`).

Any tap anywhere restarts it (`ui/activity_filter.py`, an app-wide filter, so screens don't wire buttons to a timer); coins, bills and QR reads call `main_app.note_activity()`. With `TIMEOUT_WARNING_SECONDS` (15) left a modal "Still there?" prompt (`ui/timeout_warning.py`) offers `TIMEOUT_EXTEND_SECONDS` (30) more; on payment it says what happens to cash already inserted. A `busy()` screen never expires (payment while change is dispensing, the scanner mid-scan, homepage behind the PIN dialog). `voucher` (3 min) and `scan_result` (60 s) have fixed countdowns: no prompt, taps don't restart them.

Where an expiry goes: before a file is chosen (`homepage`, `usb`, `wifi`, `email`, `scanner`) back to `idle`; mid-flow (`file_browser`, `print_options`, `payment`, `scan_destination`) back to the `homepage`, with `main_app.end_session()` clearing the customer's temp files. Payment's cash still becomes a Voucher through `show_screen()`'s carried-credit redirect. `tests/test_timeout_manager.py` drives it on a fake clock.

### Voucher balance popup

"Check voucher balance" is a popup, not a screen (`screens/voucher_balance`, opened by `main_app.open_voucher_balance()` from the homepage and print options): a dimmed full-window overlay, so nothing underneath can be tapped, and any `show_screen()` closes it and wipes it. While it's open a Voucher QR read checks the balance rather than doing what the screen underneath would. A balance check keeps nothing: the code isn't remembered for the session, so the customer types or reads it again at payment and a customer who walks away leaves no Voucher for the next one to apply. A balance check shares the wrong-code lockout with payment (ADR 0003).

### Customer guidance (step bar, Help, "How it works")

A first-time customer learns the flow from the screens alone; `docs/guides/customer.md` is the same text as a guide and, above its first `---`, a one-page sign. The four step names live once in `ui/flow.py` (`STEPS`: Choose file, Options, Pay, Print); the step bar, "How it works" and the guide all use them. `ui.widgets.Header(step=..., help_key=...)` puts a non-interactive `StepBar` after the wordmark and a Help button ("? Help") at the right end of the existing 72px header row, so no screen gets taller. Help is a white chip in the same style as the "Remaining Time" pill (`ui/theme.py` `chip_qss`/`CHIP_HEIGHT`, shadow from `widgets.add_chip_shadow`; both are 44px tall, so Help is a full tap target and the two read as a pair), and a gap (`TIMER_CHIP_RESERVE`) keeps the timer chip clear of it; `scripts/render_screens.py` draws the chip on every screen with a Help button and fails on an overlap. Step 1 is on file_browser and the intake screens (usb, wifi, email, scanner: scanning is how that file is chosen); step 2 on print_options and scan_destination (its options choice); step 3 on payment; step 4 on thank_you, hidden while it shows an error. voucher and scan_result (a digital copy has no print step) show none. The Help button is on homepage, usb, wifi, email, scanner, scan_destination, file_browser, print_options, payment and buy_credit, not idle, thank_you, voucher, scan_result or anything admin. All help text is one table, `HELP` in `ui/help_text.py`, keyed by screen name; facts (money, prices, limits, fee, windows) are `{placeholders}` filled from `managers/denominations.py`, config and `settings` when the overlay opens. `main_app.open_help(key)` shows it in an `OverlayDialog` (`ui/help_overlay.py`, `HelpPopup`); any `show_screen()` closes it. While it is open the screen's timeout can't expire: `HelpPopup.hold_timeout()` wraps the screen's `TimeoutPolicy.busy` (no second mechanism), except on `payment` and `buy_credit` (`TIMEOUT_KEEPS_RUNNING_ON`), where cash is in play and the normal timeout and prompt carry on. The homepage's "How it works" button opens the same overlay (`HOW_IT_WORKS`), never automatically; it, "Buy print credit" and "Check voucher balance" are one row of three buttons of one width. The wifi screen and the Portal's upload page tell the customer their phone may say the Wi-Fi has no internet or isn't secure. `tests/test_customer_help.py`.

### Pop-ups

Messages and questions are overlays inside the app window (`ui/dialogs.py`: `MessageDialog`, the `warning`/`information`/`critical` helpers, and `OverlayDialog` for custom content such as the PIN dialog), never `QMessageBox` or another top-level window: a separate window gets the window manager's title bar, and on the kiosk maximising then minimising one left the customer on the Pi desktop. `OverlayDialog` keeps QDialog's calling style (`exec_()` returns `QDialog.Accepted`/`Rejected`); tests answer one through `OverlayDialog.active()`. As a backstop, the main window returns to fullscreen if it is minimised (off in SIM_MODE). `tests/test_kiosk_dialogs.py` fails if a screen uses `QMessageBox`.

### Background threads

Two persistent `QThread` managers are started in `PrintingSystemApp.__init__` and stopped in `cleanup()`:
- `DatabaseThreadManager` (`managers/db_threader.py`) — serializes SQLite writes to avoid cross-thread conflicts
- `InkAnalysisThreadManager` (`managers/ink_analysis_threader.py`) — runs PDF ink analysis off the main thread

### Hardware integration

| Component | Manager | Library |
|-----------|---------|---------|
| Printer (CUPS) | `managers/printer_manager.py` + `managers/printer_thread.py` | `subprocess` (`lp`/`lpstat`) |
| Coin/bill acceptors | `managers/persistent_gpio.py` | `pigpio` (GPIO pulse counting) |
| Coin hoppers (change dispenser) | `managers/hopper_manager.py` (`ChangeDispenser`, `HopperController`) | `pigpio` |
| SMS alerts | `managers/sms_manager.py` | `pyserial` (AT commands to GSM modem) |
| QR reader (kiosk 2D reader) | `managers/qr_reader.py` | `pyserial` (USB serial, CR-terminated reads) |

SMS alerts go to `PHONE_NUMBER` (blank or the `09XXXXXXXXX` placeholder = none sent) through the GSM modem on `/dev/serial0`. Every alert goes through `sms_manager.send_operator_alert()`: a background thread, one send at a time, opening and closing the port per message, so no caller ever waits on the modem. A send counts only once the network answers `+CMGS` (waited for up to 60 s; Globe has taken ~45 s); otherwise one `error_log` row (`SMS`) with the modem's reason, e.g. `+CMS ERROR: ...` (a prepaid SIM with no load is refused this way). After putting a SIM in, restart the modem (power or `AT+CFUN=1,1`): it only reads the SIM at startup. One SMS per print failure, sent by `main_app.on_print_failed` (the printer thread only sends the out-of-paper one, which `on_print_failed` then skips). Test the modem on its own from the repo root (where `.env` is), app stopped: `PYTHONPATH=SSP python -c "from managers.sms_manager import get_sms_manager as g; print(g().send_sms_and_close('test'))"` (prefix `PHONE_NUMBER=... SIM_MODE=false` to override `.env`).

The QR reader is on when `QR_READER_PORT` is set in `.env` (blank = off, typed codes only, and the screens' `ReaderHint` is hidden). Reads are
classified and decided in `managers/qr_reader.py` (`classify_payload`, `decide_qr_read`), then
`main_app._on_qr_read` acts on them via `open_session_files()` — the same path a typed OTP takes.
Accepting screens are idle, homepage, wifi and email (each has `show_qr_message()` for the reply).
A Voucher read (`V1:`) is handed to `payment` (`apply_voucher_code`) or, while the balance popup
is open over any screen (`main_app._qr_context`), to the popup (`check_voucher_code`); both ignore
every other read, and all other screens ignore reads silently.
A payload read again within 3 s of its last accepted read is dropped, even with other reads in
between (`DuplicateReadFilter`; the reader's own duplicate time can't be set over serial). On
every port open `QrReaderManager` first re-sends the reader's settings as `#<code>;` (`KIOSK_CONFIG`, ~8 s; reads during it are held until it ends); NAKed or unanswered codes write one
`error_log` row per open. In `SIM_MODE`, Ctrl+Shift+Q opens a box to inject a payload. If the
reader is unplugged or fails to open, `QrReaderManager` goes `unavailable`, retries every 5 s and
resumes on its own; each loss and recovery writes one `error_log` row (`QR Reader`), and Kiosk Admin
shows the status (blank port = "Not configured"). See ADR 0004.

`pigpio` requires the `pigpiod` daemon. With `SIM_MODE` off, `main()` refuses to start if either is missing (`managers/gpio_check.py`), so a kiosk can never show customers the payment screen's simulated coin/bill buttons; those buttons appear only when `SIM_MODE=true`. The GPIO managers' own simulated fallbacks remain for SIM_MODE and tests. Pi install steps: "pigpio (kiosk)" in `docs/SETUP.md`. `main()` also refuses to start while another copy holds the single-instance lock (`managers/instance_lock.py`, an flock on `$TMPDIR/ssp-kiosk.lock`), since two copies fight over the GPIO, QR reader, port 8000 and DB; a refused copy exits 3 (`EXIT_ALREADY_RUNNING`), which the kiosk's `ssp-kiosk` user service (`scripts/install_kiosk_service.sh`, `docs/KIOSK_PI_SETUP.md` §14: started from labwc autostart, `Restart=always`) doesn't retry. Everything the app prints also goes to `SSP/logs/app.log`, timestamped (`utils/run_log.py`, rotated to `app.log.1` past 20 MB at startup); a terminal that goes away is dropped with one note instead of crashing the app (a `print` to a dead pipe raised inside Qt, which PyQt5 turns into `abort()`, skipping cleanup). SIGINT, SIGTERM and SIGHUP all close the window so `cleanup()` runs; native crashes still go to `SSP/logs/crash.log`, between per-run markers (`utils/crash_log.py`: `--- pid N started <time> ---`, then `--- pid N event loop ended <time> ---` once `app.exec_()` returns), so a dump below a run's "event loop ended" line happened after the app closed. For a hang, `pkill -USR1 -f main_app.py` adds every thread's stack to `crash.log` without stopping the app. `scripts/exit_crash_loop.sh` starts and closes the app N times on the kiosk and counts the runs that crash on the way out.

**`managers/payment_handler.py` is dead code.** Nothing imports it; `screens/payment/model.py` wires up `managers/persistent_gpio.py`. If you're changing acceptor behavior, edit `persistent_gpio.py`, not `payment_handler.py`.

Acceptor and hopper pins come from the kiosk model: `KIOSK_MODEL` in `.env` (`old`, the default, or `new`) picks a pin set from `KIOSK_MODEL_PINS` in `config.py`. Any of `COIN_PIN`, `COIN_INHIBIT_PIN`, `BILL_PIN`, `BILL_INHIBIT_PIN`, `HOPPER_A_SIGNAL_PIN`, `HOPPER_A_ENABLE_PIN`, `HOPPER_B_SIGNAL_PIN`, `HOPPER_B_ENABLE_PIN` set in `.env` overrides the model's value (`tests/test_kiosk_model_pins.py`). The startup `Coin acceptor (...)` line names the model. The idle/payment controllers' "manual disable" backups and `main_app`'s startup disable still hardcode inhibit pins 22/23 (the same on both models).

`CHANGE_HOPPERS=false` in `.env` (default `true`, separate from `KIOSK_MODEL`) is for a kiosk without change hoppers; none exists yet, so it's tried with `CHANGE_HOPPERS=false make run-sim`. `config.change_hoppers` is read live: `PaymentAlgorithmManager` reports no hopper coins and never a low-change warning, so all change is a predicted Shortfall and becomes a Voucher (payment skips `ChangeDispenser`, and `vouchers_enabled` can't switch that Voucher off); `stop_all_hopper_motors()` leaves the pins alone; the coin settings (`needs_hoppers` in `settings_catalog.py`), Kiosk Admin's coin counters and `/kiosk`'s Coins card are hidden, leaving Collect cash (`POST /kiosk/coins` answers 409). `cash_inventory`'s ₱1/₱5 counts are then just coins in the cash box. Fitted hoppers can also be switched off for a while (a jam, or to try the no-hopper behaviour on a real kiosk): "Switch hoppers off" in Kiosk Admin's coin box or on `/kiosk` (`admin` only, `POST /kiosk/hoppers`) sets the `change_hoppers_off` setting, recorded in `admin_actions`. `managers/change_hoppers.py` holds both facts: `hoppers_fitted()` (.env, the hardware) decides what's shown and whether the motors are stopped, `hoppers_in_use(db)` (fitted and not switched off) decides how change is given. The switch can't turn on hoppers .env says aren't fitted (`tests/test_no_change_hoppers.py`).

The `new` model differs in coin input GPIO 17 and swapped hopper sensors (A on 26, B on 9), confirmed on that kiosk by GPIO scan (2026-10-22). Check a kiosk's real wiring with `scripts/gpio_scan.py` (on the kiosk, app stopped: `baseline`, `coins`, `hopper A|B`, and `empty A|B` to run a hopper until Ctrl+C), which counts low pulses on every non-output GPIO. The `old` model's pins, found that way:
- Coin acceptor input: GPIO 12; inhibit (active high, HIGH=enabled): GPIO 22
- Bill acceptor input: GPIO 18; inhibit (active low, LOW=enabled): GPIO 23
- Hopper A (₱1 coins): coin-out sensor GPIO 9, enable GPIO 24 (active low)
- Hopper B (₱5 coins): coin-out sensor GPIO 26, enable GPIO 25 (active low)

The coin line is noisy (sub-millisecond spikes even with no coin). With `COIN_PULSE_FILTER=true` (default) `PersistentGPIO` sets a pigpio glitch filter (`COIN_GLITCH_FILTER_US`) and counts only low pulses `COIN_PULSE_MIN_MS`–`COIN_PULSE_MAX_MS` wide; `false` falls back to falling-edge counting with a 0.1 s debounce, for checking the wiring alone. Pulse counts that match no coin are logged (`Coin ignored`) instead of dropped silently, and so are pulses the width filter drops — a coin whose pulses are all outside the window credits nothing and would otherwise leave no trace at all (`tests/test_persistent_gpio_coin_filter.py`). The bill line gets the same treatment (`BILL_PULSE_FILTER`, `BILL_GLITCH_FILTER_US`, `BILL_PULSE_MIN_MS`–`BILL_PULSE_MAX_MS`, default 20–150 ms): it carries sub-0.1 ms spikes in and between bills, which used to add pulses (a ₱50 read as 7, a ₱100 as 13, two stray spikes as a ₱20); real bill pulses are ~50 ms. Unmatched counts log `Bill ignored`, and so do width-rejected pulses (`tests/test_persistent_gpio_bill_filter.py`).

The old-design ₱5 coin sends 14 pulses (13–15 accepted) and lands in the cash box with the ₱10/₱20 coins, not in the ₱5 hopper; this is how the acceptor is built and won't change. `PersistentGPIO` reports it as `old_five_inserted`, not `coin_inserted(5)`: `PaymentModel` credits ₱5 but keeps it out of `cash_received`, so it never enters the ₱5 count in `cash_inventory` (the payment journal holds it apart as `old5`, so power-loss recovery owes it without counting it). Collect cash therefore leaves these coins out; the operator counts them by hand (`docs/kiosk-checks/README.md` §4.8).

The hopper sensor lines pick up motor noise too, so `HopperController` sets a 5 ms glitch filter and counts a coin as one low pulse 20–300 ms wide (43–183 ms measured). A coin the sensor doesn't see within `DISPENSING_TIMEOUT` (1.5 s, the hoppers pay ~5 coins/s) stops that hopper with no retry, so an empty or jammed hopper, or a sensor that never registers coins, lets out a few coins at most and the rest of the change becomes a Voucher (`tests/test_hopper_controller.py`). From auto-complete until the change is out, the payment screen ignores Back and defers its timeout (`PaymentModel.is_busy()`), since leaving stops the hoppers. pigpiod keeps a motor's enable pin low after the app exits, so `main_app` stops both motors (`stop_all_hopper_motors()`) at startup and first thing in `cleanup()`, after ending any payout. A credited coin or bill restarts the payment screen's 60 s timeout.

### Sessions (Wi-Fi, email, scanner intake)

`managers/session_manager.py` ties one batch of already-validated, on-disk files to a 6-digit
OTP and a QR payload (`session_id:otp`). The adapters under `managers/adapters/`
(`wifi_adapter.py`, `email_adapter.py`, `scan_adapter.py`) validate the file and call
`create_session()`; the kiosk's `open_session_files()` path (typed OTP or a Session QR read)
copies the files into a private working directory for the print flow.

The pickup window is **12 hours** (`DEFAULT_EXPIRY_MINUTES = 720` in `session_manager.py`),
overridden by the `session_expiry_minutes` setting when one is set. Inside the window a
Session is reusable without limit — no use counter, and no per-use expiry: `verify_otp()`
answers a Session already `verified` while it still exists, so the same code opens its files
as many times as the customer likes.

Typed pickup codes have an attempt limit of their own, one counter shared by the Wi-Fi and
Email screens (`managers/pickup_code_lockout.py`, `settings` rows
`pickup_code_failed_attempts`/`pickup_code_locked_until`, 5 misses then 5 minutes, both
setting-overridable via `pickup_code_max_attempts`/`pickup_code_lockout_minutes`). While it
runs the keypad, entry field and Send are disabled and the banner counts down, and even the
right code is refused; a correct code resets it, and the deadline is wall-clock, so leaving
the screen or restarting doesn't clear it. Only guesses count: `SessionManager.verify_typed_otp()`
returns an `OtpLookup` whose `matched` says whether the code belonged to any Session (of this
Source or another), so retyping a real code that is expired, locked out, or typed on the wrong
upload screen doesn't. QR reads never consult it — they
keep locking the individual Session. The Portal's `/redeem` has its own per-request-address
sliding window instead (`webapp/rate_limit.py`: 5 wrong codes in 15 minutes on one address
→ 429 + `Retry-After`), deliberately not the kiosk's counter in either direction (ADR 0009);
`tests/test_pickup_code_lockout.py` and `tests/test_redeem_route.py` drive both on a fake
clock.

The Portal's `POST /upload` has two limits of its own, checked by a middleware before the body
is read (`webapp/upload_guard.py`): `PORTAL_UPLOADS_PER_PHONE` requests (default 10) per
`PORTAL_UPLOAD_WINDOW_MINUTES` (10) from one address, then 429 + `Retry-After`; and 507 when the
upload would leave less than `MIN_FREE_STORAGE_MB` (1024) free, with one `error_log` row
(`Wi-Fi Portal`) per hour. Per address and in memory, like `/redeem`'s. `tests/conftest.py`
gives every test a fresh guard; `tests/test_upload_guard.py` covers it.

`main_app._setup_session_cleanup()` sweeps past-expiry Sessions — their files, any session
folder, and the DB row — once at startup and then every 5 minutes on a `QTimer`
(`_session_cleanup_timer`, stopped in `cleanup()` next to the heartbeat timer; main-thread
writes, so no `db_threader` hop), printing the count only when it is above zero. Only rows
whose `expires_at` has already passed are taken, so a Session issued moments ago is safe and
a second pass straight after the first finds nothing; a Portal download that happens to span
its Session's expiry can still fail mid-flow with "Session expired", which is accepted rather
than worked around. `tests/test_session_manager.py` covers the cleanup itself, the 12-hour
default and the setting override; `tests/test_session_cleanup_schedule.py` covers the timer.

### Database

SQLite at `SSP/database/ssp_database.db` (path is derived from `models.py`'s own location, so it's stable regardless of CWD — unlike `.env`). Schema is created by `database/models.py:init_db()`, called once at startup from `main()`. Tables: `transactions` (has a `source` column, see Admin Dashboard below), `cash_inventory`,
`cash_collections` + `cash_collection_items` (a Kiosk Admin "Collect cash" records the counts, then zeroes `cash_inventory`; coin figures are a physical count, not coins received; listed read-only on `/accounting`, issue #110),
`error_log`, `printer_status`, `cmyk_ink_levels`, `settings`, `sessions`, `email_intake_log`,
`transaction_files` (one row per file of a multi-file transaction, with `transactions.file_count`;
no rows for older transactions, which read as one file; created by `migrate_transaction_files()`,
which both `init_db()` and the dashboard's `open_db()` run; `partly_printed` revenue is the cost of
its `printed` files), `users`, `dashboard_login_log` (the last two are Admin Dashboard accounts/login-audit, unrelated
to the touchscreen's own `ADMIN_PIN`).

`main_app` writes two kiosk-liveness facts to the `settings` table for the Admin Dashboard to read
(`managers/kiosk_status.py`, issue #42): `kiosk_last_seen` (an ISO 8601 heartbeat, written at
startup and refreshed ~every 60 s by a `QTimer`) and `qr_reader_status` (the same one-line text
Kiosk Admin shows — `describe_reader_status`: "Connected"/"Not connected"/"Not configured"/
"Starting" — written at startup and on every reader status change). Both go through
`DatabaseThreadManager.update_setting` (the QR write fires on the reader thread); a failed write is
logged and never disturbs the kiosk.

On the kiosk an hourly systemd timer (`ssp-db-backup.timer`, installed by `scripts/install_backup_timer.sh`) runs `scripts/backup_db.sh`: an online-backup snapshot, gzipped, newest `BACKUP_KEEP` kept in `BACKUP_DIR`, all of them rsynced to `BACKUP_REMOTE` if set (settings read from `.env` by the script itself). Restore steps: `docs/KIOSK_PI_SETUP.md`, "Database backups".

All DB access goes through `DatabaseManager` (`database/db_manager.py`). Writes triggered from non-main threads must go through `DatabaseThreadManager` (`db_threader`) to avoid SQLite's same-thread restriction.

### Admin Dashboard (`SSP/admin_dashboard/`)

A separate, authenticated FastAPI/Uvicorn process for kiosk revenue reporting — sibling to
`SSP/webapp/` (the Wi-Fi portal), never started by `main_app.py` or `WebAppThreadManager`.
Start it with `make run-admin-dashboard`; it runs on its own port (`ADMIN_DASHBOARD_PORT`,
default 8100, distinct from the Wi-Fi portal's 8000) so a bug or compromise in the low-trust,
unauthenticated portal can never become a path into this DB-write-capable surface. It binds
`ADMIN_DASHBOARD_HOST` (default `127.0.0.1`), so off the kiosk it's reached only through an SSH
tunnel (`ssh -L 8100:127.0.0.1:8100 ...`) until Tailscale Serve (ADR-0005); `ADMIN_DASHBOARD_SECURE_COOKIE`
marks the login cookie `Secure` once HTTPS exists (`auth.set_session_cookie`, the one place the
cookie is issued). Boot service: `scripts/install_dashboard_service.sh` installs
`deploy/systemd/ssp-admin-dashboard.service`. Every response carries a strict CSP and other
security headers (`admin_dashboard/security_headers.py`, issue #162; pages and JSON `no-store`),
so templates hold no inline `<script>` code, `on*=` handlers or `style=` attributes: JS goes in
`static/js/<page>.js`, CSS in `static/css/dashboard.css` (page rules scoped by base.html's
`<body class="page-{{ active }}">`), server data in a `<script type="application/json">` block via
`|tojson`. `tests/test_dashboard_security_headers.py` greps the templates.

Auth is individual accounts in a `users` table, Argon2id-hashed passwords, two roles: `admin`
(full read/write) and `operator` (read-only), both unrelated to the touchscreen's
`Kiosk Admin`/`ADMIN_PIN`. The session cookie carries only the username; the role is read from
`users` on every request. `database/models.py`'s `migrate_dashboard_roles` renamed the original
`dev`/`admin` roles once, guarded by a settings marker. Accounts are created and passwords reset only via
`admin_dashboard/cli.py`, run by hand on the kiosk — no self-service signup or reset flow.
Login issues a signed cookie session with a 10-hour sliding inactivity timeout
(`ADMIN_DASHBOARD_SESSION_HOURS`); 5 consecutive failed attempts locks the account for
`ADMIN_DASHBOARD_LOCKOUT_MINUTES`; every attempt (success or failure) is written to
`dashboard_login_log`.

The figures (`range_start`, voucher and collection totals) live in `managers/accounting_report.py`, shared with Kiosk Admin's Reports screen (`screens/reports`, issue #130), so the two can't disagree.

`/accounting` (HTML) and `/accounting/data?range=today|week|month|all` (JSON) show per-Source
(`usb`/`wifi`/`email`/`scanner`) revenue and transaction-count aggregates via
`DatabaseManager.get_accounting_summary()` — a `scanner`-sourced row only exists when the scan's
destination was print (a Photocopy) and/or a paid Digital Copy (`copies` = 0 when it's the
Digital Copy alone). The scan's digital copy (download/email) costs a flat fee
(`managers/digital_fee.py`: the `scan_digital_fee` setting (Settings screen or Dashboard), else `SCAN_DIGITAL_FEE`),
and nothing is delivered before payment: `scan_destination` routes print-only to
`printing_options`, print + digital to `printing_options` with the fee added, and digital-only
straight to `payment` (`print_job: False`). `PaymentModel._prepare_digital_copy()` creates the
session once paid, then `scan_result` shows the OTP (before `thank_you` starts the print); a
failed session becomes a refund Voucher. Both also carry `vouchers`: change dispensed and Voucher value issued / Applied
summed from the same completed transactions (`get_change_and_voucher_totals()`), plus the
outstanding Voucher liability — remaining value of unexpired Vouchers as of now, ignoring the
filter (`get_voucher_liability()`). `/paper-reset` (the SMS fuzzy-match reset fallback) is `admin`-only.
Real transactions get their `source` value from `screens/print_options/controller.py`'s
`self.source` (set per intake screen — usb/wifi/email/scanner controllers all call
`set_pdf_data(..., source=...)`), carried through `payment/model.py`'s `transaction_data` dict
into `DatabaseManager.log_transaction`, which persists it to `transactions.source`.

Demo/fixture data for developing the dashboard's visuals lives in a completely separate,
`SIM_MODE`-gated SQLite file (`SSP/database/ssp_database.sim.db`), populated by
`admin_dashboard/seed_demo_data.py` — the real `ssp_database.db` is never touched by it.

Tests (`tests/test_admin_dashboard.py`) drive `admin_dashboard.main:app` in-process via
`fastapi.testclient.TestClient`, overriding only the `get_db` dependency (pointed at a temp
SQLite file) — auth, sessions, lockout, role-gating, and aggregate queries all run through
real HTTP requests against the real app, no mocked business logic.

See `docs/adr/0002-admin-dashboard-auth-and-remote-access-architecture.md` and CONTEXT.md's
"Admin Dashboard" glossary section for the full design and rationale.

### Runtime settings (issue #106)

`managers/settings_catalog.py` lists the eight operator-editable `settings` keys (Voucher expiry/lockout, pickup window, max change, coin reserves, low-change warning, Digital Copy fee; the fee's unset default is the `SCAN_DIGITAL_FEE` env value, via `default_source`) with label, unit, min/max and default; `validate_many`/`save_many` are all-or-nothing and reject rather than clamp. Kiosk Admin's `settings` screen (`screens/settings/`, button on the admin screen) and the Dashboard's `/settings` (`admin` writes, `operator` reads) both render and save through it. `vouchers_enabled` is deliberately not in the catalog. `tests/test_settings_catalog.py` fails if a default drifts from the manager that reads it.

### Admin actions (issue #134)

`admin_actions` (`managers/admin_actions.py`, created by `init_db()` and the dashboard's `open_db()`) is the audit trail of operator changes: time, who (dashboard username, or `kiosk` behind `ADMIN_PIN`), where (`dashboard` + source IP, or `touchscreen`), action, old and new value. `record_action()` skips a save that doesn't change the value and never raises (a failed write is logged). Recorded today: paper, coin and ink edits and Collect cash (`screens/admin/model.py`), settings changes (touchscreen `SettingsModel.save` and the Dashboard's `POST /settings`, one row per changed key) and `/paper-reset`. Automatic changes (a print using paper, change leaving the hoppers, the printer reporting the tray empty) aren't operator actions. Shown newest first, `PAGE_SIZE` per page, on `/logs` and in the data viewer's Admin Actions tab, both reading `DatabaseManager.get_admin_action_page()`. Operator writes go through `managers/inventory_edits.py` (below) or call `record_action()` themselves (#136 adds mark-resolved). `tests/test_admin_actions.py`.

### Remote edits (issue #135)

`/kiosk` has edit controls for the `admin` role only (`operator` sees the values without them; a POST gets 403): paper (set, Refill), ₱1/₱5 coins (set, Refill All), ink (set, Refill All) and Collect cash (a preview and confirm, then `POST /kiosk/collect-cash` with the confirmed `expected_total`, refused with 409 if the counts moved). `managers/inventory_edits.py` holds the ranges, validation, refill values and writes; `screens/admin/model.py` and `admin_dashboard/routers/kiosk.py` both call it, so the two sides can't disagree, and each edit writes its `admin_actions` row there. A touchscreen open during a remote edit keeps the old value until reopened (ADR 0005); paper writes reread the DB first. `tests/test_dashboard_edits.py`.

### Logs on both sides (issue #131)

The Dashboard's `/logs` and the touchscreen data viewer (`screens/data_viewer/`) show the same transaction and error columns (`managers/log_pages.py`: `TRANSACTION_COLUMNS`, `ERROR_COLUMNS`, `PAGE_SIZE`; the viewer adds an ID first), read with `DatabaseManager.get_transaction_page()`/`get_error_page()` newest first, with Newer/Older paging on both. `tests/test_data_viewer_columns.py` compares the rendered headers, rows and pages with `/logs`.

### Resolving errors (issue #136)

`error_log.resolved` is set only by an operator, never automatically after a later success (ADR 0005). `managers/error_resolution.py` `resolve_error()` marks one row (`DatabaseManager.mark_error_resolved`) and writes an `error_resolved` `admin_actions` row (`#id Type: message` → `resolved`); marking an already-resolved row changes and writes nothing. Callers: `POST /errors/{id}/resolve` (`admin` only; buttons on `/kiosk` and `/logs`), the data viewer's "Mark selected resolved", and the thank-you screen's PIN override, which resolves the row its own `show_printing_error` logged (`ThankYouModel.error_id`; jam / no-paper screens that log nothing resolve nothing). `/kiosk`'s "Unresolved errors" and Kiosk Admin's "Errors:" both read `DatabaseManager.count_unresolved_errors()`. `tests/test_mark_resolved.py`.

### Operator guide

`docs/guides/operator.md` is the one operator guide, written for shop staff (`docs/CHEATSHEET.md`
is the developer version). Three places read that one file: the Admin Dashboard's `/guide`
renders it server-side with the `markdown` package at request time (so an edit needs no restart)
for both roles, Kiosk Admin's **Guide** button shows it in an `OverlayDialog` over the admin
screen (`ui/guide_dialog.py`, a `QTextBrowser` with drag scrolling), and printing `/guide` from
a browser is the copy kept in the cabinet — a `<!-- print-break -->` marker in the file keeps
Quick tasks on the first printed page. `tests/test_operator_guide.py` fails if the guide names a
Kiosk Admin label, or a dashboard page, that no longer exists.

### Configuration

All runtime config comes from `.env` via `config.py`'s `get_config()` (global `Config` singleton). `Config._load_env_file()` uses `os.environ.setdefault`, so a shell-exported var always overrides `.env` (this is how `make run-sim` forces `SIM_MODE=true` without editing `.env`). Accessing an unset key raises `KeyError` (see `Config.get`) — there are no silent defaults except `sim_mode`, which returns `False` if unset.

The touchscreen UI is laid out in fixed pixels for an ~800px-tall screen; `main()` scales all of it with Qt's `QT_SCALE_FACTOR`, set by `ui/scaling.py` from `UI_SCALE` (blank/`auto` = screen height ÷ 800, minimum 1; a number forces that scale). Keep every screen within 800 logical px tall (admin is ~768; wifi and email are ~704 with their QR, keypad and a status showing; payment is ~788 with "Use a voucher" open, where the receipt shrinks to the total and the keypad is two rows), or it overflows on the 1080-tall kiosk panel; the homepage is ~764 with the low-change banner and a QR reply both showing. Keep every screen within the panel's width too: give long text `setWordWrap(True)`. The window takes the largest minimum size of any screen, so one screen too big for the panel clips every screen, even ones that fit (seen on the kiosk after a no-paper error). `tests/test_screen_render.py` fails if a screen is too tall or too wide.

The UI renders the same however it's launched (desktop terminal, SSH, systemd, a laptop): `main()` calls `ui/scaling.py`'s `pin_render_environment()` first (on Linux forces `QT_QPA_PLATFORM=xcb` and drops the desktop's Qt theme/DPI variables), `apply_theme()` uses the Fusion style and the Inter font bundled in `SSP/assets/fonts/`, and the base font is sized in pixels, never points. Startup prints a `Render:` line (platform, screen, scale, DPI, font); two launches with the same line look the same. `make screenshots` (`scripts/render_screens.py`) is the reference picture for UI changes. Text sizes and colours come from `ui/theme.py`'s `FONT`/`COLORS` (smallest text 16px, body text semibold, secondary/muted greys at WCAG AA contrast); use those tokens rather than hardcoded px.

### Print job flow

1. `file_browser` (select file) → `printing_options` (set copies/color/pages) → `payment` (insert coins/bills)
2. The job travels as `payment_data = {'items': [PrintItem, ...], 'total_cost', 'source', ...}` (`managers/print_items.py`; no loose `pdf_data`/`copies`/... keys). `PaymentModel._start_printing()` stores `main_app.current_print_job = {'items', 'payment_ref', 'digital_fee_refunded'}` and the thank-you screen calls `printer_manager.print_items(items)` (one or several items, ADR 0010). `file_browser` has a tick box per file (tick order = print order, shown 1, 2, 3; an unreadable file can't be ticked; at most `MAX_FILES_PER_TRANSACTION` = 10; the first readable file is ticked on load; Continue needs one ticked file and a page selected in each) and calls `printing_options_screen.set_items([PrintItem, ...], source)`. `print_options` shows one row per file (B&W/Color, copies, price) in a touch-scrolled list; each file is priced on its own (color analysis cached per file and page selection, Continue disabled while any runs) and the paper check uses `total_sheets(items)`. `payment` summarises several files as `"<n> files"` and `"Varies"` where copies or color mode differ
3. `PrinterThread(items, printer)` first builds **every** item's temp PDF (so deleting the Session folders mid-job can't stop it; one that can't be built fails the job with nothing submitted), then sends the items last first, one CUPS job each, emitting `file_started`/`file_printed(position, temp_pdf_path)` and finally `print_success()`; a failure cancels that job, deletes the unsent PDFs and submits nothing more. Each temp PDF contains only the item's selected pages (via PyMuPDF/`fitz`) — last page first, because the HP Smart Tank lays each sheet face up on top of the last, so a job sent in reading order comes out reversed; the on-screen page selection is unchanged and the temporary PDF is the only place the order is reversed (issue #118) — submits it to CUPS with `lp` asking for collated copies (`-o collate=true`, whole sets 1,2,3,1,2,3), then polls `lpstat -l -p <printer>` for job completion, paper jams, and media-empty alerts (sends SMS on jam/no-paper via `sms_manager`). A `paused` alert (CUPS disabled the queue) fails the job, and `check_printer_availability()` refuses a `disabled` queue before submitting. The job counts as printed only once it has left `lpstat -o` and is confirmed printed (ADR 0013, `_confirm_printed`): by the printer's page count when it can be read (every sheet up to that file out), else by the job state CUPS kept (`cups_job_state`: `canceled`/`aborted` didn't print), else as printed (`tests/test_print_job_outcome.py`). The customer can stop a job from the thank-you screen's **Cancel printing** (ADR 0013; shown until the printer's count reaches the last sheet, or without a count until the last file is sent; asks first): `PrinterManager.cancel_print()` → `PrinterThread.request_cancel()`, which `cancel`s the job printing, sends no more files, waits for the count to stay put 10 s (at most 60 s: the sheet already started still prints) and emits `print_cancelled(sheets out, -1 unknown)`, not success or failure (`tests/test_print_cancel.py`). This thread is the only thing that reports success: the thank-you screen just waits for its signals (`tests/test_printer_completion.py`)
4. Settlement happens before printing: once change is out, `PaymentModel.settle_transaction()` logs the `transactions` row as `paid` and updates `cash_inventory` (received coins added, dispensed change subtracted), once per `payment_ref`. The print outcome then moves the row (`managers/print_refund.py`): on success `completed` (paper count and ink analysis run per file in `main_app.on_file_printed`, the analysis callback deleting that file's temp PDF); on failure with nothing printed `print_failed` plus one refund Voucher worth `total_cost` (shown on the voucher screen, `VoucherModel.REFUND`), and the CUPS job is cancelled; if some files had already printed, `partly_printed` (`refund_partly_printed`, `VoucherModel.PARTIAL_REFUND`) refunds the unprinted files' cost in one Voucher and only the printed files count as revenue. The thank-you screen never redirects to idle while the print thread runs (`tests/test_multi_file_print_flow.py`). Only `completed` counts as revenue (plus a `partly_printed` row's printed files); `print_failed` still counts toward change dispensed / Vouchers Applied (issue #59). A customer cancel ends `cancelled` (`main_app.on_print_cancelled` → `refund_cancelled_print`): one Voucher for the sheets that didn't come out (`owed_for` on the print plan; without a count, the files not yet sent), `VoucherModel.CANCELLED`, then idle; revenue is the rest, stored in `transactions.revenue` (only set for `cancelled`); paper comes off by the sheets out plus one for a possible blank sheet; no SMS, no `error_log` row. A paid Digital Copy that can't be made is refunded as a Voucher for the fee (`record_digital_refund`): a digital-only sale ends as `digital_failed` (not revenue, counted like `print_failed` in the change/Voucher totals); with a print the row stays `paid` and only `voucher_issued` is updated
5. `InkAnalysisThreadManager` uses `pdf2image` + OpenCV on the temp PDF to estimate CMYK consumption and updates `cmyk_ink_levels` The estimate (`managers/ink_analysis_manager.py`) is whole-page CMYK coverage (naive RGB→CMYK, white pixels count as zero, so a sparse page costs little), turned into a share of each tank by the `INK_YIELD_*_PAGES` bottle yields at 5% standard coverage. Black is charged from K coverage and C, M and Y each from their own (`_channel_costs`, results carry `cyan_percent` etc.; an older result with only `color_cartridge_percent` falls back to charging it to all three). A B&W job charges black only. Averaging over inked pixels only, as it once did, made tanks drain about 10× too fast (`tests/test_ink_supply.py`)
6. Each temp PDF is deleted only after its ink analysis completes (`PrinterManager.cleanup_temp_pdf(path)`), since analysis needs it even if the original USB drive was removed

### Payment logic

`PaymentAlgorithmManager` (`managers/payment_algorithm_manager.py`) calculates change feasibility from current ₱1/₱5 coin inventory and suggests payment amounts when exact change can't be made. Change dispensing only attempts the coins `cash_inventory` says the hoppers hold (`coin_limits`), as many ₱5s as possible then ₱1s, and a ₱5 hopper failure is topped up with ₱1s. Whatever doesn't come out is the Shortfall, which `payment/model.py` records in a per-payment `ShortfallOutcome` and labels `ShortfallCause.PREDICTED` (the inventory couldn't cover it) or `ShortfallCause.HOPPER_FAILURE` (a hopper stopped early) and turns into a Voucher (ADR 0003). Min coin thresholds and max change limits are configurable via the `settings` DB table. When `get_max_dispensable_change()` is below `low_change_warning_threshold` (`settings`, default ₱20), idle and the homepage show a low-change banner (re-checked on every `on_enter()`) and tapping through idle asks "Continue anyway / Cancel" (`tests/test_low_change_warnings.py`). The manager's unit tests (`tests/test_payment_algorithm.py`) are pure logic with a mocked `DatabaseManager`. Cash put in without completing the payment is never dropped: `PaymentModel.on_leave()` keeps it as Carried Credit (`CarriedCredit`), restored by the next `on_enter()`; `main_app.show_screen()` calls `redirect_for_carried_credit()`, which, for any destination other than payment/printing_options, issues a Voucher for it, logs a `cancelled_partial_payment` row and shows the voucher screen first (its `on_continue` goes on to the destination; nothing prints). See ADR 0012. The dispense → Shortfall → Voucher path is covered end to end in SIM_MODE by `tests/test_payment_change_flow.py` (real models and `DispenseThread`, offscreen `VoucherController`, temp SQLite).

### Print credit (ADR 0014)

"Buy print credit" on the homepage opens `screens/buy_credit`: the acceptors take any amount (cash only, no Voucher) and **Get my credit** turns all of it into one Voucher worth the cash plus a bonus (`managers/print_credit.py`, `BONUS_TIERS`: 10% from ₱50, 15% from ₱100, 20% from ₱500, rounded down), shown on the voucher screen (`VoucherModel.PURCHASED`). It never expires (`expires_at` = `voucher_manager.NEVER_EXPIRES`, 9999-12-31, so `expires_at > now` queries need no special case). Back shows only before money goes in; a timeout with money in saves it as credit. Every coin and bill is journaled like a payment; `record_purchase()` saves the `credit_purchase` transaction (not revenue), the inventory, the journal row's deletion and the Voucher in one transaction, and a failure leaves the journal row, so the cash becomes an Interrupted Payment owed without the bonus. `get_change_and_voucher_totals()` adds `credit_sold` and `credit_bonus` (Dashboard `/accounting`, Reports). A cash refund of an Interrupted Payment can't exceed the cash kept (`payment_recovery.cash_refund_allowed`); the rest goes back as a Voucher. Every Voucher screen also shows a `mailto:` QR that opens an email holding the code, for the customer to send themselves; its recipient is the placeholder `your.email@here` (`EMAIL_PLACEHOLDER`), which they replace, since the iPhone camera opens a recipient-less `mailto:` as a contact card. `tests/test_print_credit.py`.

### Power loss mid-payment (issue #156)

A payment is journaled in `pending_payments` (`managers/payment_journal.py`) from its first coin until its outcome is recorded: every coin or bill, the `payment_ref` at commit (before Vouchers are taken off), and each change coin the hopper sensor sees (`ChangeDispenser.dispense_change(on_coin=...)`, written from the dispense thread on its own connection). `print_refund.py`'s outcome functions delete the row once the transaction leaves `paid`; Carried Credit keeps it; its Voucher deletes it in the same transaction as the `cancelled_partial_payment` row. Settlement writes the `paid` row and the inventory change in one transaction (`log_transaction`/`adjust_cash_inventory` take `commit=False`), because recovery reads a `paid` row as "cash and change counted". At startup, before the window, `main()` stops the hopper motors and runs `startup_recovery()` (`managers/payment_recovery.py`): each leftover row becomes an `interrupted` transaction and an `interrupted_payments` row (what's owed), one transaction per row, worked out from the DB (no stage column), so rerunning it changes nothing. It never issues a Voucher: an operator settles it in Kiosk Admin ("Owed payments": Issue voucher, shown on the voucher screen as `INTERRUPTED`, or Refunded in cash) or on `/kiosk` (cash only). Idle shows a neutral restart notice for 15 minutes after an unclean exit (`kiosk_clean_exit` setting, set last in `cleanup()`). See ADR 0011; `tests/test_power_loss_recovery.py` cuts the power at each point.

A cut mid-print owes only the sheets that didn't come out (issue #182). `PrinterThread` gets a `PrintProgress` (`managers/print_progress.py`, built by `PrinterManager.print_items(items, payment_ref)`): just before the first job it saves the print plan (every sheet in output order with its price) and the printer's own lifetime page count (`managers/printer_counter.py`: `TotalImpressions` from `/DevMgmt/ProductUsageDyn.xml` on the `ipp-usb` address; None in SIM_MODE or when it doesn't answer), then the sheets out on each status check. Startup recovery owes by the last saved progress and leaves the row `count_pending`; `check_printer_counts()` (Kiosk Admin, `/kiosk`) reads the printer's count, and `apply_printer_count_before_print()` settles every waiting row before the next job's sheets add to the count; settling also takes the sheets printed (less those of files that finished, plus one half-printed sheet when the job was cut short) off `paper_count`. `printed_summary()` tells the operator which pages came out. The same count drives the thank-you screen's running "4 of 10 pages done" (`PrinterThread.sheets_done` → `PrinterManager.sheets_done` → `ThankYouModel.progress_line()`, issue #186; a count, not page numbers, since sheets come out last page first); no count, no line. CUPS resends a cut-off job from page 1 after a restart, so `deploy/systemd/ssp-cancel-stale-print-jobs.service` (`scripts/install_print_cleanup_service.sh`, issue #181) runs `cancel -a` at boot, after CUPS and before `ipp-usb`. `tests/test_print_progress.py`.

## Workflow

`main` is protected — PRs require one review before merge. Branch as `feature/<module>`. Hardware-dependent PRs (GPIO, printer, SMS) need a confirmed run on actual kiosk hardware before merge, since `make run-sim`/CI only exercise the simulated paths.

Commit trailers: a `Co-Authored-By:` line is fine. Never add a `Claude-Session:` trailer or any other link to a chat or session. Those links are private and mean nothing to reviewers.

## Agent skills

### Issue tracker

Issues live as GitHub issues in ku-ro-wa/SSP-Plus, via the gh CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary (needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: root CONTEXT.md + docs/adr/. See `docs/agents/domain.md`.
