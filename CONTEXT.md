# SSP-Plus / AIO SPARK

The self-service printing kiosk and the backend services around it. The glossary is
grouped by area: **intake** (how a document gets from a user's phone or inbox onto the
kiosk and into the print path) and the **Admin Dashboard** (the separate web-based
reporting/back-office surface, see `docs/adr/0002-admin-dashboard-auth-and-remote-access-architecture.md`).

## Language

### Intake

**Intake**:
The pipeline that accepts a document from outside the kiosk, validates it, and makes it
redeemable at the touchscreen. Every non-USB way of getting a document in (Wi-Fi upload,
email submission, and later scanning) is an intake path.
_Avoid_: ingestion, import.

**Workflow**:
One user-facing journey end to end — e.g. the *Wi-Fi workflow* is "connect, upload, get a
code, type it at the kiosk, pay, collect the printout". A workflow spans both the intake
pipeline and the shared kiosk print path.
_Avoid_: flow (reserve "flow" for informal use), user story.

**Source**:
Which intake path a document arrived through: `usb`, `wifi`, `email`, or `scanner`. Stored
on the session and carried through the kiosk screens for reporting; it does not change how
the document prints. This is also the grouping key behind the Admin Dashboard's per-service
revenue view (see **Photocopy** for the `scanner` case).
_Avoid_: channel, method, origin, modality.

**Session**:
A record that ties one batch of already-validated, on-disk files to a single pickup code,
with an expiry and a failed-attempt count. Created by the Session Manager, reusable without
limit until it expires — the pickup window is 12 hours from creation, after which a scheduled
sweep deletes its files and its row. One session can carry several files.
_Avoid_: job, ticket, upload, transfer.

**OTP**:
The 6-digit code that identifies a session to the person collecting the printout.
Shown once at creation (on the upload success page, or emailed back), never recoverable from
storage. The salted hash is what's persisted. Despite the name it isn't single-use: it opens
its session as many times as needed, typed or read as a QR, until the session expires.
_Avoid_: PIN, passcode, token (a "token" here is the raw session id, not the OTP).

**Pickup code**:
User-facing name for the OTP in messages and on-screen copy. Same thing as the OTP.
_Avoid_: collection code, claim code.

**Typed code lockout**:
The five minutes in which the Wi-Fi and Email screens refuse *typed* pickup codes, after five
consecutive wrong ones (#104). Both screens share one counter (`settings`:
`pickup_code_failed_attempts`, `pickup_code_locked_until`), so the deadline follows the kiosk,
not the screen; a correct code clears it, and **QR reads** ignore it (they lock the individual
**Session** instead). While it runs the keypad is disabled and counts down.
_Avoid_: PIN lockout (that is Kiosk Admin's), rate limit (that is the **Portal**'s per-phone
window on `/redeem`, which has no screen to lock).

**QR payload**:
The string encoded in a QR image handed to the user. Two kinds: a *Session payload*
(`session_id:otp`, redeemable the same way a typed OTP is) and a *Voucher payload* (a
type-tagged **Voucher code**, only Applied at payment). The kiosk's **QR reader**
reads a Session payload on idle, the homepage and the Wi-Fi/Email code screens, and a Voucher
payload on the payment screen (Applied) and the voucher balance check (checked); other screens ignore it.
_Avoid_: QR token, QR code (say "QR image" for the picture, "QR payload" for its contents).

**QR reader**:
The kiosk's fixed 2D code reader that reads a **QR payload** off a customer's phone. Unrelated
to the flatbed document scanner behind the `scanner` **Source** and **Photocopy**. The act is
*reading* a QR payload, never "scanning", which belongs to the flatbed.
If the reader disappears, the kiosk keeps working with typed codes, logs the loss and recovery
to `error_log`, and keeps retrying; Kiosk Admin shows whether it is connected.
_Avoid_: scanner, barcode scanner, QR scanner, scanning (for this device).

**Redemption**:
The act at the kiosk of proving you hold a session — typing the OTP, or the **QR reader**
reading the QR payload — which flips the session to `verified` and copies its files into a private working
directory for the print path.
_Avoid_: claim, verification (verification is one step inside redemption), unlock.

**Portal**:
The FastAPI-served web page a user reaches from their own device to upload PDFs over the
kiosk's network. Reached by URL (QR image or sticker) over the kiosk's own **Hotspot**, or through
the sign-in window a device's OS opens when it joins (captive-portal detection, ADR 0008). There's
no splash page in front of it.
_Avoid_: upload site, web app, captive portal (the dropped RaspAP/Nodogsplash plan, not this page).

**Probe responder**:
The small plain-HTTP server (`webapp/captive.py`) that answers the OSes' "am I online?" checks on
the **Hotspot**. It redirects a device to the **Portal** until that device has opened it, then
answers "online". A device that has opened the Portal is _released_.
_Avoid_: captive portal, splash page, openNDS.

**Hotspot**:
The kiosk Pi's own open Wi-Fi network (hostapd + dnsmasq), set up from `.env` by
`scripts/setup_hotspot.py`. It reaches only the **Portal**: no internet, no other phones, no SSH
or dashboard.
_Avoid_: access point, AP, captive portal, RaspAP.

