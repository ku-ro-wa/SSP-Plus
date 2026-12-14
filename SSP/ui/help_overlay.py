# ui/help_overlay.py
"""The Help overlay: a screen's help text (ui/help_text.py) in an OverlayDialog.

Opened by main_app.open_help() from a header's Help button or the homepage's "How it
works", the way the voucher balance popup opens: over the screen it was opened on, not a
screen of its own. It isn't modal in the exec_() sense, so the kiosk keeps running under
it. Rules:

  - Any show_screen() closes it (main_app), so it can't be left open behind a navigation.
  - While it is open the screen's inactivity timeout can't expire, through the screen's own
    TimeoutPolicy.busy (hold_timeout below), except on payment and buy_credit: cash is in play there, so its
    normal timeout and "Still there?" prompt carry on.
"""

from dataclasses import replace
from html import escape

from PyQt5.QtCore import QObject, Qt
from PyQt5.QtWidgets import QLabel, QPushButton

from ui.dialogs import DIALOG_BUTTON_HEIGHT, OverlayDialog
from ui.help_text import HELP, help_facts, render_help
from ui.theme import COLORS, FONT, RADIUS

CARD_WIDTH = 720

# The one screen whose timeout keeps running while Help is open.
TIMEOUT_KEEPS_RUNNING_ON = ("payment", "buy_credit")

_CLOSE_QSS = f"""
QPushButton {{
    background-color: {COLORS["primary"]}; color: {COLORS["bg"]};
    font-size: {FONT["size_md"]}px; font-weight: 600;
    border: none; border-radius: {RADIUS["md"]}px; padding: 0 20px;
}}
QPushButton:pressed {{ background-color: {COLORS["primary_pressed"]}; }}
"""


class HelpOverlay(OverlayDialog):
    """Title, the help lines and a Close button on the dimmed overlay."""

    def __init__(self, parent, entry):
        super().__init__(parent, card_width=CARD_WIDTH)
        self.key = None
        self.entry = entry

        self.title_label = QLabel(entry.title)
        self.title_label.setWordWrap(True)
        self.title_label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: {FONT['size_xl']}px; font-weight: 700;")
        self.card_layout.addWidget(self.title_label)

        self.body_label = QLabel(self._html(entry))
        self.body_label.setTextFormat(Qt.RichText)
        self.body_label.setWordWrap(True)
        self.body_label.setStyleSheet(f"color: {COLORS['text']}; font-size: {FONT['size_md']}px;")
        self.card_layout.addWidget(self.body_label)

        self.notes_label = QLabel("\n".join(entry.notes))
        self.notes_label.setTextFormat(Qt.PlainText)
        self.notes_label.setWordWrap(True)
        self.notes_label.setStyleSheet(
            f"color: {COLORS['text_secondary']}; font-size: {FONT['size_md']}px; font-weight: 600;")
        self.notes_label.setVisible(bool(entry.notes))
        self.card_layout.addWidget(self.notes_label)

        self.card_layout.addSpacing(8)
        self.close_button = QPushButton("Close")
        self.close_button.setMinimumHeight(DIALOG_BUTTON_HEIGHT)
        self.close_button.setFocusPolicy(Qt.NoFocus)
        self.close_button.setCursor(Qt.PointingHandCursor)
        self.close_button.setStyleSheet(_CLOSE_QSS)
        self.close_button.clicked.connect(self.reject)
        self.card_layout.addWidget(self.close_button)

    @staticmethod
    def _html(entry):
        tag = "ol" if entry.numbered else "ul"
        items = "".join(f'<li style="margin-top:4px; margin-bottom:4px;">{escape(line)}</li>'
                        for line in entry.lines)
        return f'<{tag} style="margin-left:0px; -qt-list-indent:1;">{items}</{tag}>'

    def text(self):
        """Everything the overlay shows, as one string (for tests)."""
        parts = [self.title_label.text()] + list(self.entry.lines) + list(self.entry.notes)
        return "\n".join(parts)


class HelpPopup(QObject):
    """main_app's one help overlay: open(key) shows `key`'s text, close() hides it.
    `host` is the app window the overlay is drawn in."""

    def __init__(self, host, db_manager_getter=None):
        super().__init__(host)
        self.host = host
        self._db_getter = db_manager_getter or (lambda: None)
        self._overlay = None
        self.key = None

    @property
    def is_open(self) -> bool:
        return self._overlay is not None

    def open(self, key):
        """Show the help for `key` (a HELP key) over the current screen."""
        if key not in HELP:
            print(f"\u26a0\ufe0f No help text for '{key}'")
            return
        self.close()
        try:
            db = self._db_getter()
        except Exception:
            db = None
        overlay = HelpOverlay(self.host, render_help(key, help_facts(db)))
        overlay.key = key
        overlay.finished.connect(lambda _result, o=overlay: self._on_finished(o))
        self._overlay = overlay
        self.key = key
        overlay.open()

    def close(self):
        if self._overlay is not None:
            self._overlay.reject()  # -> _on_finished

    def _on_finished(self, overlay):
        if self._overlay is overlay:
            self._overlay = None
            self.key = None

    def overlay(self):
        return self._overlay

    def hold_timeout(self, screen_name, policy):
        """`policy` with Help counted as "busy", so the screen can't expire while Help is
        open (the countdown starts over when it closes). Payment's is left alone."""
        if policy is None or screen_name in TIMEOUT_KEEPS_RUNNING_ON:
            return policy
        inner = policy.busy
        return replace(policy, busy=lambda: self.is_open or (inner is not None and inner()))
