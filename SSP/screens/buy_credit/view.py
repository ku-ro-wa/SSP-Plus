# screens/buy_credit/view.py
#
# "Buy print credit": the bonus tiers, what has been put in and the credit it buys.
# No logic; the controller feeds it.

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from config import get_config
from managers.denominations import BILLS, COINS, accepted_money_text
from managers.print_credit import BONUS_TIERS
from ui.theme import COLORS, FONT
from ui.widgets import BackButton, Header, PrimaryButton, StatusBanner, nav_row

PESO = "\u20b1"


def tiers_text():
    return "   \u00b7   ".join(f"{PESO}{floor} or more: +{percent}%" for floor, percent in sorted(BONUS_TIERS))


class BuyCreditView(QWidget):
    back_clicked = pyqtSignal()
    get_credit_clicked = pyqtSignal()
    simulation_coin_clicked = pyqtSignal(int)
    simulation_bill_clicked = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(Header(help_key='buy_credit'))

        content = QWidget()
        content.setStyleSheet(f"background-color: {COLORS['bg']};")
        body = QVBoxLayout(content)
        body.setContentsMargins(60, 24, 60, 24)
        body.setSpacing(12)
        outer.addWidget(content, 1)

        title = self._label("Buy print credit", FONT['size_xl'], 700, COLORS['text'])
        intro = self._label(
            "Put in any amount. All of it becomes credit you can use at payment, plus a bonus. "
            "Credit never expires.", FONT['size_md'], 600, COLORS['text_secondary'])
        tiers = self._label(tiers_text(), FONT['size_lg'], 700, COLORS['primary'])

        self.paid_label = self._label("", 28, 700, COLORS['text'])
        self.credit_label = self._label("", 40, 800, COLORS['primary'])
        self.hint_label = self._label("", FONT['size_md'], 600, COLORS['text_secondary'])
        money = self._label(accepted_money_text().split("\n")[0], FONT['size_md'], 600,
                            COLORS['text_secondary'])
        self.status_banner = StatusBanner()

        self.back_button = BackButton("Back")
        self.back_button.clicked.connect(self.back_clicked.emit)
        self.get_credit_button = PrimaryButton("Get my credit")
        self.get_credit_button.setMinimumHeight(50)
        self.get_credit_button.clicked.connect(self.get_credit_clicked.emit)

        for widget in (title, intro, tiers):
            body.addWidget(widget)
        body.addStretch(1)
        for widget in (self.paid_label, self.credit_label, self.hint_label, money, self.status_banner):
            body.addWidget(widget)
        body.addStretch(1)
        if get_config().sim_mode:
            self._add_simulation_buttons(body)
        body.addLayout(nav_row(self.back_button, self.get_credit_button))

    def _label(self, text, size, weight, color):
        label = QLabel(text)
        label.setAlignment(Qt.AlignCenter)
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {color}; font-size: {size}px; font-weight: {weight};")
        return label

    def _add_simulation_buttons(self, layout):
        """SIM_MODE only: on a real kiosk these would be free credit."""
        banner = StatusBanner()
        banner.show_message("Simulation Mode - Test Payment", "warning")
        layout.addWidget(banner)
        self.sim_widgets = [banner]  # scripts/render_screens.py can hide them
        row = QHBoxLayout()
        row.setSpacing(10)
        for kind, values, signal in (("coin", COINS, self.simulation_coin_clicked),
                                     ("bill", BILLS, self.simulation_bill_clicked)):
            for value in values:
                button = QPushButton(f"{PESO}{value} {kind}")
                button.setMinimumHeight(44)
                button.clicked.connect(lambda _=False, v=value, s=signal: s.emit(v))
                row.addWidget(button)
                self.sim_widgets.append(button)
        layout.addLayout(row)

    def show_amount(self, paid, credit, next_tier):
        """`next_tier` is (pesos more, bonus percent) or None at the top tier."""
        self.paid_label.setText(f"Put in: {PESO}{paid}")
        bonus = credit - paid
        self.credit_label.setText(f"Your credit: {PESO}{credit}" + (f"  (+{PESO}{bonus} bonus)" if bonus else ""))
        self.hint_label.setText(
            f"Put in {PESO}{next_tier[0]} more for a {next_tier[1]}% bonus." if next_tier
            else "You're getting the biggest bonus.")
        self.get_credit_button.setEnabled(paid > 0)
        # Money can't be given back: once some is in, the only way out is the credit.
        self.back_button.setVisible(paid == 0)

    def show_status(self, message):
        self.status_banner.show_message(message, "success" if message else "info")
