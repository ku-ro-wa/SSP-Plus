# ui/guide_dialog.py
#
# The operator guide on the touchscreen: Kiosk Admin's Guide button opens this overlay
# with the same docs/guides/operator.md the Admin Dashboard's /guide page renders, so
# there is one text to keep current. An overlay, not a window (ui/dialogs.py), and the
# text scrolls by dragging it (ui/touch_scroll.py) since the panel has no wheel.

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QPushButton

from managers.operator_guide import MISSING_MESSAGE, guide_text
from ui.dialogs import DIALOG_BUTTON_HEIGHT, OverlayDialog
from ui.theme import COLORS, FONT, RADIUS
from ui.touch_scroll import DragTextBrowser

CARD_WIDTH = 1100
BROWSER_HEIGHT = 540  # 800 logical px is the panel: title + text + Close must fit


class GuideDialog(OverlayDialog):
    """The operator guide, scrollable, with a Close button."""

    def __init__(self, parent=None):
        super().__init__(parent, card_width=CARD_WIDTH)

        # No card title: the guide's own first line is its heading, and the file is the
        # only title there is (a missing file says so in one line, which is enough).
        self.browser = DragTextBrowser()
        self.browser.setFixedHeight(BROWSER_HEIGHT)
        self.browser.setStyleSheet(
            self.browser.styleSheet()
            + f"""
QTextBrowser {{
    background-color: {COLORS['bg']};
    border: 1px solid {COLORS['border']};
    border-radius: {RADIUS['md']}px;
    padding: 6px 10px;
}}
"""
        )
        font = self.browser.font()
        font.setPixelSize(FONT["size_sm"])
        self.browser.document().setDefaultFont(font)
        self.browser.document().setDefaultStyleSheet(
            f"h1 {{ font-size: {FONT['size_xl']}px; }}"
            f"h2 {{ font-size: {FONT['size_lg']}px; margin-top: 12px; }}"
            f"h3 {{ font-size: {FONT['size_md']}px; margin-top: 8px; }}"
            "table { border-collapse: collapse; }"
            f"th, td {{ border: 1px solid {COLORS['border_strong']}; padding: 4px; }}"
        )
        self.show_guide(guide_text())
        self.card_layout.addWidget(self.browser)

        self.close_button = QPushButton("Close")
        self.close_button.setMinimumHeight(DIALOG_BUTTON_HEIGHT)
        self.close_button.setFocusPolicy(Qt.NoFocus)
        self.close_button.setStyleSheet(
            f"""
QPushButton {{
    background-color: {COLORS['primary']}; color: {COLORS['bg']};
    font-size: {FONT['size_md']}px; font-weight: 600;
    border: none; border-radius: {RADIUS['md']}px; padding: 0 20px;
}}
QPushButton:pressed {{ background-color: {COLORS['primary_pressed']}; }}
"""
        )
        self.close_button.clicked.connect(self.accept)
        self.card_layout.addWidget(self.close_button)

    def show_guide(self, text):
        """Render the guide's Markdown; a missing file is one plain line, not a crash."""
        if text == MISSING_MESSAGE:
            self.browser.setPlainText(MISSING_MESSAGE)
        else:
            self.browser.setMarkdown(text)

    def guide_text(self):
        """The guide as the operator sees it (a test and a support check read this)."""
        return self.browser.toPlainText()
