# flake8: noqa: F811

"""
Cancel printing (ADR 0013): the customer stops a job from the thank-you screen.

- PrinterThread cancels the CUPS job printing now, sends no more files, waits for
  the printer's count to settle (the sheet already started still prints, kiosk
  job 248) and reports print_cancelled(sheets out), not success or failure.
- print_refund.refund_cancelled_print refunds the sheets that didn't come out as
  one Voucher (status `cancelled`, revenue = the printed sheets).
- main_app.on_print_cancelled takes the paper off (+1 for a possible blank sheet)
  and shows the Voucher; no SMS and no error_log row.
- The thank-you screen shows Cancel printing until the last sheet is under way,
  and asks first.
"""
import os
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QDialog  # noqa: E402

import main_app as main_app_module  # noqa: E402
import managers.printer_thread as pt  # noqa: E402
from main_app import PrintingSystemApp  # noqa: E402
from managers.print_items import PrintItem  # noqa: E402
from managers.print_progress import PrintProgress, print_plan  # noqa: E402
from managers.print_refund import cancel_refund_amount, refund_cancelled_print  # noqa: E402
from managers.printer_thread import PrinterThread  # noqa: E402
from screens.thank_you.controller import CANCEL_CONFIRM_TEXT, ThankYouController  # noqa: E402
from screens.thank_you.model import ThankYouModel  # noqa: E402
from screens.voucher.model import VoucherModel  # noqa: E402
from tests.test_multi_file_print_flow import outcome_app, paid_job  # noqa: E402,F401
from tests.test_payment_change_flow import PDF, db, qapp  # noqa: E402,F401
from tests.test_printer_thread_items import (  # noqa: E402,F401
    PRINTER, FakeCups, items, private_temp_dir,
)
from ui.dialogs import OverlayDialog  # noqa: E402


# ---- the printer thread ---------------------------------------------------------------

class Printer:
    """The printer's lifetime count: `count`, or the next of `coming` while there are any."""

    def __init__(self, count=100):
        self.count = count
        self.coming = []

    def read(self):
        if self.coming:
            self.count = self.coming.pop(0)
        return self.count


def record(thread):
    events = []
    thread.file_started.connect(lambda p, t: events.append(("started", p)))
    thread.file_printed.connect(lambda p, path: events.append(("printed", p)))
    thread.print_success.connect(lambda: events.append(("success",)))
    thread.print_failed.connect(lambda m: events.append(("failed", m)))
    thread.print_cancelled.connect(lambda n: events.append(("cancelled", n)))
    return events


def counted_thread(items, printer):
    return PrinterThread(items, PRINTER, progress=PrintProgress(None, None, read_count=printer.read))


