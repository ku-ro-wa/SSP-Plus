"""
Customer guidance (docs/guides/customer.md): the step bar, the Help button and overlay,
"How it works", and the Wi-Fi phone warning.

The overlay and the timeout run through main_app's real show_screen(), _enter_timeout()
and open_help() (bound onto a stand-in with a real QStackedWidget, a real HomepageController
and a TimeoutManager on a fake clock), so closing on navigation and the timeout hold are
the kiosk's own code, not a copy of it.
"""
import locale
import os
import re
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtWidgets import QApplication, QLabel, QStackedWidget, QWidget  # noqa: E402

import screens.homepage.model as homepage_module  # noqa: E402
from database.db_manager import DatabaseManager  # noqa: E402
from database.models import init_db  # noqa: E402
from main_app import PrintingSystemApp  # noqa: E402
from managers import denominations as money  # noqa: E402
from managers.digital_fee import set_digital_fee  # noqa: E402
from managers.print_items import MAX_FILES_PER_TRANSACTION  # noqa: E402
from managers.timeout_manager import TimeoutManager, TimeoutPolicy  # noqa: E402
from screens.homepage.controller import HomepageController  # noqa: E402
from screens.wifi.view import PHONE_WARNING, WifiScreenView  # noqa: E402
from ui.dialogs import OverlayDialog  # noqa: E402
from ui.flow import STEPS  # noqa: E402
from ui.help_overlay import HelpPopup  # noqa: E402
from ui.help_text import HELP, HOW_IT_WORKS, help_facts, render_help  # noqa: E402
from ui.widgets import Header  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SCREENS_DIR = REPO / "SSP" / "screens"

# The customer screens that have a Help button, by SCREEN_MAP name. Not idle, thank_you,
# voucher, scan_result, nor anything on the admin side.
HELP_SCREENS = {"homepage", "usb", "wifi", "email", "scanner", "scan_destination",
                "file_browser", "printing_options", "payment", "buy_credit"}
# Where the step bar shows, and which step. Scanner: scanning is how its file is chosen;
# scan_destination is its options choice; scan_result ends a digital copy (no print step).
STEP_SCREENS = {"usb": 1, "wifi": 1, "email": 1, "scanner": 1, "file_browser": 1,
                "scan_destination": 2, "printing_options": 2, "payment": 3, "thank_you": 4}


@pytest.fixture(scope='module')
def qapp():
    saved = locale.setlocale(locale.LC_ALL)
    app = QApplication.instance() or QApplication([])
    locale.setlocale(locale.LC_ALL, saved)
    return app


def header_calls(view_py):
    """[(step, help_key)] of every Header(...) in a screen's view.py, as written."""
    calls = []
    for args in re.findall(r"\bHeader\(([^)]*)\)", view_py.read_text(encoding="utf-8")):
        step = re.search(r"step=(\w+)", args)
        key = re.search(r"help_key='(\w+)'", args)
        calls.append((step and step.group(1), key and key.group(1)))
    return calls


# ---- the step bar and the Help button -------------------------------------------------


class TestHeader:
    def test_step_bar_names_the_four_steps_and_marks_the_current_one(self, qapp):
        header = Header(step=3)   # keep it: the bar is deleted with its header
        bar = header.step_bar
        assert [label.text() for label in bar.labels] == [f"{n}  {name}" for n, name in enumerate(STEPS, 1)]
        assert bar.current_text() == "3  Pay"
        # the current step is the one drawn as a pill
        assert [("border-radius" in label.styleSheet()) for label in bar.labels] == [False, False, True, False]

    def test_step_bar_takes_no_taps(self, qapp):
        from PyQt5.QtCore import Qt
        assert Header(step=1).step_bar.testAttribute(Qt.WA_TransparentForMouseEvents)

    def test_a_plain_header_has_neither(self, qapp):
        header = Header()
        assert header.step_bar is None and header.help_button is None

    def test_help_button_says_which_screen_it_is_on(self, qapp):
        header = Header(step=3, help_key='payment')
        seen = []
        header.help_requested.connect(seen.append)
        header.help_button.click()
        assert seen == ['payment']

    def test_adding_them_does_not_make_the_header_taller(self, qapp):
        assert Header(step=2, help_key='payment').height() == Header().height() == 72
        assert Header(step=2, help_key='payment').minimumSizeHint().height() <= 72

    def test_the_step_bar_is_in_the_header_on_the_screens_that_should_have_it(self):
        found = {}
        for view_py in SCREENS_DIR.glob("*/view.py"):
            for step, _ in header_calls(view_py):
                if step:
                    found[view_py.parent.name] = step
        names = {1: "CHOOSE_FILE", 2: "OPTIONS", 3: "PAY", 4: "PRINT"}
        expected = {("print_options" if s == "printing_options" else s): names[n]
                    for s, n in STEP_SCREENS.items()}
        assert found == expected

    def test_the_thank_you_step_bar_goes_while_an_error_shows(self, qapp):
        from screens.thank_you.view import ThankYouScreenView
        view = ThankYouScreenView()
        view.show()
        assert view.header.step_bar.isVisible()
        view.show_admin_override_button()   # every error state does this
        assert not view.header.step_bar.isVisible()
        view.hide_admin_override_button()   # a new print starts
        assert view.header.step_bar.isVisible()
        view.close()


