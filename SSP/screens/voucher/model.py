# screens/voucher/model.py
#
# State and copy for the voucher-issued screen, shown after change dispensing
# when the kiosk owed more change than it could dispense (ADR 0003), or when a
# customer abandoned a payment with cash in (reason UNSPENT).
#
# Pure Python on purpose (no PyQt import), like ScannerManager, so it is
# directly unit-testable. It copies the fields it needs out of the
# IssuedVoucher instead of keeping the object, and clear() wipes them, so the
# raw code lives only as long as the screen is showing it.

from urllib.parse import quote

PESO = "\u20b1"
# The iPhone camera opens a mailto: with no recipient as a contact card, not an email
# (tried: blank, a space, a comma, an empty to=, MATMSG:). A placeholder the customer
# replaces in "To" opens Mail; "here" isn't a domain, so an unchanged one can't arrive.
EMAIL_PLACEHOLDER = "your.email@here"  # ₱ (print_options already renders this glyph)
MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")


class VoucherModel:
    ISSUED = "issued"
    FAILED = "failed"
    EMPTY = "empty"

    # Why the Voucher was issued
    CHANGE = "change"    # change the hoppers couldn't give (a Shortfall)
    UNSPENT = "unspent"  # cash put in for a payment that wasn't completed
    REFUND = "refund"    # a paid print that failed (#59)
    PARTIAL_REFUND = "partial_refund"  # some of a multi-file print didn't print (#119)
    DIGITAL_REFUND = "digital_refund"  # a paid-for digital copy that couldn't be made
    INTERRUPTED = "interrupted"  # an operator settling an Interrupted Payment (ADR 0011)
    CANCELLED = "cancelled"  # the customer cancelled printing (ADR 0013)
    PURCHASED = "purchased"  # print credit the customer bought (ADR 0014)

    def __init__(self):
        self.clear()

    def clear(self):
        self.state = self.EMPTY
        self.reason = self.CHANGE
        self.value = 0
        self.display_code = ""
        self.qr_bytes = None
        self.expires_at = None
        self.printed_files = 0   # PARTIAL_REFUND only: "<k> of <n> files printed"
        self.total_files = 0
        self.printed_sheets = None   # CANCELLED only: pages out by the printer's count, None unknown
        self.total_sheets = 0
        self.paid = 0   # PURCHASED only: the cash put in (value - paid is the bonus)

    # ---- loading --------------------------------------------------------

    def set_file_counts(self, printed, total):
        """For PARTIAL_REFUND; call after set_voucher()/set_failure()."""
        self.printed_files = printed
        self.total_files = total

    def set_sheet_counts(self, printed, total):
        """For CANCELLED; `printed` None when the printer's count couldn't be read.
        Call after set_voucher()/set_failure()."""
        self.printed_sheets = printed
        self.total_sheets = total

    def set_paid(self, paid):
        """For PURCHASED; call after set_voucher()/set_failure()."""
        self.paid = int(paid)

    def set_voucher(self, voucher, reason=CHANGE):
        """Show a successfully issued voucher (an IssuedVoucher)."""
        self.state = self.ISSUED
        self.reason = reason
        self.value = int(voucher.value)
        self.display_code = voucher.display_code
        self.qr_bytes = voucher.qr_bytes
        self.expires_at = voucher.expires_at

    def set_failure(self, amount, reason=CHANGE):
        """The voucher could not be saved, so no code exists. The customer is
        told the amount and sent to the attendant."""
        self.clear()
        self.state = self.FAILED
        self.reason = reason
        self.value = int(round(amount))

    # ---- copy -----------------------------------------------------------

    @property
    def has_code(self) -> bool:
        return self.state == self.ISSUED and bool(self.display_code)

    @property
    def has_qr(self) -> bool:
        return self.has_code and bool(self.qr_bytes)

    def title(self) -> str:
        if self.state == self.FAILED:
            return "We couldn't issue your voucher"
        if self.reason == self.REFUND:
            return "Sorry, your print failed"
        if self.reason == self.PARTIAL_REFUND:
            return "Some of your files didn't print"
        if self.reason == self.CANCELLED:
            return "Printing cancelled"
        if self.reason == self.PURCHASED:
            return "Here's your print credit"
        if self.reason in (self.DIGITAL_REFUND, self.INTERRUPTED):
            return "Here's your refund voucher"
        return "Here's your voucher" if self.reason == self.UNSPENT else "Here's your change voucher"

    def body(self) -> str:
        amount = f"{PESO}{self.value}"
        if self.reason == self.PURCHASED:
            if self.state == self.FAILED:
                return (f"We couldn't save print credit for the {amount} you put in. "
                        "Please contact the attendant and mention this amount.")
            bonus = self.value - self.paid
            extra = f", including a {PESO}{bonus} bonus" if bonus > 0 else ""
            return f"You put in {PESO}{self.paid} and get {amount} of print credit{extra}."
        if self.reason == self.REFUND:
            if self.state == self.FAILED:
                return (f"Your document didn't print and we couldn't issue a refund voucher for "
                        f"{amount}. Please contact the attendant and mention this amount.")
            return f"Your document didn't print, so we've issued a refund voucher worth {amount}."
        if self.reason == self.PARTIAL_REFUND:
            done = f"{self.printed_files} of {self.total_files} files printed."
            if self.state == self.FAILED:
                return (f"{done} We couldn't issue a refund voucher for the rest, worth {amount}. "
                        f"Please contact the attendant and mention this amount.")
            return f"{done} We've issued a refund voucher worth {amount} for the rest."
        if self.reason == self.CANCELLED:
            done = (f"{self.printed_sheets} of {self.total_sheets} pages printed. "
                    if self.printed_sheets is not None else "")
            if self.state == self.FAILED:
                return (f"{done}We couldn't issue a voucher for the pages that didn't print, "
                        f"worth {amount}. Please contact the attendant and mention this amount.")
            return f"{done}We've issued a voucher worth {amount} for the pages that didn't print."
        if self.reason == self.DIGITAL_REFUND:
            if self.state == self.FAILED:
                return (
                    f"We couldn't prepare your digital copy and couldn't issue a voucher for the "
                    f"{amount} fee. Please contact the attendant and mention this amount."
                )
            return (
                f"We couldn't prepare your digital copy, so we've issued a voucher worth "
                f"{amount} for the fee."
            )
        if self.reason == self.INTERRUPTED:
            if self.state == self.FAILED:
                return (f"We couldn't issue a voucher for the {amount} we owe you. "
                        "Please contact the attendant and mention this amount.")
            return (f"The kiosk restarted during your payment, so we've issued a voucher "
                    f"worth {amount} for what we owe you.")
        if self.reason == self.UNSPENT:
            if self.state == self.FAILED:
                return (
                    f"Your payment wasn't finished and we couldn't issue a voucher for the "
                    f"{amount} you put in. Please contact the attendant and mention this amount."
                )
            return (
                f"Your payment wasn't finished, so we've issued a voucher worth {amount} "
                "for the money you put in."
            )
        if self.state == self.FAILED:
            return (
                f"We owe you {amount} in change but couldn't give it to you. "
                "Please contact the attendant and mention this amount."
            )
        return (
            f"We couldn't dispense all of your change, so we've issued a voucher "
            f"worth {amount}."
        )

    def footnote(self) -> str:
        if not self.has_code:
            return ""
        return (
            f"Enter this code at payment to use it on any future print. "
            f"{self._validity_sentence()} "
            "This code is shown only once, so take a photo, write it down or email it to yourself."
        )

    def mailto_payload(self) -> str:
        """A mailto: link a phone camera opens as a new email holding the code, which the
        customer sends to themselves. The kiosk sends nothing and keeps nothing."""
        if not self.has_code:
            return ""
        body = (f"Your AIO SPARK voucher code is {self.display_code}, worth {PESO}{self.value}. "
                f"{self._validity_sentence()} Type it at payment to use it.")
        return f"mailto:{EMAIL_PLACEHOLDER}?subject={quote('AIO SPARK voucher')}&body={quote(body)}"

    def _validity_sentence(self) -> str:
        d = self.expires_at
        if d is not None and d.year >= 9999:  # bought credit: voucher_manager.NEVER_EXPIRES
            return "It never expires."
        return f"Valid until {self._expiry_text()}."

    def button_text(self) -> str:
        return "I've saved it, continue" if self.has_code else "Continue"

    def _expiry_text(self) -> str:
        d = self.expires_at
        # Not %B: QApplication applies the system locale, and this copy is English.
        return f"{MONTHS[d.month - 1]} {d.day}, {d.year}" if d else "the date shown by the attendant"