**Poll cycle**:
One pass of the email poller: fetch unseen inbox messages, process each (subject check, PDF
extract, session create, reply), and record the outcome so the same message is never
processed twice.
_Avoid_: sweep, tick, scan.

### Admin Dashboard

**Kiosk Admin**:
The PIN-gated `screens/admin` surface reached at the touchscreen, with full read/write
control over paper, coin, and CMYK state. A physical-possession threat model — unrelated to
the Admin Dashboard's login. Always say "Kiosk Admin" rather than bare "admin" when the web
dashboard is anywhere nearby in the conversation, since the dashboard also has a role called
`admin` (see **Dashboard role**) behind a separate login.
_Avoid_: admin (unqualified).

**Login session**:
The signed, cookie-based session created when a Dashboard user authenticates, with a sliding
inactivity timeout. Unrelated to **Session** above — the two are different concepts that
happen to share the English word "session"; only Login session belongs to the Admin
Dashboard.
_Avoid_: session (unqualified), auth session.

**Dashboard role**:
One of the Admin Dashboard's two account roles: `admin` (full read/write) and `operator`
(read-only). A network-login threat model, separate from Kiosk Admin despite the shared word.
Renamed on 2026-10-06 from `dev`/`admin` respectively. The old `admin` meant read-only, so read
older notes with care. See `docs/adr/0002-admin-dashboard-auth-and-remote-access-architecture.md`.
_Avoid_: admin (unqualified), dev (as a role name).

**Photocopy**:
An on-kiosk transaction whose Source is `scanner` and whose destination is the print path.
Not a separate intake path of its own. A scan's **Digital Copy** (download/email) is paid for
too, so a `scanner` row is a Photocopy (pages and copies set), a Digital Copy on its own
(`copies` = 0) or both (the print price plus the fee).
_Avoid_: copy job, scan job.

**Digital Copy**:
A scan delivered to the customer's own device (download or email) through an OTP session. It
costs a flat fee (`SCAN_DIGITAL_FEE`, default ₱5; the `scan_digital_fee` setting (Settings)
overrides it), paid before the session exists. If the session can't be created after
payment, the fee comes back as a Voucher.

**Partly printed**:
The status of a multi-file transaction where some files printed and some didn't (`partly_printed`).
The files that didn't print are refunded as one Voucher; only the printed files count as revenue
(read from `transaction_files`). See #119.

**Cancelled print**:
A paid print the customer stopped from the thank-you screen (`cancelled`, ADR 0013). The sheets
that didn't come out, by the printer's own page count, are refunded as one Voucher; the sheets
that did are revenue (`transactions.revenue`). Not a failure: no SMS, no error row.
_Avoid_: aborted, failed (for a customer cancel); `cancelled_partial_payment`, which is an
abandoned payment, not a print.

### Vouchers

**Voucher**:
Kiosk-issued store credit for money the kiosk took but couldn't give back: a **Shortfall**
(never the full change amount; whatever coins the hoppers can give are still given), or
**Carried Credit** from an abandoned payment. Also **Print credit** a customer bought.
_Avoid_: credit note, IOU, change ticket, balance.

**Print credit**:
A Voucher a customer buys on purpose ("Buy print credit" on the homepage): everything they
put in plus a bonus by amount (10% from ₱50, 15% from ₱100, 20% from ₱500). Never expires.
Bought with cash only, and not revenue until it is Applied. See ADR 0014.
_Avoid_: top-up, load, wallet, subscription.

**Carried Credit**:
Cash a customer put in for a payment they haven't completed, kept while they adjust their
job on print options and counted when payment reopens. Leaving for anywhere else, or timing
out, abandons the payment and the Carried Credit becomes a Voucher. Never refunded as cash.
_Avoid_: balance, partial payment, refund.

**Shortfall**:
The change owed on a transaction minus the change actually dispensed. Nonzero whether the
kiosk predicted it couldn't make change or a hopper failed mid-dispense; any nonzero
Shortfall becomes a Voucher.
_Avoid_: missing change, underpayment (that's the customer paying too little, the opposite).

**Interrupted Payment**:
A payment the kiosk lost power (or crashed) in the middle of, found in the payment journal
on the next start and recorded with what the customer is owed: everything they put in less
the coins that came out, or, if it had already settled, the price of the sheets the
printer didn't put out (by its own page count, issue #182; else the last count seen while
printing, else the unprinted files' cost). Never
paid out by itself: an operator issues a Voucher for it in Kiosk Admin, with the customer
present, or records a cash refund, which can't be more than the cash that stayed in the
kiosk (Vouchers that paid part of it go back as a Voucher, ADR 0014). See ADR 0011.
_Avoid_: lost payment, crashed transaction, pending refund.

**Voucher code**:
The identifier a customer holds to prove they own a Voucher, shown on-screen as typeable
text and as a QR image. Unrelated to the **OTP** / **Pickup code**, which identify a
**Session**.
_Avoid_: OTP, pickup code, voucher PIN.

**Apply** (a Voucher):
Using a Voucher code at payment so its value counts toward the transaction's cost.
_Avoid_: redeem, redemption (reserved for **Session** redemption), claim, cash in.
