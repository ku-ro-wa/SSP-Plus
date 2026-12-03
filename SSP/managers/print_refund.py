"""
What happens to a paid job once the printer reports back (issue #59).

Money is settled before printing starts (the transactions row is `paid`), so
the print outcome only moves that row on: `completed` on success, or
`print_failed` plus a refund Voucher worth the job's total_cost on failure.
A customer who cancels (ADR 0013) ends at `cancelled`, refunded by the sheets
that didn't come out. Each outcome applies at most once per payment_ref.
"""
from dataclasses import dataclass
from typing import Optional

from managers import payment_journal
from managers.print_progress import describe_printed, owed_for
from managers.sms_manager import send_operator_alert
from managers.voucher_manager import IssuedVoucher, VoucherManager
from utils.error_logger import log_error

PAID = 'paid'
COMPLETED = 'completed'
PRINT_FAILED = 'print_failed'
PARTLY_PRINTED = 'partly_printed'  # some files of a multi-file print printed, the rest were refunded
DIGITAL_FAILED = 'digital_failed'  # a digital-only sale whose copy couldn't be made
CANCELLED = 'cancelled'            # the customer cancelled while it printed (ADR 0013)


@dataclass
class RefundOutcome:
    applied: bool = False              # False: no paid row for this ref, or already settled
    voucher: Optional[IssuedVoucher] = None
    voucher_failed: bool = False       # a refund was owed but no code could be given
    amount: int = 0


def _finished(db, payment_ref):
    """The outcome is recorded, so the payment no longer needs recovering after a
    power cut (ADR 0011). Checks the row rather than trusting the caller: a row
    still `paid` keeps its journal entry."""
    if not payment_ref:
        return
    try:
        row = db.get_transaction_by_ref(payment_ref)
        if row and row['status'] != PAID:
            payment_journal.finish(db, payment_ref)
    except Exception as e:
        print(f"WARNING: could not clear the payment journal for {payment_ref}: {e}")


def record_print_success(db, payment_ref):
    """paid -> completed. Returns True if the row moved."""
    moved = db.update_transaction_outcome(payment_ref, COMPLETED, from_status=PAID)
    _finished(db, payment_ref)
    return moved


def record_digital_refund(db, payment_ref, refunded, digital_only, error_message=""):
    """A paid Digital Copy couldn't be made; `refunded` is the fee given back as a
    Voucher (0 if that failed too). Adds it to the row's voucher_issued. A
    digital-only sale ends here as `digital_failed` (not revenue); with a print
    the row stays `paid` for the print outcome to settle. Returns True if it applied."""
    row = db.get_transaction_by_ref(payment_ref)
    if not row or row['status'] != PAID:
        return False
    moved = db.update_transaction_outcome(
        payment_ref, DIGITAL_FAILED if digital_only else PAID, from_status=PAID,
        voucher_issued=(row['voucher_issued'] or 0) + refunded,
        error_message=error_message or None)
    _finished(db, payment_ref)
    return moved


def refund_failed_print(db, payment_ref, error_message="", already_refunded=0, failed_position=None):
    """paid -> print_failed, issuing one refund Voucher for the job's total_cost,
    less `already_refunded` (a digital fee whose copy failed and was refunded
    on its own, so it isn't refunded twice). Nothing printed, so every file row
    ends `not_printed`, except `failed_position` (the file that was printing), `failed`."""
    row = db.get_transaction_by_ref(payment_ref)
    if not row or row['status'] != PAID:
        return RefundOutcome()

    for f in db.get_transaction_files(payment_ref):
        if f['status'] == 'pending':
            db.set_transaction_file_status(
                payment_ref, f['position'], 'failed' if f['position'] == failed_position else 'not_printed')

    amount = max(0, int(round(row['total_cost'] or 0)) - int(already_refunded or 0))
    outcome = RefundOutcome(amount=amount)
    if amount > 0 and db.get_setting('vouchers_enabled', 1):
        try:
            outcome.voucher = VoucherManager(db).issue(amount, payment_ref=payment_ref)
        except Exception as e:
            outcome.voucher_failed = True
            _alert(f"Could not issue a P{amount} refund voucher for a failed print "
                   f"(payment_ref={payment_ref}): {e}", amount, payment_ref)
    elif amount > 0:
        outcome.voucher_failed = True
        _alert(f"Vouchers are off: P{amount} not refunded for a failed print "
               f"(payment_ref={payment_ref})", amount, payment_ref)

    issued = (row['voucher_issued'] or 0) + (outcome.voucher.value if outcome.voucher else 0)
    outcome.applied = db.update_transaction_outcome(
        payment_ref, PRINT_FAILED, from_status=PAID,
        voucher_issued=issued, error_message=error_message or None)
    _finished(db, payment_ref)
    return outcome


