# screens/buy_credit/controller.py
#
# "Buy print credit" (ADR 0014), opened from the homepage. Money put in can't be given
# back, so every way out with money in (Get my credit, the timeout) saves it as credit
# and shows the Voucher; Back is only offered before anything goes in.

from PyQt5.QtWidgets import QGridLayout, QWidget

from managers.print_credit import credit_for, next_tier
from managers.sms_manager import send_operator_alert
from managers.timeout_manager import TimeoutPolicy
from screens.voucher.model import VoucherModel
from utils.error_logger import log_error

from .model import BuyCreditModel
from .view import BuyCreditView


class BuyCreditController(QWidget):
    def __init__(self, main_app, parent=None, db_manager=None):
        super().__init__(parent)
        self.main_app = main_app
        self.model = BuyCreditModel(db_manager)
        self.view = BuyCreditView()

        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 0, 0)

        self.view.back_clicked.connect(lambda: self.main_app.show_screen('homepage'))
        self.view.get_credit_clicked.connect(self.finish)
        self.view.simulation_coin_clicked.connect(self.model.on_coin)
        self.view.simulation_bill_clicked.connect(self.model.on_bill)
        self.model.amount_changed.connect(self._show_amount)
        self.model.status_message.connect(self.view.show_status)
        self.model.money_inserted.connect(self._note_activity)

    def on_enter(self):
        self.view.show_status("")
        self.model.start()

    def on_leave(self):
        self.model.stop()

    def timeout_policy(self):
        return TimeoutPolicy(seconds=60, action=self._on_timeout, warning_message=self._warning_message)

    def _warning_message(self):
        amount = self.model.amount
        return f"Your \u20b1{amount} will be saved as print credit." if amount else ""

    def _on_timeout(self):
        if self.model.amount:
            self.finish()
        else:
            self.main_app.show_screen('idle')

    def _note_activity(self):
        note = getattr(self.main_app, 'note_activity', None)
        if note:
            note()

    def _show_amount(self, paid):
        self.view.show_amount(paid, credit_for(paid), next_tier(paid))

    def finish(self):
        """Save what was put in as credit and show its Voucher, then the homepage."""
        paid = self.model.amount
        if paid <= 0:
            return
        screen = self.main_app.voucher_screen
        go_home = lambda: self.main_app.show_screen('homepage')  # noqa: E731
        try:
            voucher = self.model.finish()
        except Exception as e:
            print(f"CRITICAL: could not save P{paid} of print credit: {e}")
            try:
                log_error("Print Credit Failed", f"Could not save P{paid} of print credit: {e}", "buy_credit")
                send_operator_alert(f"Kiosk could not save P{paid} of print credit. "
                                    "Customer was told to see the attendant.")
            except Exception:
                pass
            screen.show_failure(paid, reason=VoucherModel.PURCHASED, on_continue=go_home)
        else:
            screen.show_issued(voucher, reason=VoucherModel.PURCHASED, on_continue=go_home, paid=paid)
        self.main_app.show_screen('voucher')