class TestPrinterThreadCancel:
    # The fixture's items print c (3 sheets), then b (3), then a (6): 12 sheets.

    def test_cancel_while_a_file_prints_stops_it_and_waits_for_the_count(
            self, qapp, items, monkeypatch, private_temp_dir):
        printer = Printer(100)
        thread = counted_thread(items, printer)

        def on_submit(n):
            if n == 1:
                printer.count = 103          # file 3's three sheets
            else:
                thread.request_cancel()      # the customer cancels during file 2
                printer.coming = [104, 105]  # the sheet already started still comes out
        cups = FakeCups(on_submit=on_submit)
        monkeypatch.setattr(pt.subprocess, 'run', cups.run)
        events = record(thread)

        thread.run()

        assert events == [("started", 3), ("printed", 3), ("started", 2), ("cancelled", 5)]
        assert len(cups.submitted) == 2 and cups.cancelled == [f"{PRINTER}-2"]

    def test_cancel_between_files_cancels_nothing_at_cups(self, qapp, items, monkeypatch, private_temp_dir):
        printer = Printer(100)
        thread = counted_thread(items, printer)
        cups = FakeCups(on_submit=lambda n: setattr(printer, 'count', 103))
        monkeypatch.setattr(pt.subprocess, 'run', cups.run)
        events = record(thread)
        thread.file_printed.connect(lambda p, path: thread.request_cancel())

        thread.run()

        assert events == [("started", 3), ("printed", 3), ("cancelled", 3)]
        assert len(cups.submitted) == 1 and cups.cancelled == []

    def test_cancel_before_anything_was_sent(self, qapp, items, monkeypatch, private_temp_dir):
        thread = counted_thread(items, Printer(100))
        cups = FakeCups()
        monkeypatch.setattr(pt.subprocess, 'run', cups.run)
        events = record(thread)
        thread.request_cancel()

        thread.run()

        assert events == [("cancelled", 0)] and cups.submitted == []
        assert os.listdir(private_temp_dir) == []   # every temporary PDF deleted

    def test_without_a_count_waits_for_the_job_to_leave_the_queue_and_reports_unknown(
            self, qapp, items, monkeypatch, private_temp_dir):
        thread = PrinterThread(items, PRINTER, progress=PrintProgress(None, None, read_count=lambda: None))
        cups = FakeCups(fail_job=1, on_submit=lambda n: thread.request_cancel())   # stays queued
        monkeypatch.setattr(pt.subprocess, 'run', cups.run)
        slept = []
        monkeypatch.setattr(pt.time, 'sleep', slept.append)
        events = record(thread)

        thread.run()

        assert events == [("started", 3), ("cancelled", -1)]
        assert cups.cancelled == [f"{PRINTER}-1"]
        assert sum(slept) <= PrinterThread.CANCEL_MAX_SECONDS + 1

    def test_the_count_gives_up_after_the_longest_wait(self, qapp, items, monkeypatch, private_temp_dir):
        printer = Printer(100)
        thread = counted_thread(items, printer)
        moving = iter(range(101, 200))
        monkeypatch.setattr(printer, 'read', lambda: next(moving) if thread.cancel_requested else 100)
        thread.progress.read_count = printer.read
        cups = FakeCups(on_submit=lambda n: thread.request_cancel())
        monkeypatch.setattr(pt.subprocess, 'run', cups.run)
        events = record(thread)

        thread.run()

        [(kind, sheets)] = [e for e in events if e[0] == "cancelled"]
        assert sheets == 12   # never settled; capped at the job's sheets

    def test_sim_mode_can_cancel(self, qapp, items, monkeypatch, private_temp_dir):
        monkeypatch.setenv('SIM_MODE', 'true')
        thread = PrinterThread(items, PRINTER)
        events = record(thread)
        thread.file_started.connect(lambda p, t: thread.request_cancel())

        thread.run()

        assert events == [("started", 3), ("cancelled", -1)]

    def test_printer_manager_forwards_the_cancel(self, qapp):
        from managers.printer_manager import PrinterManager
        manager = PrinterManager.__new__(PrinterManager)
        asked = []
        manager.print_thread = SimpleNamespace(isRunning=lambda: True, request_cancel=lambda: asked.append(1))
        assert manager.cancel_print() is True and asked == [1]
        manager.print_thread = SimpleNamespace(isRunning=lambda: False, request_cancel=lambda: asked.append(2))
        assert manager.cancel_print() is False and asked == [1]
        manager.print_thread = None
        assert manager.cancel_print() is False


# ---- the refund ------------------------------------------------------------------------

def plan_of(items):
    return print_plan(items)


# paid_job's three files print 3 (1 sheet, P2), 2 (3 sheets, P3 each), 1 (2 sheets, P2 each): P15.

class TestRefund:
    def test_amount_by_sheets_or_by_files_not_sent(self, db):
        items = paid_job(db, MagicMock())
        plan = plan_of(items)
        assert cancel_refund_amount(plan, 3, 2) == 3 + 4          # one sheet of file 2, all of file 1
        assert cancel_refund_amount(plan, None, 2) == 4           # file 1, not yet sent
        assert cancel_refund_amount(plan, None, None) == 15       # nothing sent
        assert cancel_refund_amount(plan, 6, 1) == 0

    def test_cancelled_with_a_voucher_for_the_sheets_that_didnt_come_out(self, db):
        items = paid_job(db, MagicMock())
        db.set_transaction_file_status("ref1", 3, 'printed')

        outcome = refund_cancelled_print(db, "ref1", plan_of(items), 3, 2, [3])

        assert outcome.applied and outcome.voucher.value == 7
        row = db.get_transaction_by_ref("ref1")
        assert (row['status'], row['voucher_issued'], row['revenue']) == ('cancelled', 7, 8)
        assert "3 of 6 sheets came out" in row['error_message']
        assert [f['status'] for f in db.get_transaction_files("ref1")] == ['not_printed', 'cancelled', 'printed']
        assert {r['source']: r['revenue'] for r in db.get_accounting_summary()}['usb'] == 8
        assert db.get_change_and_voucher_totals()['voucher_issued'] == 7
        assert db.count_unresolved_errors() == 0

    def test_applies_once(self, db):
        items = paid_job(db, MagicMock())
        refund_cancelled_print(db, "ref1", plan_of(items), 3, 2, [3])
        again = refund_cancelled_print(db, "ref1", plan_of(items), 0, 2, [3])
        assert not again.applied and again.voucher is None
        assert db.get_transaction_by_ref("ref1")['voucher_issued'] == 7

    def test_every_sheet_out_gives_nothing_back(self, db):
        items = paid_job(db, MagicMock())
        outcome = refund_cancelled_print(db, "ref1", plan_of(items), 6, 1, [3, 2])
        assert outcome.applied and outcome.voucher is None and outcome.amount == 0
        assert db.get_transaction_by_ref("ref1")['revenue'] == 15

    def test_vouchers_off_is_refused_and_alerted(self, db, monkeypatch):
        import managers.print_refund as pr
        alerts = []
        monkeypatch.setattr(pr, '_alert', lambda *a: alerts.append(a))
        db.update_setting('vouchers_enabled', 0)
        items = paid_job(db, MagicMock())
        outcome = refund_cancelled_print(db, "ref1", plan_of(items), 0, 3, [])
        assert outcome.voucher_failed and outcome.amount == 15 and alerts
        assert db.get_transaction_by_ref("ref1")['revenue'] == 0

    def test_clears_the_payment_journal(self, db):
        from managers.payment_journal import PaymentJournal, read_entries
        items = paid_job(db, MagicMock())
        PaymentJournal(db.db_path).record("j1", {20: 1}, 15, {'source': 'usb'}, payment_ref="ref1")
        assert [e['payment_ref'] for e in read_entries(db.conn)] == ["ref1"]
        refund_cancelled_print(db, "ref1", plan_of(items), 1, 3, [])
        assert read_entries(db.conn) == []


