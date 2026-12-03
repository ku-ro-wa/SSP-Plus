"""Render every kiosk screen to a PNG exactly as the 1920x1080 kiosk panel shows it.

The reference picture for UI work: the font ships with the app and the Qt
environment is pinned (ui/theme.py, ui/scaling.py), so these match the kiosk
whether they're rendered on a laptop or on the Pi. Nothing touches the real
hardware or database: pigpio is blocked, SIM_MODE is on and the screens read a
throwaway SQLite file.

    make screenshots                 # -> screenshots/<screen>.png
    python scripts/render_screens.py --out DIR --height 1080 homepage payment
"""

import argparse
import os
import sys
import tempfile

SSP_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'SSP'))

# Screen name -> controller class in screens.<name>. Customer screens first.
SCREENS = {
    "idle": "IdleController",
    "homepage": "HomepageController",
    "usb": "USBController",
    "wifi": "WifiController",
    "email": "EmailController",
    "scanner": "ScannerController",
    "scan_destination": "ScanDestinationController",
    "scan_result": "ScanResultController",
    "file_browser": "FileBrowserController",
    "print_options": "PrintOptionsController",
    "payment": "PaymentController",
    "voucher": "VoucherController",
    "thank_you": "ThankYouController",
    "admin": "AdminController",
    "settings": "SettingsController",
    "data_viewer": "DataViewerController",
    "reports": "ReportsController",
}


# Not screens: a popup over a screen, rendered on top of the homepage it opens from.
POPUPS = ("voucher_balance_popup",)


