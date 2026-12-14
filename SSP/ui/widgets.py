# ui/widgets.py
"""Shared, presentation-only widgets used by view.py files across screens.

No imports from managers/, database/, or any model — these are part of the
view layer, just factored out of per-screen duplication.
"""

from PyQt5.QtCore import QRegularExpression, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QRegularExpressionValidator
from PyQt5.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget,
)

from config import get_config
from managers.voucher_manager import MSG_UNGIVEN_CHANGE, typed_code
from ui.flow import STEPS
from ui.icons import icon, icon_path, svg_widget
from ui.qr import qr_pixmap
from ui.theme import (
    CARD_QSS, CHIP_HEIGHT, COLORS, DANGER_BUTTON_QSS, FONT, HEADER_QSS, PRIMARY_BUTTON_QSS, RADIUS,
    SECONDARY_BUTTON_QSS, chip_qss, status_banner_qss,
)


class LogoMark(QFrame):
    """Small square brand tile, styled after Notion's icon-tile pattern."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(38, 38)
        # Inverted against the green header: white tile, charcoal lettering, soft shadow.
        self.setStyleSheet(
            f"background-color: {COLORS['bg']}; border-radius: {RADIUS['sm']}px; "
            f"border: none;"
        )
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(8)
        shadow.setOffset(0, 2)
        shadow.setColor(QColor(0, 0, 0, 70))
        self.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        mark_label = QLabel("AIO")
        mark_label.setAlignment(Qt.AlignCenter)
        mark_label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: 10px; font-weight: 700; "
            f"background: transparent; border: none;"
        )
        layout.addWidget(mark_label)


# The "Remaining Time" chip (main_app.global_timer_label) floats over the header's right
# end, about 225px wide (plus its 28px margin). A header with a Help button keeps that clear.
TIMER_CHIP_RESERVE = 260


class StepBar(QWidget):
    """"1 Choose file > 2 Options > 3 Pay > 4 Print" with `current` highlighted, drawn for
    the green header. Only shows where the customer is: it takes no taps."""

    def __init__(self, current: int, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.current = current
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.labels = []
        for number, name in enumerate(STEPS, start=1):
            if number > 1:
                separator = QLabel("\u203a")  # ›
                separator.setStyleSheet(
                    f"color: {COLORS['bg']}; font-size: {FONT['size_md']}px; font-weight: 600; padding: 0 4px;")
                layout.addWidget(separator, 0, Qt.AlignVCenter)
            label = QLabel(f"{number}  {name}")
            if number == current:
                label.setStyleSheet(
                    f"QLabel {{ background-color: {COLORS['bg']}; color: {COLORS['header']}; "
                    f"font-size: {FONT['size_sm']}px; font-weight: 700; "
                    f"border-radius: {RADIUS['md']}px; padding: 5px 12px; }}")
            else:
                label.setStyleSheet(
                    f"QLabel {{ color: {COLORS['bg']}; font-size: {FONT['size_sm']}px; "
                    f"font-weight: 600; padding: 5px 12px; }}")  # same padding: nothing shifts
            layout.addWidget(label, 0, Qt.AlignVCenter)  # a pill, not the header's full height
            self.labels.append(label)

    def current_text(self) -> str:
        return self.labels[self.current - 1].text()


def add_chip_shadow(widget):
    """The soft shadow a header chip carries (the "Remaining Time" pill and Help)."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(8)
    shadow.setOffset(0, 2)
    shadow.setColor(QColor(0, 0, 0, 70))
    widget.setGraphicsEffect(shadow)


