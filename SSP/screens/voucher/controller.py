# screens/voucher/controller.py
#
# Sits between change dispensing and the thank-you screen. The payment model
# hands it an IssuedVoucher (or a failure amount) via show_issued() /
# show_failure(), navigates here, and this screen calls
# PaymentModel.continue_to_thank_you() when the customer is done, which is
# what actually starts the print job. A Voucher for an abandoned payment's cash
# (reason 'unspent') passes on_continue instead, to go where the customer was
# going; nothing is printed. The print therefore waits for the
# customer to see their code, and main_app's "print finished on the wrong
# screen" redirect can't yank them off it.

from PyQt5.QtWidgets import QWidget, QGridLayout

from managers.timeout_manager import TimeoutPolicy

from .model import VoucherModel
from .view import VoucherScreenView

# Longer than the usual 60s screens: this is the only time the code is shown,
# and the customer needs time to photograph it.
TIMEOUT_MS = 180000


class VoucherController(QWidget):
    def __init__(self, main_app, parent=None):
        super().__init__(parent)
        self.main_app = main_app

        self.model = VoucherModel()
        self.view = VoucherScreenView()

        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 0, 0)

        self._continuing = False
        self._on_continue = None
        self.view.continue_clicked.connect(self._continue)

    # --- Public API for the payment model ---

    def show_issued(self, voucher, reason=VoucherModel.CHANGE, on_continue=None, file_counts=None,
                    sheet_counts=None, paid=None):
        """`file_counts` is (printed, total) for PARTIAL_REFUND's wording, `sheet_counts`
        (printed or None, total) for CANCELLED's."""
        self._continuing = False
        self._on_continue = on_continue
        self.model.set_voucher(voucher, reason)
        if file_counts:
            self.model.set_file_counts(*file_counts)
        if sheet_counts:
            self.model.set_sheet_counts(*sheet_counts)
        if paid is not None:
            self.model.set_paid(paid)
        self.view.render(self.model)

    def show_failure(self, amount, reason=VoucherModel.CHANGE, on_continue=None, file_counts=None,
                     sheet_counts=None):  # PURCHASED: `amount` is the cash put in
        self._continuing = False
        self._on_continue = on_continue
        self.model.set_failure(amount, reason)
        if file_counts:
            self.model.set_file_counts(*file_counts)
        if sheet_counts:
            self.model.set_sheet_counts(*sheet_counts)
        self.view.render(self.model)

    # --- Lifecycle (called by main_app.show_screen) ---

    def on_enter(self):
        print("Voucher screen entered")

    def timeout_policy(self):
        # A fixed 3 minutes however much they tap, shown on the label so the customer can
        # see how long they have; then carry on. Nothing to warn about: it just continues.
        return TimeoutPolicy(seconds=TIMEOUT_MS // 1000, action=self._continue, warn=False, taps_reset=False)

    def on_leave(self):
        print("Voucher screen leaving")
        # The code must not outlive the screen.
        self.model.clear()
        self.view.clear()

    # --- Internals ---

    def _continue(self):
        # Guard: a tap racing the timeout (or a double tap) must not emit
        # payment_completed twice, which would print the job twice.
        if self._continuing:
            return
        self._continuing = True
        self.view.set_busy()
        on_continue, self._on_continue = self._on_continue, None
        if on_continue:
            on_continue()
        else:
            self.main_app.payment_screen.model.continue_to_thank_you()
