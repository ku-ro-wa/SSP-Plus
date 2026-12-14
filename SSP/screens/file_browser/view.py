from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFrame, QGridLayout, QCheckBox, QSizePolicy, QStackedLayout
)
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QPixmap, QImage

from .pdf_preview_widget import PDFPreviewWidget
from ui.icons import icon_path
from ui.theme import COLORS, RADIUS, FONT
from ui.touch_scroll import SCROLLBAR_QSS, DragScrollArea  # noqa: F401
from managers.print_items import MAX_FILES_PER_TRANSACTION
from ui.flow import CHOOSE_FILE
from ui.widgets import Header, BackButton, ElidedLabel, PrimaryButton, SecondaryButton, nav_row

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False
    print("PyMuPDF not available - PDF preview will be limited")

BUTTON_HEIGHT = 44

TOGGLE_BUTTON_QSS = f"""
QPushButton {{
    color: {COLORS["text_secondary"]}; font-size: {FONT["size_sm"]}px; font-weight: 700;
    border: 1px solid {COLORS["border_strong"]}; border-radius: {RADIUS["sm"]}px; height: {BUTTON_HEIGHT}px;
    background-color: {COLORS["bg"]}; padding-left: 12px; padding-right: 12px;
}}
QPushButton:hover {{ border-color: {COLORS["primary"]}; color: {COLORS["primary"]}; }}
QPushButton:checked {{
    background-color: {COLORS["primary"]}; color: {COLORS["bg"]}; border-color: {COLORS["primary"]};
}}
"""

PAGINATION_BUTTON_QSS = f"""
QPushButton {{
    color: {COLORS["bg"]}; font-size: {FONT["size_sm"]}px; font-weight: 700; border: none;
    border-radius: {RADIUS["sm"]}px; height: {BUTTON_HEIGHT}px;
    background-color: {COLORS["primary"]}; padding-left: 12px; padding-right: 12px;
}}
QPushButton:hover {{ background-color: {COLORS["primary_hover"]}; }}
QPushButton:disabled {{ background-color: {COLORS["border_strong"]}; color: {COLORS["text_muted"]}; }}
"""

NAV_ARROW_QSS = f"""
QPushButton {{
    background-color: {COLORS["primary"]}; color: {COLORS["bg"]}; border: none;
    border-radius: {RADIUS["sm"]}px; font-size: 18px; font-weight: 700;
    min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px; padding: 0;
}}
QPushButton:hover {{ background-color: {COLORS["primary_hover"]}; }}
"""

# Outline/fill colors for page selection UI (grid thumbnails + single-page view).
# Kept distinct from COLORS['border']/COLORS['border_strong'], which are nearly
# identical light greys and don't read as a clear "selected vs not" outline.
# An unticked box is only its outline, so it needs WCAG 1.4.11's 3:1: 3.5:1 on white,
# 3.2:1 on bg_subtle (#A8A8A4, before, was 2.4:1).
PAGE_OUTLINE_COLOR = "#8A8A86"
PAGE_SELECTED_COLOR = "#1C1C1A"
CHECKBOX_CHECKED_ICON = icon_path("checkbox-checked").replace("\\", "/")

ZOOM_BUTTON_QSS = f"""
QPushButton {{
    background-color: {COLORS["bg"]}; color: {COLORS["text"]}; border: 1px solid {COLORS["border_strong"]};
    border-radius: {RADIUS["sm"]}px; font-size: 16px; font-weight: 700;
    min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; padding: 0;
}}
QPushButton:hover {{ border-color: {COLORS["primary"]}; color: {COLORS["primary"]}; }}
"""


def print_order_hint(n):
    """The ticked files and how they come out: sent last page first, so the face-up
    stack ends in reading order (issue #118). Said here, where the order is chosen,
    because a customer watching page 10 come out first would otherwise think it wrong."""
    files = f"{n} files to print, in reverse order" if n > 1 else "Prints in reverse order"
    return f"{files}: last page first, so the stack comes out in order."


class PDFButton(QPushButton):
    pdf_selected = pyqtSignal(dict)

    def __init__(self, pdf_data):
        super().__init__()
        self.pdf_data = pdf_data
        self.is_selected = False
        filename = pdf_data['filename']
        if pdf_data.get('error'):
            # No emoji: the kiosk has no emoji font and draws them as a bar
            self.setText(f"{filename}\nCan't be opened")
        else:
            # The real count (check_pdf), not an estimate; the file size meant nothing to a customer
            pages = pdf_data.get('pages', 1)
            self.setText(f"{filename}\n{pages} page{'s' if pages != 1 else ''}")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setStyleSheet(self.get_normal_style())
        self.clicked.connect(self.on_click)
        self.setMinimumWidth(200)
        self.setFixedHeight(72)

    def get_normal_style(self):
        return f"""
            QPushButton {{
                background-color: {COLORS["bg"]}; color: {COLORS["text"]}; border: 1px solid {COLORS["border"]};
                border-radius: {RADIUS["md"]}px; padding: 10px; text-align: left;
                font-size: {FONT["size_sm"]}px; margin: 2px; height: 60px;
            }}
            QPushButton:hover {{ background-color: {COLORS["bg_subtle"]}; border: 1px solid {COLORS["primary"]}; }}
        """

    def get_selected_style(self):
        return f"""
            QPushButton {{
                background-color: {COLORS["primary"]}; color: {COLORS["bg"]};
                border: 2px solid {COLORS["primary_hover"]};
                border-radius: {RADIUS["md"]}px; padding: 10px; text-align: left;
                font-size: {FONT["size_sm"]}px; font-weight: 700; margin: 2px; height: 60px;
            }}
            QPushButton:disabled {{
                background-color: {COLORS["primary"]}; color: {COLORS["bg"]};
                border: 2px solid {COLORS["primary_hover"]};
                border-radius: {RADIUS["md"]}px; padding: 10px; text-align: left;
                font-size: {FONT["size_sm"]}px; font-weight: 700; margin: 2px; height: 60px;
            }}
        """

    def on_click(self):
        if self.is_selected:
            return
        self.pdf_selected.emit(self.pdf_data)

    def set_selected(self, selected):
        self.is_selected = selected
        if selected:
            self.setStyleSheet(self.get_selected_style())
            self.setEnabled(False)
        else:
            self.setStyleSheet(self.get_normal_style())
            self.setEnabled(True)