# ---- main_app ---------------------------------------------------------------------------

@pytest.fixture
def app(outcome_app, monkeypatch):
    import managers.sms_manager as sms
    monkeypatch.setattr(sms, 'send_printing_error_sms', lambda *a: pytest.fail("SMS sent for a cancel"))
    outcome_app._update_paper_count_after_print = MagicMock()
    outcome_app._trigger_ink_analysis = MagicMock()
    outcome_app._take_paper_for_cancel = lambda *a: PrintingSystemApp._take_paper_for_cancel(outcome_app, *a)
    return outcome_app


def printed_file_3_then_started_2(app):
    PrintingSystemApp.on_file_started(app, 3, 3)
    PrintingSystemApp.on_file_printed(app, 3, "/tmp/printjob-3.pdf")
    PrintingSystemApp.on_file_started(app, 2, 3)
    app._update_paper_count_after_print.reset_mock()


class TestMainApp:
    def test_refunds_the_rest_and_takes_the_sheets_out_plus_one(self, app, db):
        paid_job(db, app)
        printed_file_3_then_started_2(app)

        PrintingSystemApp.on_print_cancelled(app, 3)

        row = db.get_transaction_by_ref("ref1")
        assert (row['status'], row['voucher_issued']) == ('cancelled', 7)
        app._update_paper_count_after_print.assert_called_once_with(2 + 1)   # file 3's sheet was taken already
        kwargs = app.voucher_screen.show_issued.call_args.kwargs
        assert kwargs['reason'] == VoucherModel.CANCELLED and kwargs['sheet_counts'] == (3, 6)
        app.show_screen.assert_called_with('voucher')
        assert app.current_print_job is None

    def test_no_count_refunds_the_files_not_sent_and_takes_the_whole_file_printing(self, app, db):
        paid_job(db, app)
        printed_file_3_then_started_2(app)

        PrintingSystemApp.on_print_cancelled(app, -1)

        assert db.get_transaction_by_ref("ref1")['voucher_issued'] == 4
        app._update_paper_count_after_print.assert_called_once_with(3 + 1)
        assert app.voucher_screen.show_issued.call_args.kwargs['sheet_counts'] == (None, 6)

    def test_between_files_takes_no_paper(self, app, db):
        paid_job(db, app)
        PrintingSystemApp.on_file_started(app, 3, 3)
        PrintingSystemApp.on_file_printed(app, 3, "/tmp/printjob-3.pdf")
        app._update_paper_count_after_print.reset_mock()

        PrintingSystemApp.on_print_cancelled(app, 1)

        app._update_paper_count_after_print.assert_not_called()
        assert db.get_transaction_by_ref("ref1")['voucher_issued'] == 13

    def test_nothing_owed_says_so_on_the_thank_you_screen(self, app, db):
        paid_job(db, app)
        printed_file_3_then_started_2(app)

        PrintingSystemApp.on_print_cancelled(app, 6)

        app.voucher_screen.show_issued.assert_not_called()
        app.thank_you_screen.show_cancelled.assert_called_once()


# ---- the thank-you screen ----------------------------------------------------------------

class FakeManager:
    def __init__(self):
        self.cancelled = 0
        self.running = True

    def cancel_print(self):
        if not self.running:
            return False
        self.cancelled += 1
        return True


