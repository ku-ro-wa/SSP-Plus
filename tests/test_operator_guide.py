"""
The operator guide: one file (docs/guides/operator.md) read in three places — the Admin
Dashboard's /guide page, Kiosk Admin's Guide button, and the printed copy made by printing
/guide. These tests keep the one file and the two screens in step:

  * every Kiosk Admin label and Dashboard page the guide names still exists in the code
    (the same idea as scripts/check_cheatsheet.py for the developer cheatsheet);
  * /guide renders the file for both dashboard roles, redirects when logged out, and
    carries the print break after Quick tasks;
  * Kiosk Admin's Guide button opens an overlay with the guide's text, and a missing file
    becomes one line instead of a crash.
"""
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from SSP.admin_dashboard.main import app  # noqa: E402
from admin_dashboard.cli import create_account  # noqa: E402
from admin_dashboard.dependencies import get_db  # noqa: E402
from database.db_manager import DatabaseManager  # noqa: E402
from database.models import init_db  # noqa: E402
from managers import operator_guide  # noqa: E402
from managers.operator_guide import MISSING_MESSAGE  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "docs" / "guides" / "operator.md"

# Every Kiosk Admin control the guide names, and the file that gives the control its text.
KIOSK_ADMIN_LABELS = {
    "Refill": "SSP/screens/admin/view.py",
    "Refill All": "SSP/screens/admin/view.py",
    "Collect cash": "SSP/screens/admin/view.py",
    "Switch hoppers off": "SSP/screens/admin/view.py",
    "Switch hoppers on": "SSP/screens/admin/view.py",
    "Owed payments": "SSP/screens/admin/view.py",
    "Reports": "SSP/screens/admin/view.py",
    "Settings": "SSP/screens/admin/view.py",
    "Guide": "SSP/screens/admin/view.py",
    "View Data Logs": "SSP/screens/admin/view.py",
    "Back to Main Screen": "SSP/screens/admin/view.py",
    "Ink Tanks: enter what you see (0% = empty, stops the kiosk)": "SSP/screens/admin/view.py",
    "Cyan": "SSP/screens/admin/view.py",
    "Magenta": "SSP/screens/admin/view.py",
    "Yellow": "SSP/screens/admin/view.py",
    "Black": "SSP/screens/admin/view.py",
    "Update": "SSP/screens/admin/view.py",
    "Refresh": "SSP/screens/admin/view.py",
    "Save": "SSP/screens/settings/view.py",
    "Transactions": "SSP/screens/data_viewer/view.py",
    "Cash Inventory": "SSP/screens/data_viewer/view.py",
    "Error Log": "SSP/screens/data_viewer/view.py",
    "Admin Actions": "SSP/screens/data_viewer/view.py",
    "Mark selected resolved": "SSP/screens/data_viewer/view.py",
    "Refresh Data": "SSP/screens/data_viewer/view.py",
    "Newer": "SSP/screens/data_viewer/view.py",
    "Older": "SSP/screens/data_viewer/view.py",
    "Today": "SSP/screens/reports/model.py",
    "This week": "SSP/screens/reports/model.py",
    "This month": "SSP/screens/reports/model.py",
    "All time": "SSP/screens/reports/model.py",
    # The settings screen's rows are labelled from the catalog both surfaces share.
    "Voucher expiry": "SSP/managers/settings_catalog.py",
    "Voucher lockout": "SSP/managers/settings_catalog.py",
    "Pickup window": "SSP/managers/settings_catalog.py",
    "Count change up to": "SSP/managers/settings_catalog.py",
    "Warn when ₱1 coins fall to": "SSP/managers/settings_catalog.py",
    "Warn when ₱5 coins fall to": "SSP/managers/settings_catalog.py",
    "Low-change warning": "SSP/managers/settings_catalog.py",
    "Digital Copy fee": "SSP/managers/settings_catalog.py",
}

# Every Dashboard page the guide names, and the file that serves it.
DASHBOARD_PAGES = {
    "/guide": "SSP/admin_dashboard/routers/guide.py",
    "/kiosk": "SSP/admin_dashboard/routers/kiosk.py",
    "/accounting": "SSP/admin_dashboard/routers/accounting.py",
    "/logs": "SSP/admin_dashboard/routers/kiosk.py",
    "/settings": "SSP/admin_dashboard/routers/settings.py",
}

# The Dashboard's nav names the same pages; base.html shows them.
DASHBOARD_NAV = ["Guide", "Kiosk", "Accounting", "Logs", "Settings"]


def guide_text():
    return GUIDE.read_text(encoding="utf-8")


class TestTheGuideNamesThingsThatExist:
    def test_every_kiosk_admin_label_is_in_the_guide_and_in_its_source(self):
        text = guide_text()
        missing = []
        for label, source in KIOSK_ADMIN_LABELS.items():
            if label not in text:
                missing.append(f"the guide no longer uses: {label!r}")
            if label not in (ROOT / source).read_text(encoding="utf-8"):
                missing.append(f"{label!r} is gone from {source}")
        assert missing == []

    def test_every_dashboard_page_has_a_route(self):
        missing = []
        for page, source in DASHBOARD_PAGES.items():
            if f'"{page}"' not in (ROOT / source).read_text(encoding="utf-8"):
                missing.append(f"no route for {page} in {source}")
        assert missing == []

    def test_dashboard_nav_names_are_in_the_guide_and_in_base_html(self):
        text = guide_text()
        base = (ROOT / "SSP/admin_dashboard/templates/base.html").read_text(encoding="utf-8")
        for name in DASHBOARD_NAV:
            assert name in text, name
            assert f'>{name}</a>' in base, name

    def test_quick_tasks_come_first_and_are_followed_by_the_print_break(self):
        text = guide_text()
        assert text.count("<!-- print-break -->") == 1
        quick = text.index("## Quick tasks")
        details = text.index("## Details")
        assert text.index("<!-- print-break -->") < details
        assert quick < details


