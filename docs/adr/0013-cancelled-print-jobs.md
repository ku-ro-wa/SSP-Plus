# Cancelled print jobs: detect them, and let the customer cancel

_Status: accepted (kiosk-tested 2026-12-04). Builds on ADR 0010 (multiple files per transaction) and ADR 0011 (power loss
recovery, whose print plan and page count this reuses). Kiosk checks 2026-12-03 below._

`PrinterThread.wait_for_print_completion()` counts a job as printed once its id has left
`lpstat -o` (no "now printing" alert, at least 15 s, then 5 s stable). CUPS drops cancelled
and aborted jobs from that list too, so they count as printed: a `completed` row, full
revenue, paper and ink taken off for every page, no `error_log` row, no SMS, no refund.

Separately, a customer who notices a mistake once printing has started (a long document sent
in B&W instead of colour) has no way to stop it. The paper keeps coming and they pay for all
of it.

We decided the kiosk asks CUPS how each job ended instead of assuming that a job gone from
the queue printed, and that the thank-you screen gets a **Cancel printing** button. A
cancelled job, by the customer or anyone else, is refunded by the sheets that didn't come
out, counted by the printer.

## What the kiosk showed (2026-12-03, HP Smart Tank over ipp-usb)

- **CUPS keeps finished jobs.** `cupsd.conf` sets no `PreserveJobHistory`, and the default
  keeps it: `ipptool -tv ipp://localhost/jobs/<id> get-job-attributes.test` answers for a
  finished job (`job-preserved = true`).
- **A normal finish** (job 245, 3 sheets): `job-state = completed`,
  `job-state-reasons = job-completed-successfully`, `job-media-sheets-completed = 3`. It
  reached `completed` a few seconds after the last sheet came out, not when the data was sent.
- **`cancel <id>` stops the paper.** Job 246 (5 sheets), cancelled with 3 out: no more sheets
  came out. CUPS reported `job-state = canceled`, `job-state-reasons = job-canceled-by-user`
  and `job-printer-state-message = Unable to cancel print job.`, which was wrong: the
  printer did stop.
- **CUPS' sheet count is wrong for a cancelled job.** Job 246 reported
  `job-media-sheets-completed = 5` and `job-impressions-completed = 5` with 3 sheets out:
  it counts what was sent, not what came out. The printer's own count
  (`managers/printer_counter.py`, `TotalImpressions`, ADR 0011) counts finished sheets.
- **The printer finishes the sheet it has started, then may feed a blank one.** Job 248,
  cancelled with page 1 out: the printer's count went 1437 → 1438 → 1439 (page 2 printed
  after the cancel), then a third sheet came out blank and the count stayed at 1439. It
  stopped moving within a few reads. Job 246 fed no blank sheet, so it may depend on whether
  a sheet was already being pulled in.
- **Cancelling a failed job keeps it from printing later.** A job failed with the tray out was
  cancelled by the app (`_cancel_cups_job`); nothing printed once paper went back in.
- **The printer's control panel is behind the kiosk's enclosure.** Neither customers nor staff
  can cancel at the printer without opening the kiosk, so every cancel goes through CUPS.

## Decisions

- **Confirm each job printed once it has left the queue** (`PrinterThread._confirm_printed`):
  - **The printer's count decides when it can be read.** The job printed if every sheet of
    the plan up to the end of its file is out (`PrintProgress.sheets_through`), re-read for
    up to 15 s while the count catches up; otherwise it didn't, whatever CUPS says. A job
    cancelled after its last sheet has printed, and the customer has every page.
  - **CUPS' job state decides when the count can't be read** (SIM_MODE, ipp-usb not
    answering): `cups_job_state(job_id)` in `managers/printer_ipp.py`. `completed` with
    `job-completed-successfully` or `-with-warnings` printed; `canceled`, `aborted` or
    `completed` with other reasons didn't.
  - **Neither known** (no ipptool, CUPS not answering, the job not found): printed, as before
    this ADR, with one line in `app.log`.

  A job that didn't print and that the thread didn't cancel itself is a failure with an
  `error_log` row and an SMS, like a jam; the customer cancel (below) is reported apart.
  CUPS' `job-media-sheets-completed` is never used.