# ---- the help table -------------------------------------------------------------------


class TestHelpTable:
    def help_buttons(self):
        """{screen folder: help_key} for every Header(..., help_key=...) in the views."""
        return {view_py.parent.name: key
                for view_py in SCREENS_DIR.glob("*/view.py")
                for _, key in header_calls(view_py) if key}

    def test_every_screen_with_a_help_button_has_an_entry(self):
        buttons = self.help_buttons()
        assert buttons, "found no Help buttons: the view.py scan is broken"
        assert [key for key in buttons.values() if key not in HELP] == []

    def test_help_buttons_are_on_exactly_the_customer_screens(self):
        keys = set(self.help_buttons().values())
        assert keys == HELP_SCREENS
        for key in keys:
            assert key in PrintingSystemApp.SCREEN_MAP   # the name show_screen() uses
        for left_out in ("idle", "thank_you", "voucher", "scan_result", "admin", "data_viewer",
                         "settings", "reports"):
            assert left_out not in keys

    def test_the_table_holds_the_screens_and_how_it_works_and_nothing_else(self):
        assert set(HELP) == HELP_SCREENS | {HOW_IT_WORKS}

    def test_every_placeholder_is_filled(self):
        facts = help_facts(None)
        for key in HELP:
            entry = render_help(key, facts)       # a missing {name} raises KeyError
            assert entry.lines and all(line.strip() for line in entry.lines)
            assert not re.search(r"[{}]", "".join(entry.lines + entry.notes)), key

    def test_help_sentences_are_short(self):
        for key, entry in HELP.items():
            for line in entry.lines:
                assert len(line) <= 200, (key, line)

    def test_how_it_works_uses_the_step_bars_labels_in_order(self):
        lines = render_help(HOW_IT_WORKS, help_facts(None)).lines
        assert [line.split(":")[0] for line in lines] == list(STEPS)
        assert HELP[HOW_IT_WORKS].numbered

    def test_money_comes_from_the_acceptor_table_not_from_the_text(self):
        facts = help_facts(None)
        payment = " ".join(render_help("payment", facts).lines)
        for value in money.COINS + money.BILLS:
            assert f"{money.PESO}{value}" in payment
        for other in money.NOT_ACCEPTED:
            assert other in payment

    def test_limits_come_from_the_code(self):
        facts = help_facts(None)
        assert str(MAX_FILES_PER_TRANSACTION) in " ".join(render_help("file_browser", facts).lines)
        options = " ".join(render_help("printing_options", facts).lines)
        assert f"{facts['bw_price']}" in options and f"{facts['color_price']}" in options

    def test_a_fee_the_operator_changed_is_the_fee_shown(self, tmp_path):
        path = str(tmp_path / "t.db")
        init_db(path)
        db = DatabaseManager(db_path=path)
        try:
            set_digital_fee(db, 12)
            db.update_setting('session_expiry_minutes', 90)
            db.update_setting('voucher_expiry_days', 7)
            facts = help_facts(db)
            assert facts['digital_fee'] == 12
            assert "\u20b112" in " ".join(render_help("scan_destination", facts).lines)
            assert "90 minutes" in " ".join(render_help("wifi", facts).lines)
            assert "7 days" in " ".join(render_help("payment", facts).lines)
        finally:
            db.close()


# ---- the overlay on a kiosk -----------------------------------------------------------


class StubScreen(QWidget):
    """A screen with a 60 s timeout, for the ones these tests don't need the real thing of."""

    def __init__(self, expired):
        super().__init__()
        self._expired = expired
        self.name = ""

    def timeout_policy(self):
        return TimeoutPolicy(seconds=60, action=lambda: self._expired.append(self.name))


