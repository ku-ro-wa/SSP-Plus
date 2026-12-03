# Kiosk Pi Setup (from a blank card)

This guide builds the kiosk Pi from a blank microSD card. For laptop development, see
`docs/SETUP.md`. Several steps below point to sections of `SETUP.md` rather than repeating them.

The kiosk's first card died on 2026-10-14 (cracked and discoloured, cause unknown). This guide
was written while rebuilding on a new card, so the next rebuild needs only the repo.

## Status (2026-10-15)

| Step | Status |
|------|--------|
| 1–7, 9–12 | Done on the new card |
| 8. Printer (CUPS) and scanner | Printer done 2026-10-16: fixed driverless queue `HP_Smart_Tank` over `ipp-usb`. Scanner done 2026-10-20: sane-airscan over `ipp-usb`. Printer swapped to a Smart Tank 660-670 on 2026-10-20; both now use the model-independent `localhost:60000` addresses |
| 13. QR reader | **In progress**: reads over serial and `QR_READER_PORT` set, 2026-10-20. udev keyboard rule done 2026-11-24. Settings barcodes and the issue #38 checks not done |
| 14. Start at boot (systemd) | Kiosk app done 2026-11-10 (`scripts/install_kiosk_service.sh`; start, restart after a kill and reboot checked). Admin Dashboard service not done |
| 15. Tailscale | **Not done yet**: planned in ADR-0005, not set up |
| 16–17. Checks and backup image | Baseline image taken 2026-10-15, before steps 8 and 13–15. Hourly database backup timer written, not yet installed on the Pi |

Steps marked **not done yet** describe the plan and haven't been checked on the Pi. Whoever does
them should fix anything that turns out wrong and update this table.

---

## 1. Card

- **64 GB high-endurance microSD**: SanDisk High/MAX Endurance, Samsung PRO Endurance or Kingston
  High Endurance. The kiosk writes logs and SQLite all day, which wears out normal cards. A
  Raspberry Pi-branded card or an A2-rated Samsung EVO/PRO Plus or SanDisk Extreme also works.
- Buy from the brand's official store. Marketplace fakes report the wrong capacity and corrupt
  data once they fill up.
- Test the card before flashing it (on a Mac):

  ```bash
  brew install f3
  f3write /Volumes/<card> && f3read /Volumes/<card>   # any errors = fake or bad card
  ```

A USB SSD would last longer and is set up the same way, but it uses a USB port and needs a solid
power supply. Not done yet.

## 2. Flash Raspberry Pi OS

In Raspberry Pi Imager (`brew install --cask raspberry-pi-imager`):