- **Customer cancel.** While a job is printing, the thank-you screen shows **Cancel
  printing** (`ThankYouController`, `PrinterManager.cancel_print()`,
  `PrinterThread.request_cancel()`). It asks first ("Pages already printed won't be refunded. One more page may
  still print, and a blank sheet may come out. You'll get a voucher for the pages that
  don't print."), then the thread:
  1. runs `cancel <id>` on the job printing now and sends no further files;
  2. waits until the printer's count has been unchanged for about 10 s, at most 60 s (the
     sheet already started still prints, job 248);
  3. emits `print_cancelled(sheets_printed)` (-1 when the count can't be read), not
     `print_failed`. With no count it waits, at most 60 s, for the job to leave the queue.

  A cancel between files, or before the first was sent, cancels nothing at CUPS and just
  sends no more. The thread's waits wake for a cancel every 0.25 s, so the printer is told
  at once rather than after the next status check.

  The button hides once the last sheet is under way: the printer's count reaches the job's
  sheets minus one (it counts finished sheets, so the one printing then is the last). A
  cancel then would save nothing and could only feed a blank sheet. With no count to go
  by, it hides once the last file has been sent.
- **Refund by sheets, not files.** A cancelled job is refunded
  `owed_for(plan, sheets_printed)` (`managers/print_progress.py`) as one Voucher: every sheet
  that didn't come out, whichever file it belongs to. The customer pays for every sheet that
  did. A Voucher, never coins, as for every other refund (ADR 0003, 0012): the hoppers hold
  only ₱1/₱5 and can't return a bill, coin refunds drain the change for the next customer,
  and a customer who cancels to fix a mistake usually reprints at once and applies it.
  Above all, coins would make the kiosk a coin changer: put in a ₱100 bill, start a print,
  cancel at once and leave with ₱100 in coins less a page. A Voucher only buys printing. When
  the printer's count can't be read, the files not yet sent are refunded and the
  one printing isn't (its sheets out are unknown, and the cancel was the customer's choice).
- **A new status, `cancelled`.** `paid` → `cancelled` once, from `print_refund.py` like the
  other outcomes, which also clears the payment journal (ADR 0011). No `error_log` row, no
  SMS, no Admin Override: nothing is wrong with the kiosk. Revenue is the cost of the sheets
  printed (`total_cost` minus the refund, and minus a Digital Copy fee already refunded),
  stored in a new `transactions.revenue` column, set only for `cancelled` rows: the
  refund can't be read back out of `voucher_issued`, which also holds any Shortfall
  Voucher from the same payment. The voucher screen shows the Voucher, then goes
  to idle, as after a refund: the customer's files are gone, so they start again.
- **Paper and ink follow the sheets out.** Paper is taken off by `sheets_printed` plus one
  for the blank sheet the printer may feed after a cancel (job 248): taking off one sheet
  too many at worst closes the kiosk a sheet early; one too few could let it run out mid-job.
  Without a count, the whole file that was printing comes off, plus one. Ink analysis
  runs for the files that finished; the cancelled file's analysis is skipped (an estimate on
  part of a file isn't worth its complexity).

## Considered options

- **No refund on a customer cancel:** Cancel only stops the paper. Simple, but a customer who
  cancels at the first file of a ten-file job loses all ten.
- **Refund the files not yet sent, nothing for the file printing:** exact without a page
  count, but a customer who stops a 30-page file at page 2 pays for 28 pages they never got.
  Kept as the fallback when the count can't be read.
- **Refund the whole cancelled file:** easy to abuse: cancel on the last page.
- **Refund in coins, or coins up to a small amount:** cash back for a customer who doesn't
  return, but see the coin-changer problem above, plus a second refund path for a hopper
  that fails mid-refund.
- **Trust CUPS' `job-media-sheets-completed`:** wrong on the kiosk (5 reported, 3 out).
- **Reprint with corrected settings straight from the thank-you screen:** what the customer
  in the B&W case wanted, but the job's files are gone by then (temp folders are cleared and
  a USB stick may be out). Cancel, take the Voucher, start again.

## Consequences

- A live print failure (jam, paper out, printer offline) still refunds per file
  (`refund_failed_print` / `refund_partly_printed`), so a jam on page 14 of 15 refunds the
  whole file while a cancel there refunds one page. Moving failures to the sheet count too is
  a separate decision.
- The Admin Dashboard, Reports screen and accounting queries learn `cancelled`: revenue is
  the printed sheets, its Voucher counts in Voucher issued and the liability, and it counts
  toward change dispensed like `print_failed`.
- A cancel by someone over SSH, or a job CUPS aborts, is no longer reported as printed: the
  customer gets a Voucher and the operator an SMS.
- The cancel button can't take back sheets already in the printer's path; the confirmation
  says so.

## Kiosk results, 2026-12-04

- **Cancel printing during page 4 of a 5-page B&W job (₱3 a page, job 260):** pages 5 and 4
  came out, then a blank sheet. The count settled at 2 of 5, and the Voucher was ₱9 for the
  3 pages that didn't print. No SMS.
- **Cancel during the second file of a two-file job (jobs 261 and 262):** the first file's
  page counted in full, and the Voucher was ₱9 for the second file's 3 pages. A blank sheet
  came out.
- **The button disappeared** once the last page of a 2-page job started printing.