class FakeKiosk:
    """PrintingSystemApp's own show_screen/_enter_timeout/open_help/_on_screen_timeout, bound
    onto a stand-in with a real stack (real homepage, stubs elsewhere), a TimeoutManager on a
    fake clock and a real help overlay."""

    def __init__(self, db):
        self.window = QWidget()
        self.window.resize(1422, 800)
        self.SCREEN_MAP = PrintingSystemApp.SCREEN_MAP
        self.expired = []
        self.clock = SimpleNamespace(now=1000.0)
        self.timeouts = TimeoutManager(clock=lambda: self.clock.now)
        self.warnings = []
        self.timeouts.warning_shown.connect(lambda s, m: self.warnings.append(s))
        self.stacked_widget = QStackedWidget(self.window)
        self.global_timer_label = QLabel("", self.window)
        self.tap_guard = MagicMock()
        self.payment_screen = MagicMock()
        self.payment_screen.model.issue_voucher_for_carried_credit.return_value = False
        self.payment_screen.model.is_print_job.return_value = True
        self.homepage_screen = HomepageController(self)
        self.screens = {}
        for name, _index in sorted(self.SCREEN_MAP.items(), key=lambda item: item[1]):
            if name == 'homepage':
                widget = self.homepage_screen
            else:
                widget = StubScreen(self.expired)
                widget.name = name
            self.screens[name] = widget
            self.stacked_widget.addWidget(widget)
        self.help = HelpPopup(self.window, lambda: db)
        self.findChildren = self.window.findChildren
        for name in ("show_screen", "_enter_timeout", "open_help", "open_how_it_works",
                     "_connect_help_buttons", "_current_screen_name", "_on_screen_timeout"):
            setattr(self, name, MethodType(getattr(PrintingSystemApp, name), self))
        self.timeouts.expired.connect(self._on_screen_timeout)
        self.check_paper_count_and_redirect = lambda: False
        self.check_ink_levels_and_redirect = lambda: False
        self.end_session = lambda: None
        self._connect_help_buttons()

    def note_activity(self):
        pass

    def advance(self, seconds):
        """Time passing, polled once a second like the real timer."""
        for _ in range(int(seconds)):
            self.clock.now += 1
            self.timeouts.poll()


@pytest.fixture
def kiosk(qapp, tmp_path, monkeypatch):
    path = str(tmp_path / "t.db")
    init_db(path)
    db = DatabaseManager(db_path=path)
    monkeypatch.setattr(homepage_module, 'DatabaseManager', lambda *a, **k: db)
    k = FakeKiosk(db)
    k.window.show()
    k.show_screen('homepage')
    yield k
    k.help.close()
    k.timeouts._timer.stop()
    k.window.close()
    db.close()


def homepage_header(kiosk):
    return kiosk.homepage_screen.view.findChildren(Header)[0]


class TestHelpOverlay:
    def test_help_opens_with_the_current_screens_text(self, kiosk):
        homepage_header(kiosk).help_button.click()
        overlay = OverlayDialog.active()
        assert kiosk.help.is_open and overlay is kiosk.help.overlay()
        assert HELP['homepage'].title in overlay.text()
        assert "PDF" in overlay.text()
        assert overlay.isVisible()

    def test_each_screens_help_says_something_different(self, kiosk):
        texts = {}
        for key in HELP:
            kiosk.open_help(key)
            texts[key] = kiosk.help.overlay().text()
            assert HELP[key].title in texts[key]
            kiosk.help.close()
        assert len(set(texts.values())) == len(HELP)

    def test_it_closes_on_its_own_button(self, kiosk):
        kiosk.open_help('homepage')
        kiosk.help.overlay().close_button.click()
        assert not kiosk.help.is_open and OverlayDialog.active() is None

    def test_any_show_screen_closes_it(self, kiosk):
        for destination in ('idle', 'usb', 'homepage', 'payment'):
            kiosk.show_screen('homepage')
            kiosk.open_help('homepage')
            assert kiosk.help.is_open
            kiosk.show_screen(destination)
            assert not kiosk.help.is_open and OverlayDialog.active() is None, destination

    def test_a_second_open_replaces_the_first(self, kiosk):
        kiosk.open_help('homepage')
        kiosk.open_help('usb')
        assert len(OverlayDialog._open) == 1
        assert HELP['usb'].title in OverlayDialog.active().text()

    def test_how_it_works_is_a_button_not_automatic(self, kiosk):
        assert not kiosk.help.is_open        # entering the homepage opened nothing
        kiosk.homepage_screen.view.how_it_works_button.click()
        overlay = OverlayDialog.active()
        assert kiosk.help.key == HOW_IT_WORKS
        for step in STEPS:
            assert step in overlay.text()
        for value in money.COINS + money.BILLS:
            assert f"{money.PESO}{value}" in overlay.text()

    def test_every_help_card_fits_the_panel(self, kiosk):
        for key in HELP:
            kiosk.open_help(key)
            card = kiosk.help.overlay().card
            assert card.sizeHint().height() <= 700, key   # of the 800px screen, with room around it
            assert card.width() <= 800
            kiosk.help.close()


