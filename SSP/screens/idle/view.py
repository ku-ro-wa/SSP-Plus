# screens/idle/view.py

from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame)
from PyQt5.QtCore import Qt, pyqtSignal

from config import get_config
from managers.denominations import PESO
from managers.voucher_manager import MSG_UNGIVEN_CHANGE
from ui.dialogs import MessageDialog
from ui.icons import icon
from ui.theme import COLORS, FONT
from ui.widgets import Header, LowChangeBanner, READER_HINT_NO_KEYPAD, ReaderHint, SecondaryButton, StatusBanner


# Shown for a while after a power cut or crash, the same whether or not anything
# is owed: whoever is at the kiosk may not be the customer who paid (ADR 0011).
RESTART_NOTICE = ("The kiosk restarted unexpectedly. If you were paying when it went off, "
                  "please contact the attendant.")


class IdleScreenView(QWidget):
    """The user interface for the Idle Screen. Contains no logic."""
    screen_touched = pyqtSignal(object)  # Emits mouse event
    admin_button_clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setup_ui()

    def setup_ui(self):
        """Sets up the user interface components."""
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        outer_layout.addWidget(Header())

        content = QFrame()
        content.setStyleSheet(f"background-color: {COLORS['bg']};")
        frame_layout = QVBoxLayout(content)
        frame_layout.setContentsMargins(50, 50, 50, 30)
        frame_layout.setSpacing(10)
        outer_layout.addWidget(content, 1)

        # --- "Touch to Start" Label ---
        self.touch_to_start_label = QLabel("Touch Screen to Start")
        self.touch_to_start_label.setAlignment(Qt.AlignCenter)
        self.touch_to_start_label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: {FONT['size_display']}px; "
            f"font-weight: 700; padding: 20px;"
        )

        # --- Supported Formats Label ---
        config = get_config()
        self.bottom_info = QLabel(
            f"PDF files only  \u00b7  B&W {PESO}{config.black_and_white_price:g} a page, "
            f"color {PESO}{config.color_price:g} a page")
        self.bottom_info.setAlignment(Qt.AlignCenter)
        self.bottom_info.setStyleSheet(
            f"color: {COLORS['text_secondary']}; font-size: {FONT['size_md']}px;"
        )

        self.reader_hint = ReaderHint(text=READER_HINT_NO_KEYPAD)
        self.status_banner = StatusBanner()
        self.low_change_banner = LowChangeBanner()

        # --- Layout Adjustments for Centering ---
        frame_layout.addStretch(2)
        frame_layout.addWidget(self.touch_to_start_label)
        frame_layout.addWidget(self.bottom_info)
        frame_layout.addSpacing(16)
        frame_layout.addWidget(self.reader_hint)
        frame_layout.addWidget(self.status_banner)
        frame_layout.addWidget(self.low_change_banner)
        frame_layout.addStretch(2)

        # --- Admin Button ---
        self.admin_button = SecondaryButton("Admin")
        self.admin_button.setIcon(icon('admin'))
        self.admin_button.setFixedSize(100, 36)
        self.admin_button.clicked.connect(self.admin_button_clicked.emit)

        admin_layout = QHBoxLayout()
        admin_layout.addStretch(1)
        admin_layout.addWidget(self.admin_button)
        frame_layout.addLayout(admin_layout)

    def mousePressEvent(self, event):
        """Handles mouse press events and emits signal."""
        self.screen_touched.emit(event)

    def show_status(self, message, is_error=True):
        self.status_banner.show_message(message, variant="error" if is_error else "success")

    def show_restart_notice(self):
        self.status_banner.show_message(RESTART_NOTICE, variant="warning")

    def set_change_low(self, low):
        self.low_change_banner.set_low(low)

    def confirm_low_change(self):
        """Modal "Continue anyway / Cancel" prompt. Returns True to continue."""
        dialog = MessageDialog(self, "Low on change",
                               f"This kiosk is low on change right now. {MSG_UNGIVEN_CHANGE}")
        dialog.add_button("Cancel", cancel=True)
        continue_button = dialog.add_button("Continue anyway", primary=True)
        dialog.exec_()
        return dialog.clicked_button() is continue_button

    def get_admin_button_geometry(self):
        """Returns the geometry of the admin button for touch validation."""
        return self.admin_button.geometry()
