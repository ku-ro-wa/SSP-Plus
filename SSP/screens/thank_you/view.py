from PyQt5.QtWidgets import QWidget, QVBoxLayout, QLabel, QHBoxLayout
from PyQt5.QtCore import Qt, pyqtSignal

from ui.theme import COLORS, FONT
from ui.flow import PRINT
from ui.widgets import DangerButton, Header, SecondaryButton


class ThankYouScreenView(QWidget):
    """View for the Thank You screen - handles UI components and presentation."""

    # Signals for user interactions
    admin_override_clicked = pyqtSignal()
    cancel_printing_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()

    def setup_ui(self):
        """Sets up the user interface for the screen."""
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # Nothing is printing while an error shows, so the bar is hidden then (see
        # show_admin_override_button, which every error state calls)
        self.header = Header(step=PRINT)
        self.main_layout.addWidget(self.header)

        body = QWidget()
        body.setStyleSheet(f"background-color: {COLORS['bg']};")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(60, 40, 60, 40)
        body_layout.setAlignment(Qt.AlignCenter)
        self.main_layout.addWidget(body, 1)

        self.status_label = QLabel("Thank you for printing with us")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: {FONT['size_display']}px; font-weight: 700;"
        )

        self.subtitle_label = QLabel("You may now remove your USB")
        self.subtitle_label.setAlignment(Qt.AlignCenter)
        # Must wrap: the no-paper refill hint is one long line, and a label that can't wrap
        # widens the whole window, pushing every screen past both panel edges.
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setStyleSheet(
            f"color: {COLORS['text_secondary']}; font-size: {FONT['size_xl']}px;"
        )

        # --- Admin Override Button (hidden by default, shown for errors) ---
        self.admin_override_button = DangerButton("Admin Override")
        self.admin_override_button.setMinimumHeight(50)
        self.admin_override_button.setMaximumWidth(240)
        self.admin_override_button.clicked.connect(self.admin_override_clicked.emit)
        self.admin_override_button.hide()

        # --- Cancel printing (ADR 0013): while a job prints, until its last sheet ---
        self.cancel_printing_button = SecondaryButton("Cancel printing")
        self.cancel_printing_button.setMinimumHeight(56)
        self.cancel_printing_button.setMinimumWidth(240)
        self.cancel_printing_button.clicked.connect(self.cancel_printing_clicked.emit)
        self.cancel_printing_button.hide()

        button_layout = QHBoxLayout()
        button_layout.addStretch()
        button_layout.addWidget(self.admin_override_button)
        button_layout.addWidget(self.cancel_printing_button)
        button_layout.addStretch()

        body_layout.addStretch(1)
        body_layout.addWidget(self.status_label)
        body_layout.addWidget(self.subtitle_label)
        body_layout.addSpacing(40)
        body_layout.addLayout(button_layout)
        body_layout.addStretch(1)

    def update_status(self, status_text, subtitle_text, status_style):
        """Updates the status and subtitle labels with the provided text and style."""
        self.status_label.setText(status_text)
        self.status_label.setStyleSheet(status_style)
        self.subtitle_label.setText(subtitle_text)

    def show_admin_override_button(self):
        """Shows the admin override button (an error is showing, so the step bar goes)."""
        self.admin_override_button.show()
        self.header.set_step_visible(False)

    def hide_admin_override_button(self):
        """Hides the admin override button; the step bar is back."""
        self.admin_override_button.hide()
        self.header.set_step_visible(True)

    def set_cancel_printing_visible(self, visible):
        self.cancel_printing_button.setVisible(visible)