def prepare_environment():
    """Headless Qt, simulated hardware and a temp database. Call before importing
    anything from SSP/."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["SIM_MODE"] = "true"
    # The kiosk has a QR reader, so its hint shows whatever this machine's .env says.
    # Never opened: the reader is started by main_app, which isn't run here.
    os.environ["QR_READER_PORT"] = "/dev/render-screens-reader"
    sys.modules["pigpio"] = None  # `import pigpio` fails, so GPIO code runs simulated
    if SSP_DIR not in sys.path:
        sys.path.insert(0, SSP_DIR)

    import database.db_manager as db_manager
    from database.models import init_db

    temp_db = os.path.join(tempfile.mkdtemp(prefix="ssp-screens-"), "screens.db")
    init_db(temp_db)
    real_init = db_manager.DatabaseManager.__init__

    def init_on_temp_db(self, db_name="ssp_database.db", db_path=None):
        real_init(self, db_name, db_path or temp_db)

    db_manager.DatabaseManager.__init__ = init_on_temp_db


def fill_live_content(name, screen):
    """Show what on_enter() and a failed code would add, so the screen is checked
    at its tallest: an empty address and QR hid the bottom being cut off."""
    if name == "wifi":
        screen.view.set_portal_hint("https://10.3.141.1:8000/upload")
    elif name == "email":
        screen.view.set_email_hint("aiospark.uploads@gmail.com", "PRINT")
    if name in ("wifi", "email"):
        screen.view.show_status("Invalid or expired code. Please try again.")
    if name == "homepage":
        # Low on change and a QR read's reply at once: both banners showing
        screen.view.set_change_low(True)
        screen.view.show_status("That code is for the Email screen. Open Email and type it there.")
    if name == "scanner":
        screen.view.update_page_count(2)
        screen.view.show_preview(sample_page_image(), 2)
        screen.view.show_status("Scan timed out after 60s — check the scanner connection.")
    if name == "reports":
        seed_report_rows(screen.model.db_manager)
        screen.on_enter()
    if name == "print_options":
        # Ten files, each priced: the list's tallest state (it scrolls instead of growing)
        from managers.print_items import MAX_FILES_PER_TRANSACTION, PrintItem
        pdf = os.path.join(SSP_DIR, "..", "test_pdfs", "Rootlocus-Plotting-1.pdf")
        names = ["Thesis chapter 3 - final draft (revised) v12.pdf"] + [f"Form {n}.pdf" for n in range(2, 11)]
        screen.set_items([PrintItem({'path': pdf, 'filename': n}, [1, 2]) for n in names[:MAX_FILES_PER_TRANSACTION]],
                         source="usb")
    if name == "payment":
        # "Use a voucher" open: entry, Apply and the code keypad, with a message under it
        from types import SimpleNamespace
        view = screen.view
        view.update_payment_data({
            'total_cost': 45, 'document_name': "Thesis chapter 3 - final draft (revised) v12.pdf", 'copies': 2,
            'color_mode': "Mixed", 'black_pages': 6, 'color_pages': 4, 'print_job': True, 'digital_fee': 0})
        view.update_inline_suggestion("Max payment we can receive: P50.00 (exact). "
                                      "Any change the kiosk can't give back will be issued as a Voucher.")
        view.update_payment_status("Payment mode enabled - Insert coins or bills")
        view.update_vouchers([SimpleNamespace(label="Voucher \u2022\u2022\u2022\u2022-VTPH", amount=5, remaining=0)])
        view._show_voucher_input()
        view.show_voucher_message("Voucher not found. Check the code and try again.", True)
    if name == "settings":
        screen.on_enter()
        screen.view.show_errors({"max_change_limit": "Count change up to must be between 0 and 1000 ₱."})
    if name == "thank_you":
        screen.model.show_no_paper_error(0)  # its longest message: the admin's refill hint


def seed_report_rows(db):
    """A few sales in every Source, change and Voucher figures and two collections, so the
    Reports screen is checked at its tallest (four collections' worth of rows)."""
    from datetime import datetime, timedelta

    from admin_dashboard.seed_demo_data import seed_transaction

    now = datetime.now()
    for source, cost in (("usb", 45), ("usb", 12), ("wifi", 30), ("email", 8), ("scanner", 20)):
        seed_transaction(db.conn, source, cost, timestamp=now - timedelta(minutes=cost))
    db.conn.commit()
    for days in (6, 4, 2, 1):
        db.record_cash_collection(collected_at=now - timedelta(days=days))


def sample_page_image():
    """A scanned-page stand-in: the first page of a test PDF as a PNG."""
    import fitz

    path = os.path.join(tempfile.mkdtemp(prefix="ssp-screens-"), "page.png")
    with fitz.open(os.path.join(SSP_DIR, "..", "test_pdfs", "Rootlocus-Plotting-1.pdf")) as doc:
        doc[0].get_pixmap(dpi=100).save(path)
    return path


def build_popup_preview(name):
    """The balance popup open over the homepage, showing a found Voucher: its tallest state
    (keypad, result and the saved note), so a popup too tall for the panel is caught."""
    import importlib
    from datetime import datetime
    from unittest.mock import MagicMock

    from PyQt5.QtCore import QSize
    from PyQt5.QtWidgets import QVBoxLayout, QWidget

    class Host(QWidget):
        def __init__(self):
            super().__init__()
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            self.background = importlib.import_module("screens.homepage").HomepageController(MagicMock())
            layout.addWidget(self.background)
            self.popup = importlib.import_module("screens.voucher_balance").VoucherBalanceController(
                MagicMock(), parent_widget=self)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if self.popup.is_open:
                self.popup.view.setGeometry(self.rect())

        def minimumSizeHint(self):
            card = self.popup.view.card.sizeHint()
            return QSize(card.width(), max(self.background.minimumSizeHint().height(), card.height() + 80))

    host = Host()
    popup = host.popup
    popup.open()
    model = popup.model
    model.state, model.remaining, model.expires_at = model.FOUND, 50, datetime(2027, 1, 31)
    popup.view.render(model)
    return host


def seed_data_viewer(db):
    """A full first page of transactions and errors, so the viewer is checked with its
    widest columns and pager showing."""
    for i in range(30):
        db.conn.execute(
            "INSERT INTO transactions (timestamp, file_name, pages, copies, color_mode, total_cost,"
            " amount_paid, change_given, status, source) VALUES (?, ?, 12, 2, 'Color', 120, 150, 30,"
            " 'completed', 'scanner')", (f"2026-10-01 10:00:{i:02d}", f"Thesis chapter {i}.pdf"))
        db.conn.execute(
            "INSERT INTO error_log (timestamp, error_type, error_message, screen_name, resolved)"
            " VALUES (?, 'Printing Error', 'Printer reported a paper jam while printing', 'printer', ?)",
            (f"2026-10-01 10:00:{i:02d}", i % 2))
    db.conn.commit()


def build_screen(name):
    """The real controller for `name`, wired to a stand-in main app."""
    import importlib
    from unittest.mock import MagicMock

    if name in POPUPS:
        return build_popup_preview(name)

    module = importlib.import_module(f"screens.{name}")
    main_app = MagicMock()
    if name in ("settings", "reports"):
        from database.db_manager import DatabaseManager
        main_app.admin_screen.db_manager = DatabaseManager()  # these screens read real rows
    if name == "data_viewer":
        from database.db_manager import DatabaseManager
        db = DatabaseManager()
        seed_data_viewer(db)
        screen = module.DataViewerController(main_app, db)
        screen.on_enter()
        return screen
    screen = getattr(module, SCREENS[name])(main_app)
    fill_live_content(name, screen)
    return screen


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("screens", nargs="*", metavar="screen",
                        help=f"default: all of {', '.join(list(SCREENS) + list(POPUPS))}")
    parser.add_argument("--out", default="screenshots")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    args = parser.parse_args()
    unknown = set(args.screens) - set(SCREENS) - set(POPUPS)
    if unknown:
        parser.error(f"unknown screen(s): {', '.join(sorted(unknown))}")

    prepare_environment()
    from ui.scaling import pin_render_environment, ui_scale_factor
    pin_render_environment()
    scale = ui_scale_factor(args.height, os.environ.get("UI_SCALE", ""))
    os.environ["QT_SCALE_FACTOR"] = str(scale)

    from PyQt5.QtWidgets import QApplication
    from ui.theme import apply_theme
    app = QApplication(sys.argv)
    apply_theme(app)

    os.makedirs(args.out, exist_ok=True)
    width, height = round(args.width / scale), round(args.height / scale)
    print(f"Rendering at {args.width}x{args.height} (scale {scale}, {width}x{height} logical) into {args.out}/")
    overflowed = []
    for name in args.screens or [*SCREENS, *POPUPS]:
        screen = build_screen(name)
        screen.resize(width, height)
        screen.show()
        app.processEvents()
        needed = screen.minimumSizeHint().height()
        # Too wide matters as much as too tall: the window takes the largest minimum size of
        # any screen, so one line that can't wrap pushes every screen past both panel edges.
        needed_width = screen.minimumSizeHint().width()
        screen.grab().save(os.path.join(args.out, f"{name}.png"))
        screen.hide()
        overflow = f"  OVERFLOWS by {needed - height}px" if needed > height else ""
        if needed_width > width:
            overflow += f"  OVERFLOWS width by {needed_width - width}px"
        print(f"  {name:<18} needs {needed}px of {height}px{overflow}")
        if overflow:
            overflowed.append(name)
    if overflowed:
        sys.exit(f"Too big for the panel: {', '.join(overflowed)}")


if __name__ == "__main__":
    main()