def refund_partly_printed(db, payment_ref, failed_position, error_message=""):
    """paid -> partly_printed. Marks `failed_position` `failed` and every other
    still-`pending` file `not_printed`, then issues one Voucher for the cost of
    every file that isn't `printed`. Costs are read from transaction_files, so
    it survives a restart. Applies at most once (from_status=PAID).

    A partly printed transaction has 2+ files, so never a Digital Copy fee. The
    amount is rounded once on the sum, not per file: prices are floats."""
    row = db.get_transaction_by_ref(payment_ref)
    if not row or row['status'] != PAID:
        return RefundOutcome()

    for f in db.get_transaction_files(payment_ref):
        if f['position'] == failed_position and f['status'] != 'printed':
            db.set_transaction_file_status(payment_ref, f['position'], 'failed')
        elif f['status'] == 'pending':
            db.set_transaction_file_status(payment_ref, f['position'], 'not_printed')
    unprinted = [f for f in db.get_transaction_files(payment_ref) if f['status'] != 'printed']

    amount = int(round(sum(f['cost'] for f in unprinted)))
    outcome = RefundOutcome(amount=amount)
    if amount > 0 and db.get_setting('vouchers_enabled', 1):
        try:
            outcome.voucher = VoucherManager(db).issue(amount, payment_ref=payment_ref)
        except Exception as e:
            outcome.voucher_failed = True
            _alert(f"Could not issue a P{amount} refund voucher for a partly printed job "
                   f"(payment_ref={payment_ref}): {e}", amount, payment_ref)
    elif amount > 0:
        outcome.voucher_failed = True
        _alert(f"Vouchers are off: P{amount} not refunded for a partly printed job "
               f"(payment_ref={payment_ref})", amount, payment_ref)

    issued = (row['voucher_issued'] or 0) + (outcome.voucher.value if outcome.voucher else 0)
    outcome.applied = db.update_transaction_outcome(
        payment_ref, PARTLY_PRINTED, from_status=PAID,
        voucher_issued=issued, error_message=error_message or None)
    _finished(db, payment_ref)
    return outcome


def cancel_refund_amount(plan, sheets_printed, current_position):
    """What a cancelled print gives back (ADR 0013), in whole pesos. By the
    printer's count, every sheet of the plan that didn't come out. Without it
    (`sheets_printed` None), the files not yet sent: positions below
    `current_position`, the file printing or last printed (None: nothing was sent,
    so all of it). The file printing isn't refunded then: its sheets out are unknown."""
    if sheets_printed is not None:
        return owed_for(plan, sheets_printed)
    return int(round(sum(price for position, _page, price in plan
                         if current_position is None or position < current_position)))


def refund_cancelled_print(db, payment_ref, plan, sheets_printed, current_position,
                           printed_positions=(), already_refunded=0):
    """paid -> cancelled: the customer cancelled (ADR 0013). One Voucher for
    cancel_refund_amount(); the row's `revenue` is the rest of total_cost, less
    `already_refunded` (a Digital Copy fee refunded on its own). File rows: those
    in `printed_positions` stay `printed`, the one printing ends `cancelled`, the
    rest `not_printed`. No error_log row and no SMS: nothing is wrong with the kiosk."""
    row = db.get_transaction_by_ref(payment_ref)
    if not row or row['status'] != PAID:
        return RefundOutcome()

    printed_positions = set(printed_positions or ())
    for f in db.get_transaction_files(payment_ref):
        if f['status'] != 'pending' or f['position'] in printed_positions:
            continue
        db.set_transaction_file_status(
            payment_ref, f['position'], 'cancelled' if f['position'] == current_position else 'not_printed')

    total_cost = float(row['total_cost'] or 0)
    amount = min(cancel_refund_amount(plan, sheets_printed, current_position),
                 max(0, int(round(total_cost)) - int(already_refunded or 0)))
    outcome = RefundOutcome(amount=amount)
    if amount > 0:
        _issue_refund(db, payment_ref, amount, outcome, "a cancelled print")

    note = ("Cancelled by the customer: "
            + (describe_printed(plan, sheets_printed) if sheets_printed is not None
               else "sheets out unknown (the printer's count couldn't be read)"))
    issued = (row['voucher_issued'] or 0) + (outcome.voucher.value if outcome.voucher else 0)
    outcome.applied = db.update_transaction_outcome(
        payment_ref, CANCELLED, from_status=PAID, voucher_issued=issued, error_message=note,
        revenue=max(0.0, round(total_cost - amount - float(already_refunded or 0), 2)))
    _finished(db, payment_ref)
    return outcome


def _issue_refund(db, payment_ref, amount, outcome, what):
    """Issue `amount` as a Voucher into `outcome`, or mark it failed and alert."""
    if db.get_setting('vouchers_enabled', 1):
        try:
            outcome.voucher = VoucherManager(db).issue(amount, payment_ref=payment_ref)
        except Exception as e:
            outcome.voucher_failed = True
            _alert(f"Could not issue a P{amount} refund voucher for {what} "
                   f"(payment_ref={payment_ref}): {e}", amount, payment_ref)
    else:
        outcome.voucher_failed = True
        _alert(f"Vouchers are off: P{amount} not refunded for {what} "
               f"(payment_ref={payment_ref})", amount, payment_ref)


def _alert(message, amount, payment_ref):
    try:
        log_error("Refund Voucher Failed", message, "print_refund")
    except Exception:
        pass
    try:
        send_operator_alert(f"Print failed and the P{amount} refund could not be given. "
                            f"Customer was told to see the attendant. Ref {(payment_ref or '')[:8]}")
    except Exception as e:
        print(f"WARNING: could not send operator alert: {e}")