class TestHelpAndTheTimeout:
    def test_homepage_does_not_time_out_while_help_is_open(self, kiosk):
        kiosk.open_help('homepage')
        kiosk.advance(300)
        assert kiosk.expired == [] and kiosk.warnings == []
        assert kiosk._current_screen_name() == 'homepage'

    def test_the_timeout_starts_over_when_help_closes(self, kiosk):
        kiosk.open_help('homepage')
        kiosk.advance(300)
        kiosk.help.close()
        kiosk.advance(1)                      # the poll that sees help is closed
        assert kiosk.timeouts.seconds_left() >= 58
        kiosk.advance(50)
        assert kiosk.expired == []

    def test_it_expires_normally_after_help_is_closed(self, kiosk):
        went = []
        kiosk.homepage_screen.main_app = SimpleNamespace(
            show_screen=went.append, open_how_it_works=lambda: None, note_activity=lambda: None)
        kiosk.open_help('homepage')
        kiosk.advance(300)
        kiosk.help.close()
        kiosk.advance(59)
        assert went == []
        kiosk.advance(2)
        assert went == ['idle']

    def test_homepages_own_busy_check_still_applies(self, kiosk):
        kiosk.homepage_screen._pin_dialog_open = True
        kiosk.advance(300)
        assert kiosk.timeouts.seconds_left() == 60     # busy: never expires, starts over
        kiosk.homepage_screen._pin_dialog_open = False

    def test_other_screens_hold_too(self, kiosk):
        for name in ('usb', 'wifi', 'email', 'scanner', 'scan_destination', 'file_browser',
                     'printing_options'):
            kiosk.show_screen(name)
            kiosk.open_help(name if name in HELP else 'homepage')
            kiosk.advance(500)
            assert kiosk.expired == [], name
            kiosk.help.close()

    def test_payment_keeps_its_timeout_and_warning_while_help_is_open(self, kiosk):
        kiosk.show_screen('payment')
        kiosk.open_help('payment')
        kiosk.advance(46)                              # warning_seconds (15) before 60
        assert kiosk.warnings, "the 'Still there?' prompt should still appear"
        kiosk.advance(15)
        assert kiosk.expired == ['payment']

    def test_buy_credit_keeps_its_timeout_while_help_is_open(self, kiosk):
        # Cash is in play here too: an expiry saves the money as credit, so Help can't hold it
        kiosk.show_screen('buy_credit')
        kiosk.open_help('buy_credit')
        kiosk.advance(61)
        assert kiosk.expired == ['buy_credit']

    def test_payment_timeout_action_closing_help_through_show_screen(self, kiosk):
        kiosk.show_screen('payment')
        kiosk.open_help('payment')
        kiosk.show_screen('homepage')                  # what payment's expiry action does
        assert not kiosk.help.is_open

    def test_payment_chip_is_raised_above_the_overlay(self, kiosk):
        kiosk.show_screen('payment')
        kiosk.open_help('payment')
        children = kiosk.window.children()
        assert children.index(kiosk.global_timer_label) > children.index(kiosk.help.overlay())


# ---- Wi-Fi ----------------------------------------------------------------------------


class TestWifiPhoneWarning:
    def test_the_wifi_screen_says_the_phone_may_complain(self, qapp):
        view = WifiScreenView()
        assert view.no_internet_note.text() == PHONE_WARNING
        assert "no internet" in PHONE_WARNING and "secure" in PHONE_WARNING
        assert "Stay connected" in PHONE_WARNING

    def test_the_portals_upload_page_says_it_too(self):
        page = (REPO / "SSP" / "webapp" / "templates" / "index.html").read_text(encoding="utf-8")
        text = " ".join(re.sub(r"<[^>]+>", " ", page).split())
        assert "no internet or isn't secure" in text
        assert "Stay connected" in text


# ---- the guide ------------------------------------------------------------------------