@pytest.fixture
def model(qapp):
    m = ThankYouModel()
    m.main_app = SimpleNamespace(printer_manager=FakeManager())
    m.current_state = "waiting"
    m.shown = []
    m.status_updated.connect(lambda t, b: m.shown.append((t, b)))
    m._set_can_cancel(True)
    yield m
    m.redirect_timer.stop()


class TestThankYouButton:
    def test_hides_once_the_last_sheet_is_under_way(self, model):
        model._on_sheets_done(0, 5)
        model._on_file_started(1, 1)       # the count is followed: the file doesn't matter
        assert model.can_cancel
        model._on_sheets_done(4, 5)
        assert not model.can_cancel

    def test_a_one_sheet_job_never_shows_it(self, model):
        model._on_sheets_done(0, 1)
        assert not model.can_cancel

    def test_without_a_count_hides_once_the_last_file_is_sent(self, model):
        model._on_file_started(3, 3)
        model._on_file_started(2, 3)
        assert model.can_cancel
        model._on_file_started(1, 3)
        assert not model.can_cancel

    def test_hides_on_success_or_failure(self, model):
        model._on_print_success()
        assert not model.can_cancel
        model._set_can_cancel(True)
        model.current_state = "waiting"
        model.show_printing_error("Paper jam detected")
        assert not model.can_cancel

    def test_request_asks_the_thread_and_says_it_is_stopping(self, model):
        model._on_sheets_done(2, 10)
        assert model.request_cancel() is True
        assert model.main_app.printer_manager.cancelled == 1 and not model.can_cancel
        assert model.shown[-1][0] == ThankYouModel.CANCEL_TITLE and "2 of 10 pages done" in model.shown[-1][1]
        model._on_sheets_done(3, 10)       # the sheet already started
        assert "3 of 10 pages done" in model.shown[-1][1]
        assert model.request_cancel() is False and model.main_app.printer_manager.cancelled == 1

    def test_too_late_does_nothing(self, model):
        model.main_app.printer_manager.running = False
        assert model.request_cancel() is False and not model.cancel_requested

    def test_nothing_to_give_back(self, model):
        model.show_cancelled()
        assert model.shown[-1][0] == "Printing cancelled" and model.redirect_timer.isActive()


class TestThankYouConfirm:
    @pytest.fixture
    def screen(self, qapp):
        main_app = SimpleNamespace(printer_manager=FakeManager())
        c = ThankYouController(main_app)
        c.model.current_state = "waiting"
        c.model._set_can_cancel(True)
        yield c
        while OverlayDialog.active():
            OverlayDialog.active().reject()

    def test_shows_with_the_button_and_asks_first(self, screen):
        assert not screen.view.cancel_printing_button.isHidden()
        screen.view.cancel_printing_button.click()
        dialog = OverlayDialog.active()
        assert CANCEL_CONFIRM_TEXT in dialog.text()
        assert screen.main_app.printer_manager.cancelled == 0

        [keep, cancel] = dialog.buttons()
        cancel.click()

        assert screen.main_app.printer_manager.cancelled == 1
        assert screen.view.cancel_printing_button.isHidden()

    def test_keep_printing_cancels_nothing(self, screen):
        screen.view.cancel_printing_button.click()
        OverlayDialog.active().buttons()[0].click()
        assert screen.main_app.printer_manager.cancelled == 0 and screen.model.can_cancel

    def test_a_job_that_ends_while_asking_closes_the_question(self, screen):
        screen.view.cancel_printing_button.click()
        dialog = OverlayDialog.active()
        screen.model._on_print_success()
        assert OverlayDialog.active() is None and dialog.result() == QDialog.Rejected
        assert screen.main_app.printer_manager.cancelled == 0


# ---- the voucher screen ---------------------------------------------------------------------

class TestVoucherCopy:
    def test_says_how_many_pages_printed(self):
        m = VoucherModel()
        m.set_voucher(SimpleNamespace(value=7, display_code="ABCD", qr_bytes=None, expires_at=None),
                      VoucherModel.CANCELLED)
        m.set_sheet_counts(3, 6)
        assert m.title() == "Printing cancelled"
        assert m.body() == "3 of 6 pages printed. We've issued a voucher worth \u20b17 for the pages that didn't print."

    def test_unknown_count_and_failure(self):
        m = VoucherModel()
        m.set_failure(4, VoucherModel.CANCELLED)
        m.set_sheet_counts(None, 6)
        assert m.body().startswith("We couldn't issue a voucher for the pages that didn't print, worth \u20b14.")
