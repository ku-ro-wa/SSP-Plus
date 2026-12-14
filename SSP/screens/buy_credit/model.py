# screens/buy_credit/model.py
#
# The money put in on the "Buy print credit" screen (ADR 0014). Coins and bills come
# from the same acceptor service as payment; every one is journaled so a power cut
# can't lose it (ADR 0011). finish() turns it all into one never-expiring Voucher.

import uuid

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from database.db_manager import DatabaseManager
from managers.payment_journal import PaymentJournal
from managers.persistent_gpio import get_persistent_gpio
from managers.print_credit import record_purchase


class BuyCreditModel(QObject):
    amount_changed = pyqtSignal(int)   # pesos put in so far
    status_message = pyqtSignal(str)   # "₱20 bill received"
    money_inserted = pyqtSignal()      # restarts the screen's timeout

    def __init__(self, db_manager=None):
        super().__init__()
        self.db_manager = db_manager or DatabaseManager()
        self.journal = PaymentJournal(self.db_manager.db_path)
        self.acceptors = None
        self._coin_timer = None
        self.accepting = False
        self._reset()

    def _reset(self):
        self.cash = {}       # {denomination: count} going into the inventory
        self.old_five = 0    # old-design ₱5 coins: credited, never in the ₱5 hopper
        self.journal_id = None

    @property
    def amount(self) -> int:
        return sum(d * n for d, n in self.cash.items()) + 5 * self.old_five

    # ---- acceptors ------------------------------------------------------

    def start(self):
        self._reset()
        acceptors = get_persistent_gpio()
        # The acceptor service outlives this screen: connect once, or every coin counts again.
        if self.acceptors is not acceptors:
            acceptors.coin_inserted.connect(self.on_coin)
            old_five = getattr(acceptors, 'old_five_inserted', None)
            if old_five is not None:
                old_five.connect(self.on_old_five)
            acceptors.bill_inserted.connect(self.on_bill)
            self.acceptors = acceptors
        self.accepting = True
        acceptors.enable_payment()
        self._coin_timer = QTimer()
        self._coin_timer.timeout.connect(acceptors.process_coin_timeout)
        self._coin_timer.start(100)
        self.amount_changed.emit(0)

    def stop(self):
        self.accepting = False
        if self._coin_timer is not None:
            self._coin_timer.stop()
            self._coin_timer = None
        if self.acceptors is not None:
            self.acceptors.disable_payment()

    def on_coin(self, value, hopper_bound=True):
        if not self.accepting:
            return
        if hopper_bound:
            self.cash[value] = self.cash.get(value, 0) + 1
        else:
            self.old_five += 1
        self._credited(f"\u20b1{value} coin received")

    def on_old_five(self):
        self.on_coin(5, hopper_bound=False)

    def on_bill(self, value):
        if not self.accepting:
            return
        self.cash[value] = self.cash.get(value, 0) + 1
        self._credited(f"\u20b1{value} bill received")

    def _credited(self, message):
        if self.journal_id is None:
            self.journal_id = uuid.uuid4().hex
        self.journal.record(self.journal_id, self.cash, self.amount, {'source': None},
                            old_five=self.old_five)
        self.amount_changed.emit(self.amount)
        self.status_message.emit(message)
        self.money_inserted.emit()

    # ---- finishing ------------------------------------------------------

    def finish(self):
        """Stop taking money and save it as credit. Returns the IssuedVoucher; raises
        if it couldn't be saved (the journal row then stays, so the cash is still owed).
        Either way the next customer starts from nothing."""
        self.stop()
        cash, old_five, journal_id = self.cash, self.old_five, self.journal_id
        self._reset()
        return record_purchase(self.db_manager, cash, old_five, journal_id)