class TestCustomerGuide:
    guide = (REPO / "docs" / "guides" / "customer.md").read_text(encoding="utf-8")

    def test_it_uses_the_step_bars_labels(self):
        for number, name in enumerate(STEPS, 1):
            assert f"{number} {name}" in self.guide or f"**{name}**" in self.guide

    def test_it_lists_the_accepted_money(self):
        for value in money.COINS + money.BILLS:
            assert f"{money.PESO}{value}" in self.guide

    def test_it_has_the_phone_warning_and_all_four_ways_to_send_a_file(self):
        assert "no internet" in self.guide and "secure" in self.guide
        for way in ("USB", "Wi-Fi", "Email", "Scanner"):
            assert way in self.guide

    def test_the_sign_part_comes_before_a_clear_break(self):
        top, _, _rest = self.guide.partition("\n---\n")
        for name in STEPS:
            assert name in top
        assert f"{money.PESO}500" in top


# ---- the header chips and the homepage's button row ------------------------------------


class TestHeaderChips:
    def test_help_is_a_white_chip_in_the_timer_pills_style(self, qapp):
        from ui.theme import COLORS, chip_qss
        button = Header(help_key='payment').help_button
        style = " ".join(button.styleSheet().split())
        chip = " ".join(chip_qss("QPushButton#HelpButton").split())
        assert chip in style
        for part in (f"background-color: {COLORS['bg']}", f"color: {COLORS['text']}", "font-size: 18px",
                     "font-weight: bold", "border: none", "border-radius: 8px", "padding: 6px 14px"):
            assert part in style
        assert "?" in button.text() and "Help" in button.text()
        assert button.graphicsEffect().blurRadius() == 8

    def test_help_and_the_timer_chip_are_the_same_height_and_a_44px_target(self, qapp):
        from ui.theme import CHIP_HEIGHT
        header = Header(step=3, help_key='payment')
        assert header.help_button.height() >= 44
        assert header.help_button.height() == CHIP_HEIGHT

    def test_the_timer_chip_never_covers_help(self, qapp):
        from ui.theme import CHIP_HEIGHT, chip_qss
        from ui.widgets import TIMER_CHIP_RESERVE, add_chip_shadow
        header = Header(step=3, help_key='payment')
        header.resize(1422, 72)
        header.show()
        qapp.processEvents()
        chip = QLabel("Remaining Time: 60s", header)
        chip.setStyleSheet(chip_qss("QLabel"))
        chip.setMinimumHeight(CHIP_HEIGHT)
        add_chip_shadow(chip)
        chip.adjustSize()
        chip.move(header.width() - chip.width() - 28, (71 - chip.height()) // 2)
        assert not chip.geometry().intersects(header.help_button.geometry())
        assert chip.height() == header.help_button.height()
        assert chip.y() == header.help_button.y()           # level, so they read as a pair
        assert chip.width() + 28 <= TIMER_CHIP_RESERVE
        header.close()


class TestHomepageButtonRow:
    def test_three_buttons_in_one_row_of_one_size_that_do_not_overlap(self, qapp):
        from screens.homepage.view import HomepageScreenView
        view = HomepageScreenView()
        view.resize(1422, 800)
        view.show()
        qapp.processEvents()
        buttons = [view.how_it_works_button, view.buy_credit_button, view.voucher_balance_button]
        assert [b.text() for b in buttons] == ["How it works", "Buy print credit", "Check voucher balance"]
        assert len({b.width() for b in buttons}) == 1 and len({b.height() for b in buttons}) == 1
        assert len({b.mapTo(view, b.rect().topLeft()).y() for b in buttons}) == 1     # one row
        rects = [b.geometry() for b in buttons]
        for left, right in zip(rects, rects[1:]):
            assert left.right() < right.left()
        assert all(b.isVisible() and b.height() >= 44 for b in buttons)
        assert all(0 <= b.mapTo(view, b.rect().topLeft()).x() and
                   b.mapTo(view, b.rect().bottomRight()).x() <= view.width() for b in buttons)
        view.close()

    def test_how_it_works_and_buy_credit_each_do_their_own_thing(self, qapp):
        from screens.homepage.view import HomepageScreenView
        view = HomepageScreenView()
        seen = []
        view.how_it_works_clicked.connect(lambda: seen.append('how'))
        view.buy_credit_clicked.connect(lambda: seen.append('buy'))
        view.how_it_works_button.click()
        view.buy_credit_button.click()
        assert seen == ['how', 'buy']
