# managers/print_credit.py
#
# Buying print credit (ADR 0014). Everything the customer puts in becomes credit,
# plus a bonus by how much went in, so a purchase never needs change. The credit
# is a Voucher that never expires.
#
# The bonus tiers were checked against the thesis's blended margin (§3.10.3:
# P3.93 a page, P0.55 cost, P3.38 margin): at 20% a page still earns P2.73.

import uuid

from managers.payment_journal import delete_entry
from managers.voucher_manager import VoucherManager

# (from this many pesos put in, bonus percent), highest first
BONUS_TIERS = ((500, 20), (100, 15), (50, 10))

STATUS = 'credit_purchase'  # transactions.status of a credit purchase
FILE_NAME = 'Print credit'


def bonus_percent(amount) -> int:
    return next((percent for floor, percent in BONUS_TIERS if amount >= floor), 0)


def bonus_for(amount) -> int:
    """The bonus for `amount` pesos put in, rounded down to whole pesos."""
    return int(amount) * bonus_percent(amount) // 100


def credit_for(amount) -> int:
    return int(amount) + bonus_for(amount)


def next_tier(amount):
    """(pesos more to put in, the bonus percent that reaches), or None at the top tier."""
    above = [(floor, percent) for floor, percent in BONUS_TIERS if floor > amount]
    if not above:
        return None
    floor, percent = min(above)
    return floor - int(amount), percent


def record_purchase(db, cash, old_five=0, journal_id=None, voucher_manager=None):
    """Save a credit purchase and return its Voucher (IssuedVoucher). The
    transactions row, the cash added to the inventory, the payment journal row's
    deletion and the Voucher are saved together or not at all: on any failure
    this raises, nothing is saved and the journal row stays, so the cash is still
    owed (it becomes an Interrupted Payment at the next start, ADR 0011).

    `cash` is {denomination: count} of what went into the inventory; old-design
    ₱5 coins count toward the credit but not the ₱5 hopper (see PaymentModel)."""
    amount = sum(int(d) * int(n) for d, n in (cash or {}).items()) + 5 * int(old_five or 0)
    if amount <= 0:
        raise ValueError("nothing was put in")
    credit = credit_for(amount)
    payment_ref = uuid.uuid4().hex
    voucher_manager = voucher_manager or VoucherManager(db)
    conn = db.conn
    try:
        logged = db.log_transaction({
            'file_name': FILE_NAME, 'pages': 0, 'copies': 0, 'color_mode': '-', 'file_count': 0,
            'total_cost': float(amount),
            'amount_paid': float(amount),
            'change_given': 0,
            'status': STATUS,
            'change_dispensed': 0,
            'voucher_issued': credit,
            'voucher_applied': 0,
            'payment_ref': payment_ref,
        }, commit=False)
        if not logged:
            raise RuntimeError("the credit purchase was not logged")
        for denomination, count in (cash or {}).items():
            if count:
                db.adjust_cash_inventory(int(denomination), int(count),
                                         'bill' if denomination >= 20 else 'coin', commit=False)
        delete_entry(conn, journal_id=journal_id)
        # issue() commits on this same connection: the Voucher and everything above
        # are saved together, or (if it raises) not at all.
        voucher = voucher_manager.issue(credit, payment_ref=payment_ref, expires=False)
    except Exception:
        conn.rollback()
        raise
    return voucher