- **OS:** Raspberry Pi OS (64-bit), the **desktop** version, not Lite. The kiosk GUI needs a
  desktop session. The kiosk was verified on Debian 13 "trixie" (see `SETUP.md`, "Verified on the
  kiosk Pi").
- **Edit Settings:**
  - Hostname `aio-spark-kiosk`. `scripts/generate_tls_cert.py` puts `aio-spark-kiosk.local` in
    the portal's certificate.
  - Username and password: record them where the team keeps credentials, never in the repo.
  - Timezone `Asia/Manila`, so transaction timestamps are right.
  - Services: enable SSH.
  - Wi-Fi is optional. The hotspot (step 10) takes `wlan0` away, so set the kiosk up over
    Ethernet.

Leave Raspberry Pi Connect off. ADR-0005 makes Tailscale the only remote way in. If Connect is
ever turned on as a stopgap, sign in with the project account and remove it afterwards
(`rpi-connect signout`, then `sudo apt remove rpi-connect`, then delete the device at
connect.raspberrypi.com). Remove it before taking a backup image, or every card restored from the
image comes up signed in.

## 3. First boot

Connect Ethernet, boot, then:

```bash
ssh <user>@aio-spark-kiosk.local
cat /proc/device-tree/model   # record the Pi model: it matters for pigpio (step 5)
pgrep -a apt                  # wait until this prints nothing; don't kill apt
sudo apt update && sudo apt full-upgrade -y
```

### SSH: keys only (#163)

SSH is the only way in until Tailscale (step 15), so lock it to keys once step 3's packages are in.

1. From each laptop that needs access, copy its key (`ssh-keygen -t ed25519` first if it has none).
   This works while password login is still on. Once step 2 is done, add a new person's public key
   by hand instead (see "SSH access" in `CHEATSHEET.md`); never share a private key:

   ```bash
   ssh-copy-id <user>@aio-spark-kiosk.local
   ssh -o PasswordAuthentication=no <user>@aio-spark-kiosk.local true   # must log in without the Pi's password
   ```

2. On the kiosk, `sudo nano /etc/ssh/sshd_config.d/10-hardening.conf`:

   ```
   PasswordAuthentication no
   KbdInteractiveAuthentication no
   PermitRootLogin no
   ```

   Raspberry Pi OS also ships `50-cloud-init.conf` with `PasswordAuthentication yes`. sshd uses the
   first value it reads, so the `10-` file wins, but set that line to `no` as well so a rename can't
   turn passwords back on.

3. `sudo sshd -t && sudo systemctl reload ssh`. Keep your current session open, and log in from a
   second terminal with the key **before** closing it.
4. Check the effective settings (needs sudo): `sudo sshd -T | grep -Ei "^(passwordauthentication|kbdinteractiveauthentication|permitrootlogin)"` prints `no` three times.
   A password login (`ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password ...`)
   and `ssh root@...` both answer `Permission denied (publickey)`.
5. The hotspot firewall (step 10) drops everything but DHCP, DNS and the portal's ports on
   `wlan0`. From a device on the hotspot, `nc -vz -w 3 10.3.141.1 22` and `... 8100` time out while
   `... 8000` connects.

To reach the Admin Dashboard from a laptop, open the tunnel from step 7 (`ssh -L 8100:127.0.0.1:8100 <user>@aio-spark-kiosk.local`, then `http://127.0.0.1:8100/login`). The dashboard's session lasts `ADMIN_DASHBOARD_SESSION_HOURS=2` of inactivity on the kiosk. Give only people who must edit the `admin` role and everyone else `operator`. The CLI can create accounts and reset passwords but not delete them: remove one with `sqlite3 SSP/database/ssp_database.db "delete from users where username='<name>'"`.

## 4. Clone the repo

```bash
sudo apt install -y git
git clone <repo-url> ~/SSP-Plus
cd ~/SSP-Plus
```

Clone it; don't copy it. A copy without `.git` can't `git pull`. If the repo is private, use a
read-only deploy key for the kiosk (`ssh-keygen -t ed25519`, add the public key under GitHub repo
→ Settings → Deploy keys), not a personal login.

## 5. System packages and groups

```bash
sudo apt install -y cups libcups2-dev poppler-utils python3-venv python3-dev
sudo apt install -y sane-utils sane-airscan
sudo apt install -y pigpio
sudo systemctl enable --now cups pigpiod
sudo usermod -aG lpadmin,dialout <user>
```

Log out and back in for the groups to apply. `lpadmin` lets you manage printers; `dialout` lets
the app open serial ports (QR reader, GSM modem). `sane-utils` and `sane-airscan` are for the
scanner (step 8).

pigpio doesn't support the Pi 5. If the `pigpio` package isn't available, build it from source
(github.com/joan2937/pigpio).

## 6. Python environment

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`make` uses `.venv` on its own. Check that `opencv-python-headless` was installed, not
`opencv-python` (see `SETUP.md` → Troubleshooting). If the PyQt5 install fails or tries to build
from source, use the system package: `sudo apt install python3-pyqt5`, then recreate the venv with
`python3 -m venv --system-site-packages .venv`.

## 7. `.env`

```bash
cp .env.example .env   # at the repo root, never in SSP/
```

Set at least the following. Restore the values from the team's credential store, not from memory:

| Key | Kiosk value |
|-----|-------------|
| `SIM_MODE` | `false` |
| `PRINTER_NAME` | from step 8 |
| `ADMIN_PIN` | not `1234` |
| `ADMIN_DASHBOARD_SECRET_KEY` | a long random string (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`) |
| `API_DOCS_ENABLED` | `false` |
| `PHONE_NUMBER` | the operator's number for SMS alerts |
| `EMAIL_USER` / `EMAIL_PASSWORD` | the dedicated Gmail account and its App Password |
| `KIOSK_ID`, `WIFI_HOTSPOT_*`, `PORTAL_HOSTNAME` | see step 10 |
| `QR_READER_PORT` | from step 13 |
| `COIN_PIN`, `BILL_PIN`, `*_INHIBIT_PIN` | the defaults unless the wiring changed |
| `SCANNER_DEVICE` | from step 8 |

#### Admin Dashboard secret key

`ADMIN_DASHBOARD_SECRET_KEY` signs the dashboard's login cookie. The value in `.env.example` is public. Left unset or at that default, anyone who knows it can forge an `admin` cookie and get full write access with no password and no login-log row. So with `SIM_MODE=false` the dashboard refuses to start until a real key is set (issue #103). The kiosk app and the Wi-Fi portal are not affected, and `SIM_MODE=true` keeps working with the default.

**Who:** whoever sets up the kiosk's `.env`. **When:** once per kiosk, before the first dashboard start. **Where it is kept:** the kiosk's `.env` and the team's credential store. Never in git, chat or screenshots.

1. Generate a key, on the kiosk or any machine with Python 3:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

2. Put it in the kiosk's `.env` (repo root), on one line with no quotes or spaces:

   ```
   ADMIN_DASHBOARD_SECRET_KEY=<the generated value>
   ```

3. Save a copy in the team's credential store under that kiosk's name. Each kiosk gets its own key.
4. If you can't reach the kiosk yet, keep the key in your own `.env` (the same variable) and copy it over later, see "Getting the key onto the kiosk" below.
5. Start the dashboard (`make run-admin-dashboard`, or install the boot service with `scripts/install_dashboard_service.sh`, see `SETUP.md`). It should log a normal Uvicorn start-up on `127.0.0.1:8100`. It listens on loopback only: from a laptop, open it through an SSH tunnel (`ssh -L 8100:127.0.0.1:8100 <user>@<kiosk-host>`, then `http://127.0.0.1:8100/login`).

**Getting the key onto the kiosk.** `.env` is gitignored, so `git pull` never delivers it. Copy it by hand, over SSH from the machine whose `.env` holds the key (replace `<user>@<kiosk>`; the repo is assumed at `~/SSP-Plus`). This doesn't print the key:

```bash
KEY=$(grep '^ADMIN_DASHBOARD_SECRET_KEY=' .env | cut -d= -f2-)
ssh <user>@<kiosk> "cd ~/SSP-Plus && \
  sed -i '/^ADMIN_DASHBOARD_SECRET_KEY=/d' .env && \
  echo 'ADMIN_DASHBOARD_SECRET_KEY=$KEY' >> .env && \
  grep -c '^ADMIN_DASHBOARD_SECRET_KEY=' .env"   # prints 1
```

Or, at the kiosk, `nano ~/SSP-Plus/.env` and paste the line. Check without showing the key:

```bash
grep -q '^ADMIN_DASHBOARD_SECRET_KEY=.\+' ~/SSP-Plus/.env && ! grep -q 'dev-insecure' ~/SSP-Plus/.env && echo ok
```

The kiosk app doesn't need a restart for this; it is a separate process from the dashboard.

If the dashboard is already running, restart it after changing the key. Everyone signed in is logged out, which is expected.

**If it exits with `Admin Dashboard not started: ADMIN_DASHBOARD_SECRET_KEY is unset or still the development default`:**

| Cause | Fix |
|-------|-----|
| Line missing, blank, or commented out in `.env` | Add it as in step 2 |
| Still `dev-insecure-secret-change-me` | Replace it with a generated key |
| `.env` edited in `SSP/` or elsewhere | It must be at the repo root, see step 7 |
| Service keeps restarting | `journalctl -u ssp-admin-dashboard -n 20` shows the same message |

Changing or losing the key never touches accounts or data. It only signs people out. Rotate it the same way if it may have leaked.

The backup image (step 17) contains `.env`, so keep images private.

## 8. Printer (CUPS) and scanner

The printer is an HP Smart Tank on USB (a 580/590 until 2026-10-20, now a 660-670). `ipp-usb`
(running by default) exposes whichever printer is plugged in as an IPP printer at
`localhost:60000`, and the app prints to it driverless. Both the print queue and the scanner point
at that address rather than at the model or serial number, so a printer swap needs no `.env` change.

Don't use the queue that appears on its own (named after the model, e.g.
`HP_Smart_Tank_580_590_series_5E0E1D_USB`, device `implicitclass://…`). cups-browsed creates it, and it only works while cups-browsed is running to
hand it the printer's address. When that fails, CUPS **disables** the queue (`lpstat -p` says
`disabled`, `Alerts: paused`) and keeps it disabled across reboots, so nothing prints, paper or not.
Make a fixed queue instead:

