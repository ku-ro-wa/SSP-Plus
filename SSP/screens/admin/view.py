# screens/admin/view.py

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QHBoxLayout,
    QLineEdit, QGroupBox
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QDoubleValidator

from config import get_config
from managers.payment_recovery import cash_refund_allowed, printed_summary
from managers.supply_levels import (
    COIN_CRIT, COIN_WARN, INK_CRIT, INK_WARN, PAPER_CRIT, PAPER_WARN,
)
from ui import dialogs
from ui.dialogs import MessageDialog
from ui.theme import COLORS, FONT, GROUPBOX_QSS, INPUT_QSS, RADIUS, severity_color
from ui.widgets import BackButton, CodeKeypad, Header, PrimaryButton, SecondaryButton, nav_row


STEPPER_QSS = f"""
QPushButton {{
    background-color: {COLORS['bg']};
    color: {COLORS['text']};
    font-size: {FONT['size_lg']}px;
    font-weight: 700;
    border: 1px solid {COLORS['border_strong']};
    border-radius: {RADIUS['sm']}px;
}}
QPushButton:hover {{
    border-color: {COLORS['primary']};
    color: {COLORS['primary']};
}}
QPushButton:pressed {{
    background-color: {COLORS['bg_subtle']};
}}
"""


class AdminScreenView(QWidget):
    """The user interface for the Admin Panel. Contains no logic."""
    back_clicked = pyqtSignal()
    view_data_logs_clicked = pyqtSignal()
    settings_clicked = pyqtSignal()
    reports_clicked = pyqtSignal()
    guide_clicked = pyqtSignal()
    update_paper_clicked = pyqtSignal(str)
    reset_paper_clicked = pyqtSignal()
    update_coin_1_clicked = pyqtSignal(str)
    update_coin_5_clicked = pyqtSignal(str)
    reset_coins_clicked = pyqtSignal()
    empty_coins_clicked = pyqtSignal()  # SIM_MODE only
    hoppers_toggle_clicked = pyqtSignal()
    collect_cash_clicked = pyqtSignal()
    owed_payments_clicked = pyqtSignal()
    update_cmyk_clicked = pyqtSignal(float, float, float, float)
    reset_cmyk_clicked = pyqtSignal()
    refresh_cmyk_clicked = pyqtSignal()

    # +/- button functionality
    paper_decreased = pyqtSignal()
    paper_increased = pyqtSignal()
    coin_1_decreased = pyqtSignal()
    coin_1_increased = pyqtSignal()
    coin_5_decreased = pyqtSignal()
    coin_5_increased = pyqtSignal()

    def __init__(self, sim_mode=False, parent=None):
        super().__init__(parent)
        self._sim_mode = sim_mode
        self.setup_ui()

    # ------------------------------------------------------------------ layout

    def setup_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        outer_layout.addWidget(Header())

        body = QWidget()
        body.setStyleSheet(f"background-color: {COLORS['bg']};")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(40, 24, 40, 24)
        body_layout.setSpacing(14)
        outer_layout.addWidget(body, 1)

        body_layout.addWidget(self._create_paper_management_group())
        body_layout.addWidget(self._create_coin_management_group())
        body_layout.addWidget(self._create_cmyk_management_group())
        body_layout.addWidget(self._create_device_status_group())
        body_layout.addStretch(1)

        self.back_button = BackButton("Back to Main Screen")
        self.back_button.setMinimumHeight(44)
        self.back_button.clicked.connect(self.back_clicked.emit)

        self.view_logs_button = SecondaryButton("View Data Logs")
        self.view_logs_button.setMinimumHeight(44)
        self.view_logs_button.clicked.connect(self.view_data_logs_clicked.emit)

        self.settings_button = SecondaryButton("Settings")
        self.settings_button.setMinimumHeight(44)
        self.settings_button.clicked.connect(self.settings_clicked.emit)

        self.reports_button = SecondaryButton("Reports")
        self.reports_button.setMinimumHeight(44)
        self.reports_button.clicked.connect(self.reports_clicked.emit)

        # The operator guide (docs/guides/operator.md), in this row: the screen has no
        # height to spare, and this is where an operator already looks for help.
        self.guide_button = SecondaryButton("Guide")
        self.guide_button.setMinimumHeight(44)
        self.guide_button.clicked.connect(self.guide_clicked.emit)

        # Only shown while an Interrupted Payment is owed (ADR 0011)
        self.owed_button = PrimaryButton("Owed payments")
        self.owed_button.setMinimumHeight(44)
        self.owed_button.clicked.connect(self.owed_payments_clicked.emit)
        self.owed_button.setVisible(False)

        body_layout.addLayout(nav_row(self.back_button, self.owed_button, self.reports_button,
                                      self.settings_button, self.guide_button,
                                      self.view_logs_button))

    def _section_label(self, text):
        label = QLabel(text)
        label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: {FONT['size_md']}px; font-weight: 600;"
        )
        return label

    def _stepper(self, text, slot):
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedSize(44, 44)
        btn.setStyleSheet(STEPPER_QSS)
        btn.clicked.connect(slot)
        return btn

    def _count_label(self):
        label = QLabel("0")
        label.setAlignment(Qt.AlignCenter)
        label.setMinimumWidth(56)
        label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: {FONT['size_lg']}px; font-weight: 700;"
        )
        return label

    def _create_paper_management_group(self):
        group = QGroupBox("Paper")
        group.setStyleSheet(GROUPBOX_QSS)
        layout = QVBoxLayout(group)
        layout.setSpacing(10)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self._section_label("Paper Count"))
        row.addWidget(self._stepper("−", self.paper_decreased.emit))
        self.paper_count_label = self._count_label()
        row.addWidget(self.paper_count_label)
        row.addWidget(self._stepper("+", self.paper_increased.emit))
        row.addStretch()

        reset_paper_btn = PrimaryButton("Refill")
        reset_paper_btn.setMinimumHeight(44)
        reset_paper_btn.clicked.connect(self.reset_paper_clicked.emit)
        row.addWidget(reset_paper_btn)

        layout.addLayout(row)
        return group

    def _create_coin_management_group(self):
        # Without change hoppers there are no hopper counts to keep: only Collect cash.
        hoppers = get_config().change_hoppers
        group = QGroupBox("Coin Inventory" if hoppers else "Cash")
        group.setStyleSheet(GROUPBOX_QSS)
        layout = QVBoxLayout(group)
        layout.setSpacing(10)

        self.coin_1_label = self._count_label()
        self.coin_5_label = self._count_label()
        cash_row = QHBoxLayout()
        cash_row.setSpacing(10)
        if hoppers:
            p1_row = QHBoxLayout()
            p1_row.setSpacing(10)
            p1_row.addWidget(self._section_label("₱1 Coins"))
            p1_row.addWidget(self._stepper("−", self.coin_1_decreased.emit))
            p1_row.addWidget(self.coin_1_label)
            p1_row.addWidget(self._stepper("+", self.coin_1_increased.emit))
            p1_row.addStretch()
            # Switching the hoppers off makes all change a Voucher (managers/change_hoppers.py)
            self.hoppers_state_label = self._section_label("")
            p1_row.addWidget(self.hoppers_state_label)
            self.hoppers_toggle_button = SecondaryButton("")
            self.hoppers_toggle_button.setMinimumHeight(44)
            self.hoppers_toggle_button.clicked.connect(self.hoppers_toggle_clicked.emit)
            p1_row.addWidget(self.hoppers_toggle_button)
            self.update_hoppers_state(False)
            layout.addLayout(p1_row)

            cash_row.addWidget(self._section_label("₱5 Coins"))
            cash_row.addWidget(self._stepper("−", self.coin_5_decreased.emit))
            cash_row.addWidget(self.coin_5_label)
            cash_row.addWidget(self._stepper("+", self.coin_5_increased.emit))
            cash_row.addStretch()

            reset_coins_btn = PrimaryButton("Refill All")
            reset_coins_btn.setMinimumHeight(44)
            reset_coins_btn.clicked.connect(self.reset_coins_clicked.emit)
            cash_row.addWidget(reset_coins_btn)
        else:
            cash_row.addWidget(self._section_label("Change is given as a Voucher (no change hoppers)"))
            cash_row.addStretch()
        # Same row as Refill All: the screen has no height to spare (issue #110).
        collect_cash_btn = SecondaryButton("Collect cash")
        collect_cash_btn.setMinimumHeight(44)
        collect_cash_btn.clicked.connect(self.collect_cash_clicked.emit)
        cash_row.addWidget(collect_cash_btn)
        # SIM_MODE only: empty hoppers make any change a Shortfall, so a sim
        # payment shows the Voucher screen. Hidden on the kiosk, where a stray
        # tap would turn every customer's change into a Voucher.
        if self._sim_mode and hoppers:
            empty_coins_btn = SecondaryButton("Empty All (SIM)")
            empty_coins_btn.setMinimumHeight(44)
            empty_coins_btn.clicked.connect(self.empty_coins_clicked.emit)
            cash_row.addWidget(empty_coins_btn)
        layout.addLayout(cash_row)
        return group

    def _cmyk_field(self, label_text):
        col = QHBoxLayout()
        col.setSpacing(8)
        label = self._section_label(label_text)
        label.setMinimumWidth(80)
        col.addWidget(label)

        field = QLineEdit()
        field.setValidator(QDoubleValidator(0.0, 100.0, 2))
        field.setAlignment(Qt.AlignLeft)
        field.setMinimumHeight(44)
        field.setMaximumWidth(140)
        field.setStyleSheet(INPUT_QSS)
        col.addWidget(field)
        col.addStretch()
        return col, field

    def _create_cmyk_management_group(self):
        group = QGroupBox("Ink Tanks: enter what you see (0% = empty, stops the kiosk)")
        group.setStyleSheet(GROUPBOX_QSS)
        layout = QVBoxLayout(group)
        layout.setSpacing(10)

        fields = QVBoxLayout()
        fields.setSpacing(10)

        cm_row = QHBoxLayout()
        cm_row.setSpacing(20)
        cyan_col, self.cyan_input = self._cmyk_field("Cyan")
        magenta_col, self.magenta_input = self._cmyk_field("Magenta")
        cm_row.addLayout(cyan_col)
        cm_row.addLayout(magenta_col)
        fields.addLayout(cm_row)

        yk_row = QHBoxLayout()
        yk_row.setSpacing(20)
        yellow_col, self.yellow_input = self._cmyk_field("Yellow")
        black_col, self.black_input = self._cmyk_field("Black")
        yk_row.addLayout(yellow_col)
        yk_row.addLayout(black_col)
        fields.addLayout(yk_row)

        # The touchscreen has no keyboard: tap a field, then type on this keypad.
        # Two rows beside the fields, so the screen gets no taller (it must fit 800 logical px).
        self.ink_keypad = CodeKeypad(self._focused_ink_field, "0123456789.", columns=6, key_size=44)

        fields_row = QHBoxLayout()
        fields_row.setSpacing(20)
        fields_row.addLayout(fields, 1)
        fields_row.addWidget(self.ink_keypad, alignment=Qt.AlignVCenter)
        layout.addLayout(fields_row)

        button_row = QHBoxLayout()
        button_row.addStretch()

        update_cmyk_btn = PrimaryButton("Update")
        update_cmyk_btn.setMinimumHeight(44)
        update_cmyk_btn.clicked.connect(self._update_cmyk_levels)
        button_row.addWidget(update_cmyk_btn)

        # Tanks are topped up from bottles and are rarely exactly full, so a real refill is
        # recorded by entering the level; "Refill All" (100%) is only a SIM_MODE convenience.
        if get_config().sim_mode:
            reset_cmyk_btn = PrimaryButton("Refill All")
            reset_cmyk_btn.setMinimumHeight(44)
            reset_cmyk_btn.clicked.connect(self.reset_cmyk_clicked.emit)
            button_row.addWidget(reset_cmyk_btn)

        refresh_cmyk_btn = SecondaryButton("Refresh")
        refresh_cmyk_btn.setMinimumHeight(44)
        refresh_cmyk_btn.clicked.connect(self.refresh_cmyk_clicked.emit)
        button_row.addWidget(refresh_cmyk_btn)

        layout.addLayout(button_row)
        return group

    def _focused_ink_field(self):
        """The ink field the keypad types into: whichever one has focus, else none."""
        fields = (self.cyan_input, self.magenta_input, self.yellow_input, self.black_input)
        focused = self.focusWidget()
        return focused if focused in fields else None

    def _status_value_label(self):
        label = QLabel("")
        label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: {FONT['size_md']}px; font-weight: 700;"
        )
        return label

    def _create_device_status_group(self):
        # One row for both devices, so the printer status doesn't make the
        # screen any taller (it must fit 800 logical px).
        group = QGroupBox("Device Status")
        group.setStyleSheet(GROUPBOX_QSS)
        layout = QHBoxLayout(group)
        layout.addWidget(self._section_label("Printer:"))
        self.printer_status_label = self._status_value_label()
        layout.addWidget(self.printer_status_label)
        layout.addSpacing(40)
        layout.addWidget(self._section_label("QR Reader:"))
        self.qr_reader_status_label = self._status_value_label()
        layout.addWidget(self.qr_reader_status_label)
        layout.addSpacing(40)
        layout.addWidget(self._section_label("Errors:"))
        self.unresolved_errors_label = self._status_value_label()
        layout.addWidget(self.unresolved_errors_label)
        layout.addStretch(1)
        return group

    # ------------------------------------------------------------- model -> view

    def update_qr_reader_status(self, text):
        self.qr_reader_status_label.setText(text)

    def update_unresolved_errors(self, count):
        """'None unresolved' / 'N unresolved': the same count as the Dashboard's /kiosk."""
        self.unresolved_errors_label.setText(f"{count} unresolved" if count else "None unresolved")
        tint = COLORS["danger"] if count else COLORS["success"]
        self.unresolved_errors_label.setStyleSheet(
            f"color: {tint}; font-size: {FONT['size_md']}px; font-weight: 700;"
        )

    def update_printer_status(self, text, level):
        """Printer status from CUPS, tinted by level: 'success' | 'warning' | 'error'."""
        tint = {"success": COLORS["success"], "warning": COLORS["warning"]}.get(level, COLORS["danger"])
        self.printer_status_label.setText(text)
        self.printer_status_label.setStyleSheet(
            f"color: {tint}; font-size: {FONT['size_md']}px; font-weight: 700;"
        )

    def update_paper_count_display(self, count):
        """Updates the paper count label, tinted by remaining level."""
        self.paper_count_label.setText(str(count))
        tint = severity_color(count, PAPER_WARN, PAPER_CRIT)
        self.paper_count_label.setStyleSheet(
            f"color: {tint}; font-size: {FONT['size_lg']}px; font-weight: 700;"
        )

    def update_coin_count_display(self, coin_1_count, coin_5_count):
        """Updates both coin count labels, tinted by remaining level."""
        for label, value in ((self.coin_1_label, coin_1_count), (self.coin_5_label, coin_5_count)):
            label.setText(str(value))
            tint = severity_color(value, COIN_WARN, COIN_CRIT)
            label.setStyleSheet(
                f"color: {tint}; font-size: {FONT['size_lg']}px; font-weight: 700;"
            )

    def update_cmyk_display(self, cyan, magenta, yellow, black):
        """Updates the CMYK input fields with current values."""
        self.cyan_input.setText(f"{cyan:.1f}")
        self.magenta_input.setText(f"{magenta:.1f}")
        self.yellow_input.setText(f"{yellow:.1f}")
        self.black_input.setText(f"{black:.1f}")
        self._update_cmyk_styling(cyan, magenta, yellow, black)

    def _update_cmyk_styling(self, cyan, magenta, yellow, black):
        """Colours each ink field's border by remaining level."""
        for field, level in (
            (self.cyan_input, cyan), (self.magenta_input, magenta),
            (self.yellow_input, yellow), (self.black_input, black),
        ):
            tint = severity_color(level, INK_WARN, INK_CRIT)
            field.setStyleSheet(INPUT_QSS + f"QLineEdit {{ border-color: {tint}; }}")

    # --------------------------------------------------------------- view -> model

    def _update_cmyk_levels(self):
        """Reads the four fields, validates, and emits update_cmyk_clicked."""
        try:
            cyan = float(self.cyan_input.text()) if self.cyan_input.text() else 0.0
            magenta = float(self.magenta_input.text()) if self.magenta_input.text() else 0.0
            yellow = float(self.yellow_input.text()) if self.yellow_input.text() else 0.0
            black = float(self.black_input.text()) if self.black_input.text() else 0.0

            if not (0.0 <= cyan <= 100.0 and 0.0 <= magenta <= 100.0 and
                    0.0 <= yellow <= 100.0 and 0.0 <= black <= 100.0):
                self.show_message_box("Invalid Input", "CMYK values must be between 0.0 and 100.0")
                return

            self.update_cmyk_clicked.emit(cyan, magenta, yellow, black)
        except ValueError:
            self.show_message_box("Invalid Input", "Please enter valid decimal numbers for CMYK levels")

    def update_owed_payments(self, count, total):
        self.owed_button.setText(f"Owed payments ({count}, ₱{total})" if count else "Owed payments")
        self.owed_button.setVisible(bool(count))

    def ask_settle_owed(self, row, vouchers_enabled=True):
        """One Interrupted Payment: 'voucher', 'cash', or None to leave it owed."""
        when = row['interrupted_at']
        during = "printing" if row['stage'] == 'printing' else "a payment"
        printed = printed_summary(row)
        text = (
            f"The kiosk lost power during {during} at {str(when)[:16]}.\n\n"
            f"Owed to the customer: ₱{row['amount_owed']}\n"
            f"Cash put in: ₱{row['cash_received']:g}   Vouchers applied: ₱{row['voucher_applied']:g}   "
            f"Change given: ₱{row['change_dispensed']:g}\n"
            f"Ref {row['payment_ref'][:8]}\n\n"
            + (f"{printed}\n\n" if printed else "")
            + "Only settle it for the customer who paid: check what they say they paid, and when."
        )
        box = MessageDialog(self, "Owed payment", text)
        box.add_button("Not now", cancel=True)
        # Vouchers paid part of it: only a Voucher may give that part back (ADR 0014)
        cash_ok = cash_refund_allowed(row)
        cash_button = box.add_button("Refunded in cash") if cash_ok else None
        voucher_button = (box.add_button("Issue voucher", primary=True)
                          if vouchers_enabled or not cash_ok else None)
        box.exec_()
        clicked = box.clicked_button()
        if voucher_button is not None and clicked is voucher_button:
            return 'voucher'
        if cash_button is not None and clicked is cash_button:
            return 'cash'
        return None

    def update_hoppers_state(self, switched_off: bool):
        if not hasattr(self, 'hoppers_toggle_button'):
            return  # no hoppers fitted: nothing to switch
        self.hoppers_state_label.setText("Change: Vouchers only (hoppers off)" if switched_off
                                         else "Change: coins")
        self.hoppers_toggle_button.setText("Switch hoppers on" if switched_off else "Switch hoppers off")

    def confirm_switch_hoppers_off(self) -> bool:
        box = MessageDialog(
            self, "Switch hoppers off",
            "Switch the change hoppers off?\n\nNo coins will be paid out: all change will be "
            "given as a Voucher until you switch them back on here.")
        box.add_button("Cancel", cancel=True)
        off_button = box.add_button("Switch off", primary=True)
        box.exec_()
        return box.clicked_button() is off_button

    def confirm_collect_cash(self, items, total) -> bool:
        """The collection confirmation: every denomination with its count, the
        total, and what zeroing means. True only if the operator confirms."""
        lines = [
            f"₱{i['denomination']:g} {'bills' if i['type'] == 'bill' else 'coins'}: {i['count']}"
            for i in items
        ]
        text = (
            "Record these counts and set every count to 0?\n\n"
            + "\n".join(lines)
            + f"\n\nTotal: ₱{total:,.2f}"
            + ("\n\nCoin counts are what is in the machine now, including the hoppers' stock. "
               "With the coins at 0 the kiosk gives no change until you enter the hopper "
               "counts after refilling." if get_config().change_hoppers else "")
        )
        box = MessageDialog(self, "Collect cash", text)
        box.add_button("Cancel", cancel=True)
        collect_button = box.add_button("Collect", primary=True)
        box.exec_()
        return box.clicked_button() is collect_button

    def show_message_box(self, title: str, text: str):
        dialogs.warning(self, title, text)