class HelpButton(QPushButton):
    """The header's "? Help" button: the same white chip as the "Remaining Time" pill
    (ui/theme.py chip_qss, same height and shadow), so the two read as a pair on the green header."""

    def __init__(self, parent=None):
        super().__init__("?  Help", parent)
        self.setObjectName("HelpButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedHeight(CHIP_HEIGHT)
        self.setMinimumWidth(110)
        self.setStyleSheet(
            chip_qss("QPushButton#HelpButton")
            + f"QPushButton#HelpButton:pressed {{ background-color: {COLORS['bg_subtle']}; }}")
        add_chip_shadow(self)


class Header(QFrame):
    """App brand header: logo mark + wordmark, consistent across every screen.
    Replaces the graphic banner baked into each screen's legacy background image.

    `step` (1-4, ui/flow.py) adds the step bar after the wordmark. `help_key` adds a Help
    button at the right end and emits help_requested(help_key) when it's tapped; main_app
    connects every header's signal to the help overlay (ui/help_text.py has the text).
    Both live in the existing 72px row, so no screen gets taller."""

    help_requested = pyqtSignal(str)

    def __init__(self, parent=None, step=None, help_key=None):
        super().__init__(parent)
        self.setObjectName("Header")
        self.setStyleSheet(HEADER_QSS)
        self.setFixedHeight(72)
        self.step = step
        self.help_key = help_key
        self.step_bar = None
        self.help_button = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(28, 0, 28, 0)
        layout.setSpacing(12)

        layout.addWidget(LogoMark())

        wordmark_label = QLabel("AIO SPARK")
        wordmark_label.setStyleSheet(
            f"color: {COLORS['bg']}; font-size: {FONT['size_xl']}px; font-weight: 700; "
            f"letter-spacing: 0.5px;"
        )
        layout.addWidget(wordmark_label)
        if step is not None:
            layout.addSpacing(40)
            self.step_bar = StepBar(step)
            layout.addWidget(self.step_bar)
        layout.addStretch()
        if help_key is not None:
            self.help_button = HelpButton()
            self.help_button.clicked.connect(lambda: self.help_requested.emit(self.help_key))
            layout.addWidget(self.help_button)
            layout.addSpacing(TIMER_CHIP_RESERVE)

    def set_step_visible(self, visible: bool):
        """Hide or show the step bar (thank_you hides it while it shows an error)."""
        if self.step_bar is not None:
            self.step_bar.setVisible(visible)


class CaptionedQr(QWidget):
    """A QR image with a short caption under it, such as "1. Join Wi-Fi". Hide the
    whole widget to drop both."""

    def __init__(self, caption, size=160, parent=None):
        super().__init__(parent)
        self._size = size
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.image = QLabel("")
        self.image.setAlignment(Qt.AlignCenter)
        self.caption = QLabel(caption)
        self.caption.setAlignment(Qt.AlignCenter)
        self.caption.setStyleSheet(
            f"color: {COLORS['text_secondary']}; font-size: {FONT['size_sm']}px; font-weight: 600;")
        layout.addWidget(self.image)
        layout.addWidget(self.caption)

    def set_data(self, data):
        self.image.setPixmap(qr_pixmap(data, size=self._size))


class Card(QFrame):
    """Reusable clickable card. Replaces the MethodCard/ClickableCard pattern
    duplicated across homepage/wifi/scanner/email views."""

    clicked = pyqtSignal(str)

    def set_description(self, text: str):
        self._desc_label.setText(text)

    def __init__(self, key: str, title: str, description: str, icon_name: str = None,
                 extra_widget=None, parent=None):
        super().__init__(parent)
        self._key = key
        self.setObjectName("Card")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(CARD_QSS)
        self.setFixedSize(340, 200)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 2)
        shadow.setColor(QColor(0, 0, 0, 30))
        self.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(6)
        # Stretches, not layout.setAlignment(): an aligned layout sizes wrapped labels by
        # their sizeHint, which cuts off a third line of description.
        layout.addStretch()

        if icon_name:
            icon = svg_widget(icon_name, size=(32, 32))
            layout.addWidget(icon, alignment=Qt.AlignCenter)
            layout.addSpacing(4)

        title_label = QLabel(title)
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setWordWrap(True)
        title_label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: {FONT['size_lg']}px; font-weight: 600;"
        )

        desc_label = QLabel(description)
        self._desc_label = desc_label
        desc_label.setAlignment(Qt.AlignCenter)
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet(
            f"color: {COLORS['text_secondary']}; font-size: {FONT['size_sm']}px;"
        )

        layout.addWidget(title_label)
        layout.addWidget(desc_label)

        if extra_widget:
            layout.addSpacing(4)
            layout.addWidget(extra_widget)
        layout.addStretch()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self._key)
        super().mousePressEvent(event)


class PrimaryButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("PrimaryButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(PRIMARY_BUTTON_QSS)


class SecondaryButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("SecondaryButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(SECONDARY_BUTTON_QSS)


class BackButton(SecondaryButton):
    """Neutral-styled back/cancel navigation button. Reserves red/danger styling
    for actual errors, not plain navigation."""

    def __init__(self, text: str = "Back", parent=None):
        super().__init__(text, parent)
        self.setIcon(icon('back'))


# The touchscreen registers taps poorly near its edges, so the Back/Continue buttons
# in a screen's corners are bigger than ordinary buttons and kept in from the edge.
NAV_BUTTON_HEIGHT = 56
NAV_BUTTON_MIN_WIDTH = 200
NAV_EDGE_INSET = 16  # on top of the screen's own margins


def nav_button(button):
    """Size `button` as a corner navigation button (bigger touch target and text)."""
    button.setFixedHeight(NAV_BUTTON_HEIGHT)
    button.setMinimumWidth(NAV_BUTTON_MIN_WIDTH)
    button.setStyleSheet(
        button.styleSheet()
        + f"QPushButton#{button.objectName()} {{ font-size: {FONT['size_md']}px; font-weight: 600; }}"
    )
    return button


def nav_row(left=None, *right):
    """A screen's bottom row: `left` in the bottom-left corner, `right` buttons in the
    bottom-right, all sized by nav_button() and inset from the screen edges."""
    row = QHBoxLayout()
    row.setContentsMargins(NAV_EDGE_INSET, 0, NAV_EDGE_INSET, NAV_EDGE_INSET)
    row.setSpacing(12)
    if left is not None:
        row.addWidget(nav_button(left), 0, Qt.AlignLeft)
    row.addStretch()
    for button in right:
        row.addWidget(nav_button(button))
    return row


class DangerButton(QPushButton):
    """Filled red button for genuinely destructive / override actions only.
    Same footprint as PrimaryButton."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("DangerButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(DANGER_BUTTON_QSS)


class ElidedLabel(QLabel):
    """One line that shortens with "…" to fit, instead of widening its row. A file name
    as a heading: an uploaded name can be any length, and a label that asks for its full
    width widens the window, which clips every screen (the window takes the largest
    minimum size of any screen). The full text is the tooltip and full_text()."""

    def __init__(self, text="", parent=None, mode=Qt.ElideMiddle):
        super().__init__(parent)
        self._full = ""
        self._mode = mode
        self.setText(text)

    def setText(self, text):
        self._full = text
        self.setToolTip(text)
        self._elide()

    def full_text(self):
        return self._full

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setWidth(self.fontMetrics().horizontalAdvance("…") * 8)
        return hint

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setWidth(self.fontMetrics().horizontalAdvance(self._full) + 4)
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        shown = self.fontMetrics().elidedText(self._full, self._mode, max(self.width(), 1))
        if shown != self.text():
            super().setText(shown)


READER_HINT = "Hold your QR code up to the reader, or type your code."
# Idle and the homepage have no keypad: a typed code goes in on the Wi-Fi or Email screen
READER_HINT_NO_KEYPAD = "Already uploaded? Hold your QR code up to the reader, or open Wi-Fi or Email to type the code."


class ReaderHint(QLabel):
    """The kiosk QR reader's one-line hint, shown on idle, the homepage and both code screens.
    Hidden when QR_READER_PORT is blank: with no reader, nothing reads the QR code it asks for."""

    def __init__(self, parent=None, text=READER_HINT):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {FONT['size_md']}px; font-weight: 600;")
        if not get_config().qr_reader_port:
            self.hide()  # only ever hide: showing an unparented label opens it as a window


class StatusBanner(QFrame):
    """Color-coded status message with an icon, replacing ad hoc status QLabels
    duplicated across screens. Hidden when there's no message to show."""

    _ICON_BY_VARIANT = {"success": "check", "warning": "alert-triangle", "error": "alert-triangle"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("StatusBanner")
        self.setStyleSheet(status_banner_qss("error"))
        self.setVisible(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        self._icon = svg_widget("alert-triangle", size=(16, 16))
        layout.addWidget(self._icon)

        self._label = QLabel("")
        self._label.setWordWrap(True)
        layout.addWidget(self._label, 1)

    def show_message(self, message: str, variant: str = "error"):
        """variant: 'success' | 'warning' | 'error' | 'info'. Empty message hides the banner.
        'info' has no icon: a warning triangle on a price or a tip read as something wrong."""
        if not message:
            self.setVisible(False)
            return
        self.setStyleSheet(status_banner_qss(variant))
        icon_name = self._ICON_BY_VARIANT.get(variant)
        if icon_name:
            self._icon.load(icon_path(icon_name))
        self._icon.setVisible(bool(icon_name))
        self._label.setText(message)
        self.setVisible(True)


LOW_CHANGE_MESSAGE = f"This kiosk is low on change. Please pay the exact amount if you can. {MSG_UNGIVEN_CHANGE}"


class LowChangeBanner(StatusBanner):
    """Warning shown on idle and the homepage while the kiosk's max dispensable change is
    below the 'low_change_warning_threshold' setting."""

    def set_low(self, low: bool):
        self.show_message(LOW_CHANGE_MESSAGE if low else "", variant="warning")


BACKSPACE_KEY = "\u232b"  # ⌫


class CodeKeypad(QWidget):
    """On-screen keypad that types into a QLineEdit, for kiosk code entry
    (the touchscreen has no physical or OS keyboard). `target` is the entry,
    or a callable returning the entry to type into (None types nowhere).
    `keys` is the set of characters offered, laid out `columns` per row with a
    backspace key last unless `keys` places BACKSPACE_KEY itself. A `submit`
    button, if given, takes the cell after the last key.
    Emits `pressed` on every key so the screen can reset its timeout."""

    pressed = pyqtSignal()

    def __init__(self, target, keys: str, columns: int = 11, key_size: int = 48, submit=None, parent=None):
        super().__init__(parent)
        self._target = target
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        values = list(keys) if BACKSPACE_KEY in keys else list(keys) + [BACKSPACE_KEY]
        self.key_buttons = {}
        for i, value in enumerate(values):
            button = SecondaryButton(value)
            button.setMinimumSize(key_size, key_size)
            button.setFocusPolicy(Qt.NoFocus)  # keep the cursor in the target entry
            button.clicked.connect(lambda _, v=value: self._press(v))
            layout.addWidget(button, i // columns, i % columns)
            self.key_buttons[value] = button
        if submit is not None:
            submit.setMinimumSize(key_size, key_size)
            submit.setFocusPolicy(Qt.NoFocus)
            layout.addWidget(submit, len(values) // columns, len(values) % columns)

    def _press(self, value):
        target = self._target() if callable(self._target) else self._target
        if target is None:
            return
        if value == BACKSPACE_KEY:
            target.backspace()
        else:
            target.insert(value)
        self.pressed.emit()


class VoucherCodeInput(QLineEdit):
    """Voucher code entry for the payment screen and the balance popup. Holds at most the
    code's 8 characters and shows them as XXXX-XXXX (the hyphen is added, there is no
    key for it), so a customer can't type past the end of a code."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._formatting = False
        self.textChanged.connect(self._reformat)

    def _reformat(self, text):
        if self._formatting:
            return
        shown = typed_code(text)
        if shown != text:
            self._formatting = True
            try:
                self.setText(shown)  # cursor goes to the end, where the keypad types
            finally:
                self._formatting = False


class OtpEntryPanel(QWidget):
    """The wifi/email screens' 6-digit code entry: a field over a phone-style
    keypad whose last key is Send. Emits `submitted` with the field's text
    (Send or Enter) and `activity` on every key, for the screen's timeout."""

    submitted = pyqtSignal(str)
    activity = pyqtSignal()

    KEY_SIZE = 72

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        title = QLabel("Enter your code")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"color: {COLORS['text']}; font-size: {FONT['size_lg']}px; font-weight: 700;")

        self.input = QLineEdit()
        self.input.setPlaceholderText("6-digit code")
        self.input.setMaxLength(6)
        # Not QIntValidator: a code may start with 0
        self.input.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{0,6}")))
        self.input.setAlignment(Qt.AlignCenter)
        self.input.setStyleSheet(
            f"QLineEdit {{ border: 1px solid {COLORS['border_strong']}; border-radius: 6px; padding: 8px; "
            f"font-size: {FONT['size_xl']}px; font-weight: 700; color: {COLORS['text']}; }}"
            f"QLineEdit:focus {{ border: 1px solid {COLORS['primary']}; }}"
            f"QLineEdit:disabled {{ color: {COLORS['text_muted']}; "
            f"border-color: {COLORS['border']}; background-color: {COLORS['bg_subtle']}; }}"
        )
        self.input.returnPressed.connect(self._submit)

        self.send_button = PrimaryButton("Send")
        self.send_button.clicked.connect(self._submit)

        self.keypad = CodeKeypad(
            self.input, "123456789" + BACKSPACE_KEY + "0", columns=3,
            key_size=self.KEY_SIZE, submit=self.send_button,
        )
        self.keypad.pressed.connect(self.activity.emit)
        self.input.setFixedWidth(self.keypad.sizeHint().width())

        layout.addWidget(title)
        layout.addWidget(self.input, alignment=Qt.AlignCenter)
        layout.addWidget(self.keypad, alignment=Qt.AlignCenter)

    def _submit(self):
        self.submitted.emit(self.input.text())

    def set_locked(self, locked):
        """Disable the whole panel while a typed-code lockout is running.
        The field, the keypad and Send all go dead, so nothing can be typed or
        submitted; the screen's status banner carries the countdown."""
        self.input.setEnabled(not locked)
        self.send_button.setEnabled(not locked)
        for button in self.keypad.key_buttons.values():
            button.setEnabled(not locked)

    def clear(self):
        self.input.clear()