```bash
lpstat -p                                                  # find the auto-made queue's name, if any
sudo lpadmin -x <that queue name>                          # if cups-browsed made one
sudo systemctl disable --now cups-browsed                  # so it never comes back
sudo lpadmin -p HP_Smart_Tank -E -v ipp://localhost:60000/ipp/print -m everywhere
lpstat -l -p HP_Smart_Tank        # enabled, no Alerts line (or "Alerts: none")
lp -d HP_Smart_Tank /etc/hostname # should print a page
```

If `lpadmin` can't reach `localhost:60000`, use the `ipp://…(USB)._ipp._tcp.local/` address that
`sudo lpinfo -v` lists, in quotes. Then set `PRINTER_NAME=HP_Smart_Tank` in `.env`.

If the queue ever ends up `disabled` again: `sudo cupsenable HP_Smart_Tank`, and clear stuck
jobs with `cancel -a HP_Smart_Tank`.

`HP_Smart_Tank` is only the queue's name, chosen when it was made. It says nothing about which
printer is attached.

**Cancel leftover jobs at boot (#181).** After a power cut CUPS sends an unfinished job again
from page 1 once the printer is back, which would reprint a job the customer is being refunded
for. Install the boot service that cancels every job before the printer connects:

```bash
cd ~/SSP-Plus && scripts/install_print_cleanup_service.sh
```

After the next reboot, `journalctl -b -u ssp-cancel-stale-print-jobs` shows it ran (and lists any
job it cancelled). The app reads the printer's page count from
`http://localhost:60000/DevMgmt/ProductUsageDyn.xml` (#182); `curl` it to check the printer answers.

### Scanner

The printer's flatbed scanner goes through the same `ipp-usb` connection. The app runs
`scanimage` (from `sane-utils`, step 5) with the `sane-airscan` driver, so there's no HP driver to
install. List the scanner:

```bash
scanimage -L
```

It shows up twice, once per SANE driver:

```
device `escl:http://localhost:60000' is a HP Smart Tank 660-670 series [1074DB] (USB) platen scanner
device `airscan:e0:HP Smart Tank 660-670 series [1074DB] (USB)' is a eSCL HP Smart Tank 660-670 series [1074DB] (USB) ip=127.0.0.1, ::1
```

Use the `escl:` address. It's the same `ipp-usb` port the print queue uses, with no model name in
it, so it keeps working after a printer swap:

```env
SCANNER_DEVICE=escl:http://localhost:60000
```

The app checks that this exact name is in `scanimage -L`'s output before it scans. The `airscan:`
name works too (copy it whole, in quotes, into `.env`), but it contains the model and an ID, so it
has to be updated whenever the printer changes. The kiosk used it with the 580/590 until
2026-10-20. Try it if the `escl:` driver misbehaves.
`SCANNER_DPI` (200) and `SCANNER_TIMEOUT` (60 s) can stay at their defaults.

Check it with a real page on the glass. This is the same scan the app runs, so the time it prints
is what a customer waits per page (about 20 s with `escl:` on the 660-670, 2026-10-20; the 580/590 took about 17 s with
`airscan:`):

```bash
time scanimage -d 'escl:http://localhost:60000' \
    --format=png --mode=Color --resolution 200 -p > ~/scan-test.png
```

To look at the result from a laptop: `scp <user>@aio-spark-kiosk.local:~/scan-test.png .`

### Finding the actual printer and scanner

To see which printer is really attached (after a swap, or when printing or scanning stops):

```bash
lsusb | grep -i hp           # what's plugged in, e.g. "HP, Inc Smart Tank 660-670 series"
lpstat -v                    # where the queue sends jobs (device-uri), should be ipp://localhost:60000/ipp/print
sudo lpinfo -v               # every device CUPS can see now, with model and serial
lpoptions -p HP_Smart_Tank | tr ' ' '\n' | grep -i -E 'make|model|uri'
scanimage -L                 # scanner names, including the model
```

In `lpoptions`, `device-uri` is the printer the queue sends to. `printer-uri-supported` is just
the queue's own address (`ipp://localhost/printers/HP_Smart_Tank`) and says nothing about the
hardware.

If `lpstat -v` shows anything other than `ipp://localhost:60000/ipp/print` (for example a
`usb://…?serial=…` URI left over from an older printer), make the queue again with the `lpadmin`
commands above. Its name stays `HP_Smart_Tank`, so `.env` needs no change.

If more than one IPP-over-USB printer is ever plugged in, `ipp-usb` gives the second one
`localhost:60001`, and which one gets which port depends on which it finds first. The kiosk has
only one, so this doesn't come up.

## 9. Display

In `sudo raspi-config`:

- System Options → Boot / Auto Login → **Desktop Autologin**
- Display Options → **Screen Blanking: off**

`UI_SCALE` in `.env` is blank (auto) for the 1920×1080 panel. Not covered yet: screen rotation and
hiding the cursor.

The app always draws through X11 (Xwayland under labwc) and ships its own font, so a launch from
the desktop, from systemd and over SSH (`DISPLAY=:0 make run`) look the same. Each prints a
`Render:` line at startup; on this panel it should read `platform=xcb screen=1920x1080 scale=1.35
... font=Inter 18px`.

## 10. Hotspot

Over Ethernet, once no apt job is running:

```bash
sudo python3 scripts/setup_hotspot.py --dry-run
sudo python3 scripts/setup_hotspot.py
```

Details and gotchas: `SETUP.md` → "Kiosk hotspot". On a fresh OS there's no RaspAP to clean up.

## 11. Portal TLS certificate

```bash
.venv/bin/python scripts/generate_tls_cert.py   # writes certs/cert.pem + certs/key.pem
```

## 12. First run by hand

```bash
make test   # dependencies work on the Pi
make run    # creates SSP/database/ssp_database.db on first start
```

Then:

- **Coin Inventory:** a new database starts at 0 coins, so the kiosk dispenses no change and issues
  a Voucher for all of it. In Kiosk Admin → Coin Inventory, set ₱1/₱5 to what the hoppers
  actually hold (`SETUP.md` → "Coin hoppers").
- **Admin Dashboard account:**

  ```bash
  PYTHONPATH=SSP .venv/bin/python -m admin_dashboard.cli create-account --username <name> --password <pw> --role admin
  ```

## 13. QR reader — in progress

Done on 2026-10-20: the reader shows up as `ttyACM0`, scans come through as text, and `.env` points
at its by-id path:

```bash
ls -l /dev/serial/by-id/
# usb-NetChip_USB_Serial_Gadget_20080411-if00 -> ../../ttyACM0
cat /dev/ttyACM0             # scan a code: its text prints. Ctrl+C before starting the app
```

```
QR_READER_PORT=/dev/serial/by-id/usb-NetChip_USB_Serial_Gadget_20080411-if00
```

Use the by-id path, not `/dev/ttyACM0`, because the `ttyACM` number can change with USB order at
boot. The serial `20080411` is the chip's generic default, so two of these readers on one Pi would
get the same by-id name. In that case, use `/dev/serial/by-path/` instead. The user running the app
must be in `dialout` (step 5). If nothing new appears under `/dev/tty*` when the reader is
plugged in, it's in keyboard mode. Scan the manual's USB COM settings barcode to switch it back.

Done on 2026-11-24: `/etc/udev/rules.d/99-usb-keyboards.rules` from `SETUP.md` → "QR reader
(kiosk)" step 1, which ignores the reader in keyboard mode (`0525:a4ac`) and, since 2026-11-24,
any input device (keyboard, mouse) on the customer port. The Pi's USB-A sockets (two pairs side by side, A/B one pair, C/D the other):

| Socket | Path | Connected to | Keyboard/mouse |
|---|---|---|---|
| A (pair 1, top) | `1-1.3` | Customer-facing USB port | Ignored |
| B (pair 1, bottom) | `1-1.4` | Touchscreen | Works |
| C (pair 2, top) | `1-1.1` | QR reader | Works (the reader itself is ignored by ID) |
| D (pair 2, bottom) | `1-1.2` | Printer | Works |

All four are in use, so for a keyboard on site, open the enclosure and swap it in for the
printer, the reader or the touchscreen. If the cables are moved between sockets, update the
`KERNELS=="1-1.3"` in the rule.

Still to do: the settings barcodes and the miniterm check from `SETUP.md` → "QR reader (kiosk)". Then finish issue #38: a phone's
Wi-Fi and email Session QRs open the right flow, and unplugging and replugging the reader shows
in Kiosk Admin without a restart.

## 14. Start at boot (systemd)

The app starts when the desktop logs in (Desktop Autologin, step 9) and comes back 5 s after it
crashes, is killed or its window is closed. Before 2026-11-10 nothing did this: the app was
started by hand with `make run` in a desktop terminal, so a crash left the kiosk dead (and,
before 209976e, the coin acceptor taking coins nobody credited).

### Kiosk app (user service) — done 2026-11-10

It needs the desktop session, so it's a user service that the desktop starts. With the app
stopped (Ctrl+C in its terminal):

```bash
cd ~/SSP-Plus && scripts/install_kiosk_service.sh
```

It checks labwc is running, writes `~/.config/systemd/user/ssp-kiosk.service`, creates
`~/.config/labwc/autostart` from `/etc/xdg/labwc/autostart` if it's missing, adds one line to it
that starts the service, and starts the service. Raspberry Pi OS runs labwc with `-m` (merge), so
both autostart files run: the system one starts the desktop and taskbar, the user one the app. Safe to re-run; `--uninstall` undoes it.

What the unit does (see the script for the file):

- `DISPLAY=:0`: the app draws through Xwayland on the panel.
- `Restart=always`, `RestartSec=5`: also covers pigpiod or Xwayland not being up yet at login.
- `RestartPreventExitStatus=3`: exit 3 means another copy holds the lock
  (`managers/instance_lock.py`), so the service leaves a copy started by hand alone.
- `TimeoutStopSec=30`: a stop sends SIGTERM, which runs `cleanup()` (acceptors off, hoppers
  stopped).

Test:

1. The app is on the panel. `cat /tmp/ssp-kiosk.lock` shows its pid.
2. `pkill -f SSP/main_app.py`: back within about 10 s, with a new pid in the lock file.
3. `sudo reboot`: it comes up on its own after login.

Logs: `tail -f ~/SSP-Plus/SSP/logs/app.log` (timestamped; native crashes in
`SSP/logs/crash.log`), or `journalctl --user -u ssp-kiosk -f`.

> **To stop the app:** `systemctl --user stop ssp-kiosk`. It works over SSH, cleans up
> (acceptors off) and keeps the app stopped until `systemctl --user start ssp-kiosk` or a
> reboot. `make run` while the service holds the panel is refused with this same command.

**Only one copy runs at a time.** Two copies fight over port 8000, the QR reader's serial port,
the GPIO pins (coin acceptor and hoppers) and the database, so a second launch refuses to start
and names the running one: `The kiosk app is already running (pid N, started ..., launched by
systemd)`. To run it by hand (`make run`, e.g. to watch its output), stop the service first:

```bash
systemctl --user stop ssp-kiosk          # then make run; afterwards:
systemctl --user start ssp-kiosk
```

After `systemctl stop` the app stays stopped until it's started again or the Pi reboots;
`Restart=always` only applies to crashes, kills and a closed window. Alt+F4 on the panel
therefore brings the app straight back; use `systemctl --user stop ssp-kiosk` to reach the
desktop. The same applies to `make run-admin-dashboard` and the dashboard service (port 8100).

### No desktop behind the app — done 2026-11-24

When the app restarts (a crash: `RestartSec=5` plus startup, so ~8 s or more) the screen used to
show the desktop and taskbar, which a customer could tap. The desktop (`pcmanfm-pi`) and taskbar
(`wf-panel-pi`) are turned off, so a restart shows a black screen with nothing to tap. Both are
started by the **system** autostart (labwc runs with `-m`, so editing only the user file isn't
enough), owned by the `rpd-wayland-core` package:

```bash
sudo cp /etc/xdg/labwc/autostart /etc/xdg/labwc/autostart.bak
sudo sed -i -e 's|^/usr/bin/lwrespawn /usr/bin/pcmanfm-pi|#&|' -e 's|^/usr/bin/lwrespawn /usr/bin/wf-panel-pi|#&|' /etc/xdg/labwc/autostart
```

Comment out the same two lines in `~/.config/labwc/autostart` (it's a file; edit it with `nano`).
Keep `kanshi` (the panel's resolution) and `lxsession-xdg-autostart`. Nothing in labwc's own
config needs changing: the system `rc.xml` already unbinds a left click (a touch tap) on the empty
background, and its root menu holds only "Desktop Preferences...".

**`pcmanfm-pi` was also the USB automounter.** The app doesn't mount drives: it looks for one
already mounted under `/media/` and unmounts it with `udisksctl` after reading. Without
`pcmanfm-pi`, `udiskie` does the mounting, the same way (udisks2, as `group-c`, under
`/media/group-c/<label>`):

```bash
sudo apt install udiskie
echo '/usr/bin/udiskie --automount --no-notify --no-tray --no-file-manager &  # USB automount (pcmanfm-pi is off)' >> ~/.config/labwc/autostart
```

Run that `echo` once: each run adds another line, and another copy of udiskie. It must start from
the desktop session (the autostart), not over SSH, where mounting asks for a password.

It mounts only the filesystems customers' drives use. Without this, a card with a Linux
partition (a Raspberry Pi OS card, say) mounts twice, the app refuses it as two drives, and
scanning the Linux partition freezes the app and lists whatever PDFs that system holds.
`~/.config/udiskie/config.yml`:

```yaml
device_config:
- id_type: vfat
  automount: true
- id_type: exfat
  automount: true
- id_type: ntfs
  automount: true
- id_type: ext4
  ignore: true
- automount: false      # anything else: not mounted
```

Test after `sudo reboot`:

1. `pgrep -af "wf-panel|pcmanfm|lwrespawn"` prints nothing, and `pgrep -c udiskie` prints `1`.
2. `systemctl --user stop ssp-kiosk`: a black screen, and tapping or long-pressing anywhere
   (top edge included) does nothing. `systemctl --user start ssp-kiosk` brings the app back.
3. A USB drive opens in the app as before, and the app says it's safe to remove.
4. With the app stopped, a card with a FAT and an ext4 partition:
   `lsblk -o NAME,FSTYPE,MOUNTPOINTS /dev/sda` shows only the FAT one mounted.

With the app stopped there's no desktop to work from: use SSH, or a keyboard on an internal
socket (step 13) and Ctrl+Alt+F2. Recheck test 1 after an `apt upgrade`, in case a new
`rpd-wayland-core` restores the system file. To undo, copy the `.bak` back and reboot.

### Admin Dashboard (system service) — not done yet

ADR-0005 runs it as its own service, independent of the kiosk GUI. Create
`/etc/systemd/system/ssp-admin-dashboard.service` (replace each `<user>`):

```ini
[Unit]
Description=SSP Admin Dashboard
After=network-online.target

[Service]
User=<user>
WorkingDirectory=/home/<user>/SSP-Plus
Environment=PYTHONPATH=SSP
ExecStart=/home/<user>/SSP-Plus/.venv/bin/python -X utf8 -m admin_dashboard.main
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now ssp-admin-dashboard
journalctl -u ssp-admin-dashboard -f
```

### Undo

```bash
scripts/install_kiosk_service.sh --uninstall
sudo systemctl disable --now ssp-admin-dashboard
```

## 15. Tailscale — not done yet

Design: ADR-0005. Accounts: `SETUP.md` → "External accounts". In short:

1. Use the tailnet owned by the project account, never a personal one.
2. Install Tailscale and join with the tags ADR-0005 asks for (the tags must exist in the tailnet
   policy first):

   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up --advertise-tags=tag:kiosk,tag:site-<KIOSK_ID>
   sudo tailscale serve --bg 8100
   ```

3. The dashboard is then at `https://aio-spark-kiosk.<tailnet>.ts.net/`.

On a rebuild, remove the old device from the tailnet first. The dashboard already listens on
`127.0.0.1:8100` only (#45), which is what Serve forwards to; once Serve is up, set
`ADMIN_DASHBOARD_SECURE_COOKIE=true` in `.env` and restart the dashboard. Until then, use the SSH
tunnel from step 7.

## 16. Final checks

- **Dashboard key:** `.env` on the kiosk has its own `ADMIN_DASHBOARD_SECRET_KEY` (not the dev default); see "Admin Dashboard secret key" in step 7. A key set only on a laptop does nothing for the kiosk.
- **SSH:** key-only, and 22 and 8100 refused from the hotspot ("SSH: keys only" in step 3). `ss -ltnp | grep 8100` shows `127.0.0.1:8100`.
- **Dashboard accounts:** `select username, role from users` lists only people who need access, with `admin` only for those who edit.
- **Keyboards and mice:** the udev rule from step 13 is in place: a keyboard or mouse on the customer port (socket A) does nothing.
  A restart shows a black screen, not the desktop, and `udiskie` mounts USB drives instead
  (step 14, "No desktop behind the app").
  On site, a keyboard goes in an internal socket. **Ctrl+Alt+F2** opens a text login that asks for
  `group-c`'s password (the maintenance path); **Ctrl+Alt+F7** goes back to the app, or to the desktop if
  the app isn't running. labwc's own shortcuts (Alt+F4, Alt+Tab, ...) are left as they are on purpose:
  only someone who has opened the enclosure can plug a keyboard in where they work.
- **Reboot test:** everything comes up without anyone touching it.
- **Power and heat**, after the kiosk has run for a while (ideally after a few prints):

  ```bash
  vcgencmd get_throttled   # 0x0 = fine; anything else = under-voltage or overheating since boot
  vcgencmd measure_temp    # under ~70°C under load
  ```

  The cause of the first card's failure is unknown. A non-zero `get_throttled` points at the power
  supply.

## 17. Backup image

Take an image once the kiosk works, and again after any big setup change. A dead card then costs
a restore, not a rebuild. Shut the Pi down and put the card in a reader on a Mac:

```bash
diskutil list                         # find the card: check its size and bootfs/Linux partitions
diskutil unmountDisk /dev/diskN
sudo dd if=/dev/rdiskN bs=4m status=progress | gzip > ~/ssp-kiosk-$(date +%F).img.gz
```

Restore:

```bash
gunzip -c ssp-kiosk-<date>.img.gz | sudo dd of=/dev/rdiskN bs=4m status=progress
```

**Check the disk number twice.** `dd` overwrites whatever disk it's given. Restore onto the same
card model or a larger one: another brand's "64 GB" may be a few MB smaller, and the restore then
fails near the end. Images contain `.env`, so store them privately, never in the repo or a shared
folder.

### Database backups (not done yet)

The card image only holds the database as it was the day it was taken. Between images, a timer
snapshots it every hour (`scripts/backup_db.sh`, SQLite's online backup, so it is safe while the
app is writing) and copies the snapshots off the kiosk. The card keeps the newest `BACKUP_KEEP`
(48, two days); the other machine keeps every one, since the copy never deletes there. A run whose
copy fails (network down) is caught up by the next one that succeeds. Without the off-kiosk copy a
dead card takes the snapshots with it, so do the remote steps too.

1. On the machine that will hold the copies, make the folder, e.g. `/srv/ssp-backups/kiosk1/`.
2. On the kiosk, as `group-c`, install rsync and sqlite3, make a key with no passphrase, then authorise it
   on that machine (reachable over Tailscale once step 15 is done):

   ```bash
   sudo apt install -y rsync sqlite3    # sqlite3: the restore check below
   ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
   ssh-copy-id user@host
   ssh -o BatchMode=yes user@host true     # must succeed without a prompt
   ```

3. In `.env` set `BACKUP_REMOTE=user@host:/srv/ssp-backups/kiosk1/` (and optionally `BACKUP_DIR`,
   `BACKUP_KEEP`; see `.env.example`). The script reads these from `.env` itself, so a run by
   hand (`scripts/backup_db.sh`) uses the same settings as the timer.
4. Install the timer. It runs one backup straight away:

   ```bash
   scripts/install_backup_timer.sh
   ```

5. Check: `journalctl -u ssp-db-backup` shows `Wrote ...` and `Copied to ...`, the file is on the
   other machine, and `systemctl list-timers ssp-db-backup.timer` shows the next run.

Restore, from the repo root:

```bash
systemctl --user stop ssp-kiosk
sudo systemctl stop ssp-db-backup.timer ssp-admin-dashboard   # the dashboard keeps the DB open
gunzip -c ssp_database-<stamp>.db.gz > /tmp/restore.db
sqlite3 /tmp/restore.db "PRAGMA integrity_check"             # must print: ok
rm -f SSP/database/ssp_database.db-wal SSP/database/ssp_database.db-shm
mv /tmp/restore.db SSP/database/ssp_database.db
sudo systemctl start ssp-admin-dashboard ssp-db-backup.timer
systemctl --user start ssp-kiosk
```

(Skip `ssp-admin-dashboard` if its service isn't installed.) Anything since the snapshot is lost,
up to an hour of transactions. The backup does not include `.env`; that still
comes from the card image. A failed backup shows only in `journalctl`, so look at it when you
visit. Uninstall with `scripts/install_backup_timer.sh --uninstall`.