TICK_SIZE = 64

TICK_QSS = f"""
QPushButton {{
    background-color: {COLORS["bg"]}; color: {COLORS["bg"]}; border: 2px solid {PAGE_OUTLINE_COLOR};
    border-radius: {RADIUS["md"]}px; font-size: {FONT["size_md"]}px; font-weight: 700; padding: 0;
}}
QPushButton:checked {{ background-color: {PAGE_SELECTED_COLOR}; border-color: {PAGE_SELECTED_COLOR}; }}
QPushButton:disabled {{ background-color: {COLORS["bg_subtle"]}; border-color: {COLORS["border"]}; }}
"""


class PDFFileRow(QWidget):
    """One file in the list: a tick box (print this file; shows its place in the
    print order) and the file button (preview it)."""
    tick_clicked = pyqtSignal(dict)

    def __init__(self, pdf_data):
        super().__init__()
        self.pdf_data = pdf_data
        self.setStyleSheet("background-color: transparent;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.tick_btn = QPushButton("")
        self.tick_btn.setCheckable(True)
        self.tick_btn.setStyleSheet(TICK_QSS)
        self.tick_btn.setFixedSize(TICK_SIZE, 72)
        self.tick_btn.setEnabled(not pdf_data.get('error'))
        self.tick_btn.clicked.connect(lambda: self.tick_clicked.emit(self.pdf_data))
        self.pdf_button = PDFButton(pdf_data)
        layout.addWidget(self.tick_btn)
        layout.addWidget(self.pdf_button, 1)

    def set_position(self, position):
        """position: 1-based place in the print order, or None when not ticked."""
        self.tick_btn.setChecked(position is not None)
        self.tick_btn.setText(str(position) if position else "")


class PDFPageWidget(QFrame):
    page_selected = pyqtSignal(int)
    page_checkbox_clicked = pyqtSignal(int, bool)

    def __init__(self, page_num=1, checked=True):
        super().__init__()
        self.page_num = page_num
        self._original_pixmap = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setup_ui(checked)

    def setup_ui(self, checked):
        self.setStyleSheet(self._checked_style() if checked else self._unchecked_style())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        self.checkbox = QCheckBox(f"Page {self.page_num}")
        self.checkbox.setChecked(checked)
        self.checkbox.setMinimumHeight(44)
        self.checkbox.setStyleSheet(f"""
            QCheckBox {{
                color: {COLORS["text"]};
                font-size: {FONT["size_sm"]}px;
                font-weight: 700;
                padding: 4px 2px 6px 2px;
                min-height: 44px;
            }}
            QCheckBox::indicator {{
                width: 20px;
                height: 20px;
                border-radius: {RADIUS["sm"]}px;
            }}
            QCheckBox::indicator:checked {{
                image: url({CHECKBOX_CHECKED_ICON});
                border: none;
                background: transparent;
            }}
            QCheckBox::indicator:unchecked {{
                background-color: {COLORS["bg"]};
                border: 2px solid {PAGE_OUTLINE_COLOR};
            }}
        """)
        self.checkbox.clicked.connect(self.on_checkbox_clicked)
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setMinimumHeight(160)
        self.preview_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.preview_label.setStyleSheet(
            f"QLabel {{ background-color: {COLORS['bg_subtle']}; border: 1px solid {COLORS['border']}; "
            f"border-radius: {RADIUS['sm']}px; color: {COLORS['text_secondary']}; font-size: {FONT['size_sm']}px; }}"
        )
        self.preview_label.setText(f"Loading\nPage {self.page_num}...")
        layout.addWidget(self.checkbox, 0)
        layout.addWidget(self.preview_label, 1)
        self.setMouseTracking(True)

    def mousePressEvent(self, event):
        if not self.checkbox.geometry().contains(event.pos()):
            self.page_selected.emit(self.page_num)

    def on_checkbox_clicked(self, checked):
        self.page_checkbox_clicked.emit(self.page_num, checked)
        self.setStyleSheet(self._checked_style() if checked else self._unchecked_style())

    def _checked_style(self):
        return (
            f"QFrame {{ background-color: {COLORS['bg']}; border: 2px solid {PAGE_SELECTED_COLOR}; "
            f"border-radius: {RADIUS['md']}px; margin: 4px; }}"
        )

    def _unchecked_style(self):
        return (
            f"QFrame {{ background-color: {COLORS['bg_subtle']}; border: 2px solid {PAGE_OUTLINE_COLOR}; "
            f"border-radius: {RADIUS['md']}px; margin: 4px; }}"
        )

    def set_preview_image(self, pixmap):
        self._original_pixmap = pixmap
        self._update_scaled_preview()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._original_pixmap is not None:
            self._update_scaled_preview()

    def _update_scaled_preview(self):
        if self._original_pixmap is None:
            return
        label_size = self.preview_label.size()
        if label_size.width() <= 0 or label_size.height() <= 0:
            return
        scaled = self._original_pixmap.scaled(label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.preview_label.setPixmap(scaled)

    def set_error_message(self, error_msg):
        self.preview_label.setText(f"Page {self.page_num}\n\nError:\n{error_msg}")
        self.preview_label.setStyleSheet(
            f"QLabel {{ background-color: {COLORS['danger_bg']}; border: 1px solid {COLORS['danger']}; "
            f"border-radius: {RADIUS['sm']}px; color: {COLORS['danger']}; font-size: {FONT['size_sm']}px; }}"
        )


class PDFPreviewThread(QThread):
    preview_ready = pyqtSignal(int, QPixmap)
    error_occurred = pyqtSignal(int, str)

    def __init__(self, pdf_path, pages_to_render: list):
        super().__init__()
        self.pdf_path = pdf_path
        self.pages_to_render = pages_to_render
        self.running = True

    def run(self):
        if not PYMUPDF_AVAILABLE:
            for page_num in self.pages_to_render:
                if not self.running:
                    break
                self.error_occurred.emit(page_num, "PyMuPDF not available")
            return
        try:
            doc = fitz.open(self.pdf_path)
            for page_num in self.pages_to_render:
                if not self.running:
                    break
                try:
                    page = doc[page_num - 1]
                    target_height_px = 1000
                    page_height_pts = max(1.0, page.rect.height)
                    scale = min(5.0, max(1.5, target_height_px / page_height_pts))
                    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                    qimg = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
                    pixmap = QPixmap.fromImage(qimg)
                    self.preview_ready.emit(page_num, pixmap)
                except Exception as e:
                    self.error_occurred.emit(page_num, str(e))
            doc.close()
        except Exception as e:
            err_page = self.pages_to_render[0] if self.pages_to_render else 1
            self.error_occurred.emit(err_page, f"Failed to open PDF: {str(e)}")

    def stop(self):
        self.running = False


class FileBrowserView(QWidget):
    """View for the File Browser screen - handles UI components and presentation."""

    SINGLE_PAGE_PREVIEW_WIDTH = 280
    SINGLE_PAGE_PREVIEW_HEIGHT = 380
    ITEMS_PER_GRID_PAGE = 3

    # Signals for user interactions
    back_to_idle_clicked = pyqtSignal()
    continue_button_clicked = pyqtSignal()
    pdf_button_clicked = pyqtSignal(dict)  # pdf_data
    single_page_clicked = pyqtSignal()
    multipage_clicked = pyqtSignal()
    select_all_clicked = pyqtSignal()
    deselect_all_clicked = pyqtSignal()
    prev_page_clicked = pyqtSignal()
    next_page_clicked = pyqtSignal()
    prev_grid_page_clicked = pyqtSignal()
    next_grid_page_clicked = pyqtSignal()
    page_widget_clicked = pyqtSignal(int)
    page_checkbox_clicked = pyqtSignal(int, bool)
    single_page_checkbox_clicked = pyqtSignal(bool)
    rescan_button_clicked = pyqtSignal()
    add_document_button_clicked = pyqtSignal()
    zoom_in_clicked = pyqtSignal()
    zoom_out_clicked = pyqtSignal()
    zoom_reset_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pdf_files_data = []
        self.selected_pdf = None
        self.pdf_buttons = []
        self.file_rows = []
        self.ticked = []   # pdf_data of the files to print, in tick (= print) order
        self.page_widgets = []
        self.page_widget_map = {}
        self.selected_pages = None
        self.pdf_page_selections = {}
        self.preview_thread = None
        self.view_mode = 'all'
        self.single_page_index = 1
        self.current_grid_page = 1
        self.setup_ui()

    def setup_ui(self):
        """Sets up the user interface for the screen."""
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        main_layout.addWidget(Header(step=CHOOSE_FILE, help_key='file_browser'))

        body = QWidget()
        body.setStyleSheet(f"background-color: {COLORS['bg']};")
        split_row = QHBoxLayout(body)
        split_row.setContentsMargins(0, 0, 0, 0)
        split_row.setSpacing(0)

        # LEFT PANEL
        left_panel = QFrame()
        left_panel.setFixedWidth(420)
        left_panel.setStyleSheet("QFrame { background-color: transparent; border: none; }")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(10, 16, 10, 20)
        left_layout.setSpacing(10)
        self.file_header = QLabel("PDF Files (0 files)")
        self.file_header.setStyleSheet(
            f"QLabel {{ color: {COLORS['text']}; font-size: {FONT['size_md']}px; font-weight: 700; "
            f"background-color: transparent; padding-left: 13px; }}"
        )
        self.file_header.setFixedHeight(32)
        left_layout.addWidget(self.file_header, 0, Qt.AlignLeft)
        self.tick_hint = QLabel("")
        self.tick_hint.setWordWrap(True)
        self.tick_hint.setStyleSheet(
            f"QLabel {{ color: {COLORS['text_secondary']}; font-size: {FONT['size_sm']}px; font-weight: 600; "
            f"background-color: transparent; padding-left: 13px; }}"
        )
        self.tick_hint.setFixedHeight(44)
        left_layout.addWidget(self.tick_hint)

        file_container = QWidget()
        file_container.setStyleSheet("background-color: transparent;")
        file_container_layout = QVBoxLayout(file_container)
        file_container_layout.setContentsMargins(0, 0, 0, 0)
        file_container_layout.setSpacing(5)

        # Up/down buttons (hidden - scroll bar is used instead)
        self.file_up_btn = QPushButton("▲ Previous Files")
        self.file_up_btn.setStyleSheet(PAGINATION_BUTTON_QSS)
        self.file_up_btn.setFixedHeight(60)
        self.file_up_btn.setEnabled(False)
        self.file_up_btn.hide()
        file_container_layout.addWidget(self.file_up_btn)

        # Scroll area for file list (drag-scroll enabled for the touchscreen kiosk)
        file_scroll = DragScrollArea()
        file_scroll.setWidgetResizable(True)
        file_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        file_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        file_scroll.setViewportMargins(0, 0, 0, 0)
        file_scroll.setStyleSheet(SCROLLBAR_QSS)

        self.file_list_widget = QWidget()
        self.file_list_widget.setStyleSheet("background-color: transparent;")
        self.file_list_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.file_list_layout = QVBoxLayout(self.file_list_widget)
        self.file_list_layout.setContentsMargins(5, 5, 5, 5)
        self.file_list_layout.setSpacing(8)
        self.file_list_layout.addStretch()
        file_scroll.setWidget(self.file_list_widget)
        file_container_layout.addWidget(file_scroll)

        self.file_down_btn = QPushButton("▼ More Files")
        self.file_down_btn.setStyleSheet(PAGINATION_BUTTON_QSS)
        self.file_down_btn.setFixedHeight(60)
        self.file_down_btn.setEnabled(False)
        self.file_down_btn.hide()
        file_container_layout.addWidget(self.file_down_btn)

        left_layout.addWidget(file_container)
        split_row.addWidget(left_panel)

        # RIGHT PANEL
        right_panel = QFrame()
        right_panel.setStyleSheet("background-color: transparent;")
        right_panel_layout = QVBoxLayout(right_panel)
        right_panel_layout.setContentsMargins(0, 16, 20, 12)
        right_panel_layout.setSpacing(10)

        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        header_row.setContentsMargins(20, 0, 20, 0)

        self.preview_header = ElidedLabel("Select a PDF file to preview pages")  # a long file name mustn't widen the window
        self.preview_header.setStyleSheet(
            f"QLabel {{ color: {COLORS['text']}; font-size: {FONT['size_lg']}px; font-weight: 700; "
            f"background-color: transparent; }}"
        )
        self.preview_header.setFixedHeight(32)

        self.view_all_btn = QPushButton("All Pages View")
        self.view_single_btn = QPushButton("Single Page View")
        self.view_all_btn.setCheckable(True)
        self.view_single_btn.setCheckable(True)
        self.view_all_btn.setChecked(True)
        self.view_all_btn.setStyleSheet(TOGGLE_BUTTON_QSS)
        self.view_single_btn.setStyleSheet(TOGGLE_BUTTON_QSS)
        self.view_all_btn.setFixedHeight(BUTTON_HEIGHT)
        self.view_single_btn.setFixedHeight(BUTTON_HEIGHT)
        self.view_all_btn.clicked.connect(self.multipage_clicked.emit)
        self.view_single_btn.clicked.connect(self.single_page_clicked.emit)

        self.select_all_btn = QPushButton("Select All Pages")
        self.select_all_btn.setVisible(False)
        self.select_all_btn.setStyleSheet(TOGGLE_BUTTON_QSS)
        self.select_all_btn.setFixedHeight(BUTTON_HEIGHT)
        self.select_all_btn.clicked.connect(self.select_all_clicked.emit)

        self.deselect_all_btn = QPushButton("Deselect All")
        self.deselect_all_btn.setVisible(False)
        self.deselect_all_btn.setStyleSheet(TOGGLE_BUTTON_QSS)  # an ordinary action, not a warning
        self.deselect_all_btn.setFixedHeight(BUTTON_HEIGHT)
        self.deselect_all_btn.clicked.connect(self.deselect_all_clicked.emit)

        header_row.addWidget(self.preview_header, 1, Qt.AlignLeft)
        header_row.addWidget(self.view_all_btn)
        header_row.addWidget(self.view_single_btn)
        header_row.addWidget(self.select_all_btn)
        header_row.addWidget(self.deselect_all_btn)

        # PREVIEW CONTAINER
        self.preview_container = QFrame()
        self.preview_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.preview_container.setStyleSheet(
            f"QFrame {{ border: 2px solid {PAGE_OUTLINE_COLOR}; border-radius: {RADIUS['md']}px; "
            f"background-color: {COLORS['bg']}; }}"
        )

        self.preview_layout = QGridLayout(self.preview_container)
        self.preview_layout.setSpacing(8)
        self.preview_layout.setContentsMargins(10, 10, 10, 10)
        self.preview_layout.setColumnStretch(0, 0)
        self.preview_layout.setColumnStretch(1, 1)
        self.preview_layout.setColumnStretch(2, 1)
        self.preview_layout.setColumnStretch(3, 1)
        self.preview_layout.setColumnStretch(4, 0)
        self.preview_layout.setRowStretch(0, 1)

        # SINGLE PAGE VIEW CONTAINER
        self.single_page_widget = QWidget()
        self.single_page_widget.setStyleSheet(f"background-color: {COLORS['bg_subtle']};")
        self.single_page_layout = QVBoxLayout(self.single_page_widget)
        self.single_page_layout.setSpacing(8)
        self.single_page_layout.setAlignment(Qt.AlignVCenter)
        self.single_page_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.single_page_preview = PDFPreviewWidget()
        self.single_page_preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.single_page_layout.addWidget(self.single_page_preview, 1)

        # PAGINATION CONTROLS
        self.prev_grid_page_btn = QPushButton("<< Prev")
        self.next_grid_page_btn = QPushButton("Next >>")
        self.prev_grid_page_btn.setStyleSheet(PAGINATION_BUTTON_QSS)
        self.next_grid_page_btn.setStyleSheet(PAGINATION_BUTTON_QSS)
        self.prev_grid_page_btn.setFixedHeight(BUTTON_HEIGHT)
        self.next_grid_page_btn.setFixedHeight(BUTTON_HEIGHT)
        self.prev_grid_page_btn.clicked.connect(self.prev_grid_page_clicked.emit)
        self.next_grid_page_btn.clicked.connect(self.next_grid_page_clicked.emit)
        self.grid_page_label = QLabel("Page 1 / 1")
        self.grid_page_label.setAlignment(Qt.AlignCenter)
        self.grid_page_label.setStyleSheet(f"color: {COLORS['text']}; font-size: {FONT['size_sm']}px; background-color: transparent;")

        # BOTTOM CONTROLS
        self.back_to_idle_btn = BackButton("Back to Input Selection")
        self.back_to_idle_btn.setMinimumHeight(BUTTON_HEIGHT)
        self.back_to_idle_btn.clicked.connect(self.back_to_idle_clicked.emit)

        self.continue_btn = PrimaryButton("Set Print Options →")
        self.continue_btn.setFixedHeight(BUTTON_HEIGHT)
        self.continue_btn.clicked.connect(self.continue_button_clicked.emit)
        self.continue_btn.setVisible(False)

        self.rescan_button = SecondaryButton("Rescan")
        self.rescan_button.setFixedHeight(BUTTON_HEIGHT)
        self.rescan_button.clicked.connect(self.rescan_button_clicked.emit)
        self.rescan_button.setVisible(False)

        self.add_document_button = SecondaryButton("Add Another Document")
        self.add_document_button.setFixedHeight(BUTTON_HEIGHT)
        self.add_document_button.clicked.connect(self.add_document_button_clicked.emit)
        self.add_document_button.setVisible(False)

        self.page_info = QLabel("No PDF selected")
        self.page_info.setStyleSheet(
            f"QLabel {{ color: {COLORS['text']}; font-size: {FONT['size_sm']}px; background-color: transparent; }}"
        )
        self.selected_count_label = QLabel("")
        self.selected_count_label.setStyleSheet(
            f"QLabel {{ color: {PAGE_SELECTED_COLOR}; font-size: {FONT['size_sm']}px; font-weight: 700; "
            f"background-color: transparent; }}"
        )
        pagination_controls = QHBoxLayout()
        pagination_controls.setSpacing(6)
        pagination_controls.addWidget(self.prev_grid_page_btn, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.grid_page_label, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.next_grid_page_btn, 0, Qt.AlignCenter)

        self.prev_page_btn = QPushButton("←")
        self.prev_page_btn.setStyleSheet(NAV_ARROW_QSS)
        self.next_page_btn = QPushButton("→")
        self.next_page_btn.setStyleSheet(NAV_ARROW_QSS)
        self.prev_page_btn.setFixedHeight(BUTTON_HEIGHT)
        self.next_page_btn.setFixedHeight(BUTTON_HEIGHT)
        self.prev_page_btn.clicked.connect(self.prev_page_clicked.emit)
        self.next_page_btn.clicked.connect(self.next_page_clicked.emit)
        self.page_input = QLabel("1")
        self.page_input.setStyleSheet(
            f"QLabel {{ background-color: transparent; color: {COLORS['text']}; font-size: {FONT['size_sm']}px; "
            f"min-width: 40px; max-width: 40px; border-radius: {RADIUS['sm']}px; padding: 1px 4px; "
            f"border: none; font-weight: 700; qproperty-alignment: AlignCenter; }}"
        )
        self.single_page_checkbox = QCheckBox("Select this page")
        self.single_page_checkbox.setMinimumHeight(44)
        self.single_page_checkbox.setStyleSheet(
            f"QCheckBox {{ color: {COLORS['text']}; font-size: {FONT['size_sm']}px; background-color: transparent; "
            f"min-height: 44px; }}"
            f"QCheckBox::indicator {{ width: 20px; height: 20px; border-radius: {RADIUS['sm']}px; }}"
            f"QCheckBox::indicator:checked {{ image: url({CHECKBOX_CHECKED_ICON}); "
            f"border: none; background: transparent; }}"
            f"QCheckBox::indicator:unchecked {{ background-color: {COLORS['bg']}; "
            f"border: 2px solid {PAGE_OUTLINE_COLOR}; }}"
        )
        self.single_page_checkbox.stateChanged.connect(
            lambda state: self.single_page_checkbox_clicked.emit(state == Qt.Checked)
        )

        # Zoom controls (single page view only)
        self.zoom_out_btn = QPushButton("−")
        self.zoom_out_btn.setStyleSheet(ZOOM_BUTTON_QSS)
        self.zoom_out_btn.clicked.connect(self.zoom_out_clicked.emit)

        self.zoom_label = QLabel("100%")
        self.zoom_label.setAlignment(Qt.AlignCenter)
        self.zoom_label.setStyleSheet(
            f"QLabel {{ color: {COLORS['text']}; font-size: {FONT['size_sm']}px; font-weight: 700; "
            f"background-color: transparent; min-width: 48px; }}"
        )

        self.zoom_in_btn = QPushButton("+")
        self.zoom_in_btn.setStyleSheet(ZOOM_BUTTON_QSS)
        self.zoom_in_btn.clicked.connect(self.zoom_in_clicked.emit)

        self.zoom_reset_btn = QPushButton("Reset")
        self.zoom_reset_btn.setStyleSheet(TOGGLE_BUTTON_QSS)
        self.zoom_reset_btn.setFixedHeight(36)
        self.zoom_reset_btn.clicked.connect(self.zoom_reset_clicked.emit)

        pagination_controls.addWidget(self.prev_page_btn, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.page_input, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.next_page_btn, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.single_page_checkbox, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.zoom_out_btn, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.zoom_label, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.zoom_in_btn, 0, Qt.AlignCenter)
        pagination_controls.addWidget(self.zoom_reset_btn, 0, Qt.AlignCenter)
        self.prev_page_btn.hide()
        self.next_page_btn.hide()
        self.page_input.hide()
        self.single_page_checkbox.hide()
        self.zoom_out_btn.hide()
        self.zoom_label.hide()
        self.zoom_in_btn.hide()
        self.zoom_reset_btn.hide()

        # Row 1: preview navigation / page-selection controls, centered, with page
        # info on the right. Kept on its own row so the single-page-view controls
        # (arrows, zoom, "Select this page") don't get crushed by the nav buttons.
        preview_controls_row = QHBoxLayout()
        preview_controls_row.setSpacing(15)
        preview_controls_row.addStretch(1)
        preview_controls_row.addLayout(pagination_controls)
        preview_controls_row.addStretch(1)
        preview_controls_row.addWidget(self.page_info, 0, Qt.AlignVCenter)
        preview_controls_row.addSpacing(12)
        preview_controls_row.addWidget(self.selected_count_label, 0, Qt.AlignVCenter)

        # Row 2: screen navigation — "Back to Input Selection" bottom-left,
        # forward actions bottom-right.
        nav_actions_row = nav_row(
            self.back_to_idle_btn, self.rescan_button, self.add_document_button, self.continue_btn
        )

        preview_area_layout = QStackedLayout()
        preview_area_layout.setStackingMode(QStackedLayout.StackAll)
        preview_area_layout.setContentsMargins(0, 0, 0, 0)
        preview_area_layout.addWidget(self.preview_container)
        preview_area_layout.addWidget(self.single_page_widget)
        self.single_page_widget.hide()

        right_panel_layout.addLayout(header_row)
        right_panel_layout.addLayout(preview_area_layout, 1)
        right_panel_layout.addLayout(preview_controls_row)
        right_panel_layout.addLayout(nav_actions_row)

        split_row.addWidget(right_panel, 1)
        main_layout.addWidget(body, 1)

        self.main_layout = main_layout
        self.setLayout(main_layout)
        self.prev_grid_page_btn.hide()
        self.grid_page_label.hide()
        self.next_grid_page_btn.hide()

    def load_pdf_files(self, pdf_files):
        """Loads PDF files into the list."""
        print(f"📁 Loading {len(pdf_files)} PDF files into view")
        self.pdf_files_data = []
        self.pdf_page_selections = {}
        for pdf_info in pdf_files:
            self.pdf_files_data.append({
                'filename': pdf_info['filename'],
                'type': 'pdf',
                'pages': pdf_info.get('pages', 1),
                'size': pdf_info['size'],
                'path': pdf_info['path'],
                'error': pdf_info.get('error')
            })
        n = len(self.pdf_files_data)
        self.file_header.setText(f"PDF Files ({n} file{'s' if n != 1 else ''})")
        self.clear_file_list()
        self.pdf_buttons = []
        self.file_rows = []
        self.ticked = []
        for pdf_data in self.pdf_files_data:
            row = PDFFileRow(pdf_data)
            row.pdf_button.pdf_selected.connect(self.pdf_button_clicked.emit)
            row.tick_clicked.connect(self.toggle_tick)
            self.pdf_buttons.append(row.pdf_button)
            self.file_rows.append(row)
            self.file_list_layout.insertWidget(self.file_list_layout.count() - 1, row)

        # The first readable file is ticked, so the one-file flow needs no extra tap
        first_readable = next((p for p in self.pdf_files_data if not p.get('error')), None)
        if first_readable:
            self.ticked.append(first_readable)
        self._refresh_ticks()

        if self.pdf_files_data:
            first_pdf = self.pdf_files_data[0]
            self.selected_pdf = first_pdf
            self.selected_pages = None
            self.pdf_button_clicked.emit(first_pdf)
        else:
            self.selected_pdf = None
            self.selected_pages = None
            self.clear_preview()
            self.refresh_continue()
            self.page_info.setText("Select a PDF to preview pages")
            self.preview_header.setText("Select a PDF file to preview pages")

    def toggle_tick(self, pdf_data):
        """Ticks or unticks a file. Tick order is print order; unticking renumbers the rest."""
        if pdf_data.get('error'):
            return
        path = pdf_data['path']
        if any(p['path'] == path for p in self.ticked):
            self.ticked = [p for p in self.ticked if p['path'] != path]
            self._refresh_ticks()
        elif len(self.ticked) >= MAX_FILES_PER_TRANSACTION:
            self._refresh_ticks()
            self._set_hint(f"You can print up to {MAX_FILES_PER_TRANSACTION} files at a time.", warn=True)
        else:
            self.ticked.append(pdf_data)
            self._refresh_ticks()

    def _refresh_ticks(self):
        positions = {p['path']: i for i, p in enumerate(self.ticked, 1)}
        for row in self.file_rows:
            row.set_position(positions.get(row.pdf_data['path']))
        self.refresh_continue()

    def _set_hint(self, text, warn=False):
        color = COLORS['danger'] if warn else COLORS['text_secondary']
        self.tick_hint.setStyleSheet(
            f"QLabel {{ color: {color}; font-size: {FONT['size_sm']}px; font-weight: 600; "
            f"background-color: transparent; padding-left: 13px; }}"
        )
        self.tick_hint.setText(text)

    def pages_for(self, pdf_data):
        """The pages selected for a file: the one on screen, one seen earlier, or all
        of them if the customer never opened it."""
        path = pdf_data['path']
        if self.selected_pdf and self.selected_pdf['path'] == path and self.selected_pages is not None:
            chosen = self.selected_pages
        elif path in self.pdf_page_selections:
            chosen = self.pdf_page_selections[path]
        else:
            chosen = {i: True for i in range(1, pdf_data.get('pages', 1) + 1)}
        return sorted(page for page, on in chosen.items() if on)

    def ticked_files(self):
        """[(pdf_data, [pages])] in print order."""
        return [(p, self.pages_for(p)) for p in self.ticked]

    def file_without_pages(self):
        """The first ticked file with no page selected, or None."""
        return next((p for p, pages in self.ticked_files() if not pages), None)

    def refresh_continue(self):
        """Continue: at least one file ticked and every ticked file has a page."""
        self.continue_btn.setVisible(bool(self.pdf_files_data))
        empty = self.file_without_pages()
        if not self.ticked:
            self.continue_btn.setEnabled(False)
            text = "Tick the files you want to print." if self.pdf_files_data else ""
        elif empty:
            self.continue_btn.setEnabled(False)
            text = f"Select at least one page of {empty['filename']}."
        else:
            self.continue_btn.setEnabled(True)
            text = print_order_hint(len(self.ticked))
        self._set_hint(text)

    def clear_file_list(self):
        """Clears the file list."""
        while self.file_list_layout.count() > 1:
            child = self.file_list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

    def select_pdf(self, pdf_data):
        """Selects a PDF file and updates the UI."""
        print(f"📄 Selecting PDF: {pdf_data['filename']}")
        if self.selected_pdf is not None and self.selected_pages is not None:
            self.pdf_page_selections[self.selected_pdf['path']] = self.selected_pages.copy()
        self.selected_pdf = pdf_data
        if pdf_data.get('error'):
            self._show_unreadable(pdf_data)
            return
        self.view_all_btn.show()
        self.view_single_btn.show()
        if pdf_data['path'] in self.pdf_page_selections:
            self.selected_pages = self.pdf_page_selections[self.selected_pdf['path']].copy()
        else:
            self.selected_pages = {i: True for i in range(1, pdf_data['pages'] + 1)}
        for btn in self.pdf_buttons:
            btn.set_selected(btn.pdf_data == pdf_data)
        self.preview_header.setText(f"{pdf_data['filename']}")
        self.view_mode = 'all'
        self.update_view_mode_buttons()
        self.current_grid_page = 1
        self.single_page_index = 1
        self.show_pdf_preview()

    def _show_unreadable(self, pdf_data):
        """A file that failed check_pdf at intake: say so in place of the preview and
        offer no way forward with it (no pages, no Continue)."""
        self.selected_pages = {}
        for btn in self.pdf_buttons:
            btn.set_selected(btn.pdf_data == pdf_data)
        self.preview_header.setText(f"{pdf_data['filename']}")
        self.view_mode = 'all'
        self.update_view_mode_buttons()
        self.clear_preview()
        self.preview_container.show()
        self.single_page_widget.hide()
        for widget in (self.prev_grid_page_btn, self.grid_page_label, self.next_grid_page_btn,
                       self.prev_page_btn, self.next_page_btn, self.page_input,
                       self.single_page_checkbox, self.zoom_out_btn, self.zoom_label,
                       self.zoom_in_btn, self.zoom_reset_btn):
            widget.hide()
        self.view_all_btn.hide()
        self.view_single_btn.hide()
        self.refresh_continue()
        self.page_info.setText("This file can't be printed")

        message = QLabel(
            f"This file can't be opened.\n{pdf_data['error']}\n\n"
            "Check the file on your device, or choose another file."
        )
        message.setObjectName("UnreadableFileMessage")
        message.setAlignment(Qt.AlignCenter)
        message.setWordWrap(True)
        message.setStyleSheet(
            f"QLabel {{ background-color: {COLORS['danger_bg']}; border: 1px solid {COLORS['danger']}; "
            f"border-radius: {RADIUS['md']}px; color: {COLORS['danger']}; "
            f"font-size: {FONT['size_lg']}px; font-weight: 700; padding: 24px; }}"
        )
        self.preview_layout.addWidget(message, 0, 1, 1, 3)

    def show_pdf_preview(self):
        """Shows the PDF preview in grid mode."""
        self.preview_container.show()
        self.single_page_widget.hide()
        self.prev_grid_page_btn.show()
        self.grid_page_label.show()
        self.next_grid_page_btn.show()
        self.prev_page_btn.hide()
        self.next_page_btn.hide()
        self.page_input.hide()
        self.single_page_checkbox.hide()
        self.zoom_out_btn.hide()
        self.zoom_label.hide()
        self.zoom_in_btn.hide()
        self.zoom_reset_btn.hide()
        if not self.selected_pdf:
            self.prev_grid_page_btn.hide()
            self.grid_page_label.hide()
            self.next_grid_page_btn.hide()
            return
        self.clear_preview()
        total_doc_pages = self.selected_pdf['pages']
        self.page_info.setText("")
        self.update_selected_count()
        self.select_all_btn.setVisible(True)
        self.deselect_all_btn.setVisible(True)
        self.continue_btn.setVisible(True)
        total_grid_pages = (total_doc_pages + self.ITEMS_PER_GRID_PAGE - 1) // self.ITEMS_PER_GRID_PAGE
        self.grid_page_label.setText(f"{self.current_grid_page} / {total_grid_pages}")
        self.prev_grid_page_btn.setEnabled(self.current_grid_page > 1)
        self.next_grid_page_btn.setEnabled(self.current_grid_page < total_grid_pages)
        start_page = (self.current_grid_page - 1) * self.ITEMS_PER_GRID_PAGE + 1
        end_page = min(self.current_grid_page * self.ITEMS_PER_GRID_PAGE, total_doc_pages)
        pages_to_show = list(range(start_page, end_page + 1))

        for i, page_num in enumerate(pages_to_show):
            page_widget = PDFPageWidget(page_num, checked=self.selected_pages.get(page_num, True))
            page_widget.page_selected.connect(self.page_widget_clicked.emit)
            page_widget.page_checkbox_clicked.connect(self.page_checkbox_clicked.emit)
            self.page_widgets.append(page_widget)
            self.page_widget_map[page_num] = page_widget
            self.preview_layout.addWidget(page_widget, 0, (i % 3) + 1)

        if PYMUPDF_AVAILABLE:
            self.preview_thread = PDFPreviewThread(self.selected_pdf['path'], pages_to_show)
            self.preview_thread.preview_ready.connect(self.on_preview_ready)
            self.preview_thread.error_occurred.connect(self.on_preview_error)
            self.preview_thread.start()
        else:
            for widget in self.page_widgets:
                widget.preview_label.setText(f"Page {widget.page_num}\n\nPDF Preview\nRequires PyMuPDF")

    def clear_preview(self):
        """Clears the preview area."""
        if self.preview_thread and self.preview_thread.isRunning():
            self.preview_thread.stop()
            self.preview_thread.wait()

        while self.preview_layout.count():
            item = self.preview_layout.takeAt(0)
            if item is not None:
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()

        self.page_widgets.clear()
        self.page_widget_map.clear()
        self.select_all_btn.setVisible(False)
        self.deselect_all_btn.setVisible(False)
        self.selected_count_label.setText("")
        self.refresh_continue()

    def show_single_page(self):
        """Shows the single page view."""
        self.preview_container.hide()
        self.single_page_widget.show()
        self.prev_grid_page_btn.hide()
        self.grid_page_label.hide()
        self.next_grid_page_btn.hide()
        self.prev_page_btn.show()
        self.next_page_btn.show()
        self.page_input.show()
        self.single_page_checkbox.show()
        self.zoom_out_btn.show()
        self.zoom_label.show()
        self.zoom_in_btn.show()
        self.zoom_reset_btn.show()
        if not self.selected_pdf:
            return
        self.single_page_preview.setBorderless(True)
        total_pages = self.selected_pdf['pages']
        if not (1 <= self.single_page_index <= total_pages):
            self.single_page_index = 1
        page_num = self.single_page_index
        self.page_info.setText(f"Page {page_num} of {total_pages}")
        self.page_input.setText(f"{page_num}")
        self.single_page_checkbox.blockSignals(True)
        self.single_page_checkbox.setChecked(self.selected_pages.get(page_num, False))
        self.single_page_checkbox.blockSignals(False)
        self.single_page_preview.clear()
        if PYMUPDF_AVAILABLE:
            try:
                doc = fitz.open(self.selected_pdf['path'])
                if page_num <= len(doc):
                    page = doc[page_num - 1]
                    pix = page.get_pixmap(matrix=fitz.Matrix(450 / 72, 450 / 72), alpha=False)
                    qimg = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
                    self.single_page_preview.setPixmap(QPixmap.fromImage(qimg))
                doc.close()
            except Exception as e:
                print(f"Error rendering page {page_num}: {e}")
                self.single_page_preview.clear()
        else:
            self.single_page_preview.clear()
        self.update_zoom_label()

    def update_view_mode_buttons(self):
        """Updates the view mode buttons."""
        self.view_all_btn.setChecked(self.view_mode == 'all')
        self.view_single_btn.setChecked(self.view_mode == 'single')

    def set_all_pages_view(self):
        """Sets the view to all pages mode."""
        self.view_mode = 'all'
        self.update_view_mode_buttons()
        self.show_pdf_preview()

    def set_single_page_view(self):
        """Sets the view to single page mode."""
        self.view_mode = 'single'
        self.update_view_mode_buttons()
        if self.selected_pdf and not (1 <= self.single_page_index <= self.selected_pdf['pages']):
            self.single_page_index = 1
        self.show_single_page()

    def update_selected_count(self):
        """Updates the selected count display."""
        if not self.selected_pages:
            return
        selected_count = sum(1 for selected in self.selected_pages.values() if selected)
        self.selected_count_label.setText(f"Selected: {selected_count}/{len(self.selected_pages)} pages")
        self.refresh_continue()

    def select_all_pages(self):
        """Selects all pages."""
        if not self.selected_pages:
            return
        for page_num in self.selected_pages:
            self.selected_pages[page_num] = True
        if self.selected_pdf:
            self.pdf_page_selections[self.selected_pdf['path']] = self.selected_pages.copy()
        for widget in self.page_widgets:
            widget.checkbox.setChecked(True)
        self.update_selected_count()
        if self.view_mode == 'single':
            self.single_page_checkbox.blockSignals(True)
            self.single_page_checkbox.setChecked(True)
            self.single_page_checkbox.blockSignals(False)

    def deselect_all_pages(self):
        """Deselects all pages."""
        if not self.selected_pages:
            return
        for page_num in self.selected_pages:
            self.selected_pages[page_num] = False
        if self.selected_pdf:
            self.pdf_page_selections[self.selected_pdf['path']] = self.selected_pages.copy()
        for widget in self.page_widgets:
            widget.checkbox.setChecked(False)
        self.update_selected_count()
        if self.view_mode == 'single':
            self.single_page_checkbox.blockSignals(True)
            self.single_page_checkbox.setChecked(False)
            self.single_page_checkbox.blockSignals(False)

    def on_preview_ready(self, page_num, pixmap):
        """Handles when a preview is ready."""
        if self.view_mode == 'all':
            widget = self.page_widget_map.get(page_num)
            if widget:
                widget.set_preview_image(pixmap)
        elif self.view_mode == 'single' and page_num == self.single_page_index:
            self.single_page_preview.setPixmap(pixmap)

    def on_preview_error(self, page_num, error_msg):
        """Handles when a preview error occurs."""
        if self.view_mode == 'all':
            widget = self.page_widget_map.get(page_num)
            if widget:
                widget.set_error_message(error_msg)
        elif self.view_mode == 'single' and page_num == self.single_page_index:
            self.single_page_preview.clear()

    def update_zoom_label(self):
        """Updates the zoom label."""
        if self.single_page_preview:
            zoom_factor = self.single_page_preview.getZoomFactor()
            self.zoom_label.setText(f"{int(zoom_factor * 100)}%")

    def set_continue_button_enabled(self, enabled):
        """The Continue button follows the ticks, whatever else finishes loading."""
        self.refresh_continue()

    def show_analysis_loading(self, filename):
        """Shows loading state for analysis."""
        pass  # Not used in this view

    def update_analysis_info(self, analysis_data):
        """Updates the analysis information display."""
        pass  # Not used in this view

    def show_scanner_buttons(self, show):
        self.rescan_button.setVisible(show)
        self.add_document_button.setVisible(show)
