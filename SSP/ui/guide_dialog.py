# ui/guide_dialog.py
#
# The operator guide on the touchscreen: Kiosk Admin's Guide button opens this overlay
# with the same docs/guides/operator.md the Admin Dashboard's /guide page renders, so
# there is one text to keep current. An overlay, not a window (ui/dialogs.py), and the
# text scrolls by dragging it (ui/touch_scroll.py) since the panel has no wheel.

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import QPushButton

from managers.operator_guide import MISSING_MESSAGE, guide_text
from ui.dialogs import DIALOG_BUTTON_HEIGHT, OverlayDialog
from ui.theme import COLORS, FONT, RADIUS
from ui.touch_scroll import DragTextBrowser

CARD_WIDTH = 1100
BROWSER_HEIGHT = 540  # 800 logical px is the panel: title + text + Close must fit

# Blank space around the guide's blocks, in pixels: (above, below) per Markdown heading
# level, then plain paragraphs and list items. Without it the sections and subsections ran
# together on the kiosk panel. Qt imports Markdown with its own block formats and ignores
# the document's default style sheet for them (a margin in setDefaultStyleSheet changes
# nothing in a setMarkdown document), so the space is applied to the blocks themselves.
HEADING_SPACING = {1: (10, 10), 2: (28, 8), 3: (18, 6)}
PARAGRAPH_GAP = 6
LIST_ITEM_GAP = 4


def space_out_blocks(document):
    """Give every block its own air: a clear gap above each heading, and a few pixels
    under paragraphs and list items so they don't touch. Table cells keep their own tight
    padding."""
    block = document.begin()
    while block.isValid():
        if QTextCursor(block).currentTable() is None:  # inside a table cell: leave it alone
            fmt = block.blockFormat()
            level = fmt.headingLevel()
            if level:
                above, below = HEADING_SPACING.get(level, HEADING_SPACING[3])
            else:
                above = 0
                below = LIST_ITEM_GAP if block.textList() is not None else PARAGRAPH_GAP
            if above > fmt.topMargin() or below > fmt.bottomMargin():
                fmt.setTopMargin(max(above, fmt.topMargin()))
                fmt.setBottomMargin(max(below, fmt.bottomMargin()))
                QTextCursor(block).setBlockFormat(fmt)
        block = block.next()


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
            return
        self.browser.setMarkdown(text)
        space_out_blocks(self.browser.document())
        self.browser.moveCursor(QTextCursor.Start)

    def guide_text(self):
        """The guide as the operator sees it (a test and a support check read this)."""
        return self.browser.toPlainText()