# ---------------------------------------------------------------- /guide page


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "dashboard.db")
    init_db(path)
    manager = DatabaseManager(db_path=path)
    yield manager
    manager.close()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


def login(client, db, role="admin"):
    create_account(db, "sam", "s3cret!", role)
    assert client.post("/login", json={"username": "sam", "password": "s3cret!"}).status_code == 200


@pytest.mark.parametrize("role", ["admin", "operator"])
def test_guide_renders_for_both_roles(client, db, role):
    login(client, db, role)
    response = client.get("/guide")
    assert response.status_code == 200
    html = response.text
    assert "<h1>Operator guide</h1>" in html
    assert "<h2>Quick tasks</h2>" in html
    assert "## Quick tasks" not in html  # rendered, not the raw Markdown
    assert "<table>" in html  # the warnings and settings tables made it through


def test_guide_redirects_to_login_when_logged_out(client):
    response = client.get("/guide", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_guide_turns_the_marker_into_a_print_break(client, db):
    login(client, db)
    html = client.get("/guide").text
    assert '<div class="print-break" aria-hidden="true"></div>' in html
    assert "<!-- print-break -->" not in html


def test_print_stylesheet_hides_the_nav_and_breaks_after_quick_tasks():
    """The printed copy is made by printing /guide from a browser, so the print rules
    are part of the deliverable: no nav, and Quick tasks on a page of its own."""
    css = (ROOT / "SSP/admin_dashboard/static/css/dashboard.css").read_text(encoding="utf-8")
    print_rules = css.split("@media print", 1)[1]
    assert ".page-guide header nav { display: none; }" in print_rules
    assert "break-after: page" in print_rules
    assert ".page-guide .print-break { display: block" in print_rules


def test_a_missing_guide_file_is_one_line_not_an_error(client, db, monkeypatch, tmp_path):
    monkeypatch.setattr(operator_guide, "GUIDE_PATH", tmp_path / "not-there.md")
    login(client, db)
    response = client.get("/guide")
    assert response.status_code == 200
    assert MISSING_MESSAGE in response.text


# -------------------------------------------------------------- Kiosk Admin


@pytest.fixture(scope="module")
def qapp():
    from PyQt5.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def admin_controller(qapp, tmp_path):
    from unittest.mock import MagicMock, patch

    from database.db_manager import DatabaseManager as Db
    from screens.admin import model as admin_model
    from screens.admin.controller import AdminController
    from ui.dialogs import OverlayDialog

    path = str(tmp_path / "admin.db")
    init_db(path)
    with patch.object(admin_model, "DatabaseManager", lambda: Db(db_path=path)), \
            patch.object(admin_model, "send_operator_alert"):
        controller = AdminController(MagicMock())
    yield controller
    OverlayDialog._open.clear()


def test_the_guide_button_opens_the_guide_over_kiosk_admin(admin_controller):
    from ui.dialogs import OverlayDialog
    from ui.guide_dialog import GuideDialog

    admin_controller.view.guide_button.click()
    dialog = OverlayDialog.active()
    assert isinstance(dialog, GuideDialog)
    text = dialog.guide_text()
    assert "Quick tasks" in text
    assert "Refill paper" in text
    assert "## " not in text  # shown as formatted text, not Markdown source
    dialog.close_button.click()
    assert OverlayDialog.active() is None


def test_a_missing_guide_file_is_one_line_on_the_touchscreen(admin_controller, monkeypatch):
    import ui.guide_dialog as guide_dialog
    from ui.dialogs import OverlayDialog

    monkeypatch.setattr(guide_dialog, "guide_text", lambda: MISSING_MESSAGE)
    admin_controller.view.guide_button.click()
    dialog = OverlayDialog.active()
    assert dialog.guide_text() == MISSING_MESSAGE


def test_the_overlay_gives_headings_and_list_items_room(admin_controller):
    """Qt imports Markdown with its own block formats and ignores the document's default
    style sheet for them, so the spacing is set on the blocks (a style-sheet margin there
    changes nothing). Sections and list items must not run together on the panel."""
    from ui.dialogs import OverlayDialog

    admin_controller.view.guide_button.click()
    dialog = OverlayDialog.active()
    blocks = {}
    block = dialog.browser.document().begin()
    while block.isValid():
        if block.blockFormat().headingLevel() and block.text() in ("Quick tasks", "Details"):
            blocks[block.text()] = block
        elif block.text() == "Fill the paper tray.":
            blocks["list item"] = block
        block = block.next()

    assert blocks["Quick tasks"].blockFormat().topMargin() >= 28
    assert blocks["Details"].blockFormat().topMargin() >= 28
    assert blocks["list item"].blockFormat().bottomMargin() >= 4
