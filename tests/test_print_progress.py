# flake8: noqa: F811
"""
Pages printed before a power cut (issue #182), the boot-time cancel of print
jobs left from before a restart (issue #181), and the pages-done count on the
thank-you screen (issue #186).

The printer's lifetime page count is faked; the payment runs for real in
SIM_MODE as in test_power_loss_recovery.py, and the "cut" is the print simply
never reporting back.
"""
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from managers import payment_recovery as recovery  # noqa: E402
from managers import printer_counter  # noqa: E402
import managers.printer_thread as pt  # noqa: E402
from managers.payment_journal import PaymentJournal, read_entries  # noqa: E402
from managers.print_items import PrintItem  # noqa: E402
from managers.print_progress import (  # noqa: E402
    PrintProgress, describe_printed, owed_for, page_prices, print_plan, sheets_of_printed_files,
)
from managers.printer_counter import parse_total_impressions, usage_url_for  # noqa: E402
from managers.printer_thread import PrinterThread  # noqa: E402
from screens.thank_you.model import ThankYouModel  # noqa: E402
from tests.test_payment_change_flow import (  # noqa: E402,F401
    db, kiosk, pay, qapp, sms, stock_hoppers,
)
from tests.test_printer_thread_items import (  # noqa: E402,F401
    PRINTER, FakeCups, items, private_temp_dir,
)

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def no_start_read_pause(monkeypatch):
    """An unreadable printer is retried START_READ_DELAY apart; not in these tests."""
    monkeypatch.setattr(PrintProgress, 'START_READ_DELAY', 0)

# Trimmed from the kiosk's HP Smart Tank 660-670, 2026-12-01
USAGE_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<pudyn:ProductUsageDyn xmlns:dd="http://www.hp.com/schemas/imaging/con/dictionaries/1.0/"
  xmlns:dd2="http://www.hp.com/schemas/imaging/con/dictionaries/2008/10/10"
  xmlns:pudyn="http://www.hp.com/schemas/imaging/con/ledm/productusagedyn/2007/12/11">
  <dd:Version><dd:Revision>SVN-IPG-LEDM.119</dd:Revision></dd:Version>
  <pudyn:PrinterSubunit>
    <dd:TotalImpressions PEID="5082">1352</dd:TotalImpressions>
    <dd:MonochromeImpressions>900</dd:MonochromeImpressions>
    <pudyn:UsageByMedia>
      <dd:TotalImpressions>0</dd:TotalImpressions>
      <dd:MediaSizeName>na_executive_7.25x10.5in</dd:MediaSizeName>
    </pudyn:UsageByMedia>
  </pudyn:PrinterSubunit>
</pudyn:ProductUsageDyn>"""


# ---- reading the printer's count ------------------------------------------------

class TestPrinterCounter:
    def test_reads_the_printer_total_not_a_paper_size_total(self):
        assert parse_total_impressions(USAGE_XML) == 1352

    @pytest.mark.parametrize("body", [b"", b"not xml", b"<a><b/></a>",
                                      b"<x><PrinterSubunit><TotalImpressions>n/a</TotalImpressions></PrinterSubunit></x>"])
    def test_anything_else_is_unknown(self, body):
        assert parse_total_impressions(body) is None

    def test_usage_address_is_the_ipp_bridge_s(self):
        assert usage_url_for("ipp://localhost:60000/ipp/print") == "http://localhost:60000/DevMgmt/ProductUsageDyn.xml"
        assert usage_url_for("usb://HP/Smart") is None
        assert usage_url_for(None) is None

    def test_sim_mode_reads_nothing(self, monkeypatch):
        monkeypatch.setenv('SIM_MODE', 'true')
        monkeypatch.setattr(printer_counter, '_usage_url', lambda name: pytest.fail("asked the printer"))
        assert printer_counter.read_page_count(PRINTER) is None

    def test_a_printer_that_doesnt_answer_is_unknown(self, monkeypatch):
        monkeypatch.setenv('SIM_MODE', 'false')
        monkeypatch.setattr(printer_counter, '_usage_url', lambda name: "http://127.0.0.1:9/DevMgmt/x.xml")
        assert printer_counter.read_page_count(PRINTER, timeout=0.5) is None

    def test_why_it_cant_be_read_is_logged_once_per_reason(self, monkeypatch, capsys):
        # Kiosk 2026-12-03: the running app never got a count and said nothing about why.
        monkeypatch.setenv('SIM_MODE', 'false')
        monkeypatch.setattr(printer_counter, '_last_problem', None)
        monkeypatch.setattr(printer_counter, '_usage_url', lambda name: "http://127.0.0.1:9/DevMgmt/x.xml")
        for _ in range(3):
            printer_counter.read_page_count(PRINTER, timeout=0.5)
        logged = [line for line in capsys.readouterr().out.splitlines() if "page count" in line]
        assert len(logged) == 1 and logged[0].startswith("Printer page count unreadable: ")

        monkeypatch.setattr(printer_counter, '_usage_url', lambda name: None)
        printer_counter.read_page_count(PRINTER)
        assert "no IPP address" in capsys.readouterr().out

    def test_coming_back_is_logged(self, monkeypatch, capsys):
        monkeypatch.setenv('SIM_MODE', 'false')
        monkeypatch.setattr(printer_counter, '_last_problem', "URLError: refused")
        monkeypatch.setattr(printer_counter, '_usage_url', lambda name: "http://printer/x.xml")

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return USAGE_XML
        monkeypatch.setattr(printer_counter.urllib.request, 'urlopen', lambda url, timeout: Response())
        assert printer_counter.read_page_count(PRINTER) == 1352
        assert "Printer page count readable again" in capsys.readouterr().out


# ---- the print plan ---------------------------------------------------------------

def color_item(prices, copies=1):
    """A Color item whose pages are priced one by one, as print options does."""
    pages = sorted(prices)
    return PrintItem({'path': 'x.pdf'}, pages, copies=copies, color_mode="Color",
                     cost=sum(prices.values()) * copies,
                     analysis={'page_analysis': {p: {'final_price': v} for p, v in prices.items()}})


class TestPrintPlan:
    def test_sheets_in_the_order_they_come_out(self):
        first = PrintItem({'path': 'a.pdf'}, [1, 2], copies=2, cost=8)       # B&W, 2 each
        second = color_item({1: 10, 2: 2})
        plan = print_plan([first, second])
        # file 2 first (last first), pages last first; then file 1's two collated copies
        assert [(pos, page) for pos, page, _ in plan] == [(2, 2), (2, 1), (1, 2), (1, 1), (1, 2), (1, 1)]
        assert [price for _, _, price in plan] == [2, 10, 2, 2, 2, 2]

    def test_per_page_prices_that_dont_add_up_fall_back_to_an_even_share(self):
        item = color_item({1: 10, 2: 2})
        item.cost = 9
        assert page_prices(item) == {1: 4.5, 2: 4.5}

    def test_owed_is_the_price_of_the_sheets_that_didnt_come_out(self):
        plan = print_plan([color_item({1: 10, 2: 2, 3: 10})])    # out: 3, 2, 1
        assert owed_for(plan, 0) == 22
        assert owed_for(plan, 2) == 10          # page 1 (₱10) still in the printer
        assert owed_for(plan, 3) == owed_for(plan, 99) == 0
        assert owed_for(plan, -4) == 22

    def test_files_marked_printed_are_the_plans_first_sheets(self):
        plan = print_plan([PrintItem({'path': 'a'}, [1, 2], cost=4), PrintItem({'path': 'b'}, [1], copies=3, cost=6)])
        assert sheets_of_printed_files(plan, {2}) == 3
        assert sheets_of_printed_files(plan, {1}) == 0    # file 1 comes out last
        assert sheets_of_printed_files(plan, {1, 2}) == 5

    def test_describes_what_came_out(self):
        plan = print_plan([PrintItem({'path': 'a'}, list(range(1, 11)), cost=20)])
        assert describe_printed(plan, 3) == "3 of 10 sheets came out (file 1: pages 10, 9, 8)"
        assert describe_printed(plan, 0) == "0 of 10 sheets came out"


# ---- the printer thread saving progress ----------------------------------------------

class FakeJournal:
    def __init__(self):
        self.calls = []

    def print_started(self, ref, plan, count):
        self.calls.append(('started', ref, len(plan), count))

    def sheets_seen(self, ref, sheets):
        self.calls.append(('seen', ref, sheets))


class TestPrintProgress:
    def test_saves_the_start_count_then_each_change(self):
        counts = iter([100, 100, 101, 101, 103])
        journal, settled = FakeJournal(), []
        progress = PrintProgress(journal, "ref", read_count=lambda: next(counts), settle_pending=settled.append)
        progress.started([PrintItem({'path': 'a'}, [1, 2, 3], cost=6)])
        for _ in range(4):
            progress.poll()
        assert settled == [100]   # earlier cuts settled with the count read before this job
        assert journal.calls == [('started', 'ref', 3, 100), ('seen', 'ref', 1), ('seen', 'ref', 3)]

    def test_an_unreadable_printer_saves_the_plan_and_no_progress(self):
        journal = FakeJournal()
        progress = PrintProgress(journal, "ref", read_count=lambda: None)
        progress.started([PrintItem({'path': 'a'}, [1], cost=2)])
        progress.poll()
        assert journal.calls == [('started', 'ref', 1, None)]

    def test_never_raises(self):
        def broken():
            raise OSError("printer gone")
        progress = PrintProgress(FakeJournal(), "ref", read_count=broken)
        progress.started([PrintItem({'path': 'a'}, [1], cost=2)])
        progress.poll()

    def test_printer_thread_starts_it_before_the_first_job_and_polls_while_waiting(
            self, qapp, items, monkeypatch, private_temp_dir):
        cups, order = FakeCups(), []
        monkeypatch.setattr(pt.subprocess, 'run', cups.run)

        class Recorder:
            counting = False

            def started(self, job_items):
                order.append(('started', len(cups.submitted), len(job_items)))

            def poll(self):
                order.append(('poll', len(cups.submitted)))

            def sheets_through(self, position):
                return 0

        PrinterThread(items, PRINTER, progress=Recorder()).run()
        assert order[0] == ('started', 0, 3)
        assert {('poll', n) for n in (1, 2, 3)} <= set(order)


# ---- pages done on the thank-you screen (#186) -------------------------------------

class TestPagesDone:
    def test_progress_counts_without_a_payment_and_reports_only_changes(self):
        counts = iter([50, 50, 51, 53])
        progress = PrintProgress(None, None, read_count=lambda: next(counts))
        progress.started([PrintItem({'path': 'a'}, [1, 2, 3], cost=6)])
        assert (progress.counting, progress.total) == (True, 3)
        assert [progress.poll() for _ in range(3)] == [None, 1, 3]

    def test_an_unreadable_printer_reports_nothing(self):
        progress = PrintProgress(None, None, read_count=lambda: None)
        progress.started([PrintItem({'path': 'a'}, [1], cost=2)])
        assert progress.counting is False and progress.poll() is None

    def test_printer_thread_signals_the_start_and_each_change(self, qapp, items, monkeypatch, private_temp_dir):
        cups = FakeCups()
        monkeypatch.setattr(pt.subprocess, 'run', cups.run)
        # The count goes up by one on each status check: the job's 12 sheets
        # (3 pages x 2 copies, 3 pages, 1 page x 3) are out before the last file leaves the queue.
        counter = iter(range(200, 300))
        thread = PrinterThread(items, PRINTER, progress=PrintProgress(None, None, read_count=lambda: next(counter)))
        done = []
        thread.sheets_done.connect(lambda d, t: done.append((d, t)))

        thread.run()

        assert done[0] == (0, 12)
        assert [d for d, _ in done] == sorted(d for d, _ in done)
        assert done[-1] == (12, 12) and {t for _, t in done} == {12}

    def test_no_count_means_no_signal(self, qapp, items, monkeypatch, private_temp_dir):
        monkeypatch.setattr(pt.subprocess, 'run', FakeCups().run)
        thread = PrinterThread(items, PRINTER, progress=PrintProgress(None, None, read_count=lambda: None))
        done = []
        thread.sheets_done.connect(lambda d, t: done.append(d))
        thread.run()
        assert done == []

    @pytest.fixture
    def screen(self, qapp):
        model = ThankYouModel()
        model.current_state = "waiting"
        model.shown = []
        model.status_updated.connect(lambda title, text: model.shown.append(text))
        yield model
        model.redirect_timer.stop()

    def test_one_file(self, screen):
        screen._on_file_started(1, 1)
        screen._on_sheets_done(0, 10)
        screen._on_sheets_done(4, 10)
        screen.show_waiting_for_print()   # after the job is sent: keeps the count
        assert screen.shown == ["Printing: 0 of 10 pages done", "Printing: 4 of 10 pages done",
                                "Printing: 4 of 10 pages done"]

    def test_several_files(self, screen):
        screen._on_sheets_done(0, 10)
        screen._on_file_started(3, 3)
        screen._on_sheets_done(2, 10)
        screen._on_file_started(2, 3)
        assert screen.shown[1:] == ["Printing file 1 of 3 · 0 of 10 pages done",
                                    "Printing file 1 of 3 · 2 of 10 pages done",
                                    "Printing file 2 of 3 · 2 of 10 pages done"]

    def test_a_finished_or_failed_screen_is_left_alone(self, screen):
        screen.current_state = "completed"
        screen._on_sheets_done(10, 10)
        screen.current_state = "error"
        screen._on_sheets_done(10, 10)
        assert screen.shown == []

    def test_a_new_print_starts_with_no_count(self, screen):
        screen._on_sheets_done(10, 10)
        screen.pages_text = ""   # on_enter resets it for the next customer
        screen.show_waiting_for_print()
        assert screen.shown[-1] == "Your document is being processed."


# ---- recovery: what's owed ------------------------------------------------------------

PLAN = [[1, page, 2.0] for page in range(10, 0, -1)]   # one 10-page file, ₱2 a sheet


def cut_mid_print(kiosk, db, count_start=1357, seen=None):
    """A paid 10-sheet print, cut off after the printer thread saved its plan."""
    main_app, model = kiosk
    stock_hoppers(db, ones=20, fives=20)
    pay(main_app, model, 0)
    journal = PaymentJournal(db.db_path)
    journal.print_started(model.payment_ref, PLAN, count_start)
    if seen is not None:
        journal.sheets_seen(model.payment_ref, seen)
    [result] = recovery.recover_interrupted_payments(db)
    [row] = recovery.owed_payments(db)
    return result, row


class TestRecoveryByPage:
    def test_journal_holds_the_plan_and_progress(self, kiosk, db):
        main_app, model = kiosk
        stock_hoppers(db, ones=20, fives=20)
        pay(main_app, model, 0)
        journal = PaymentJournal(db.db_path)
        journal.print_started(model.payment_ref, PLAN, 1357)
        journal.sheets_seen(model.payment_ref, 2)
        [entry] = read_entries(db.conn)
        assert (entry['print_plan'], entry['printer_count_start'], entry['sheets_seen']) == (PLAN, 1357, 2)

    def test_startup_owes_all_but_the_sheets_seen_and_waits_for_the_printer(self, kiosk, db):
        _, row = cut_mid_print(kiosk, db, seen=3)
        assert row['amount_owed'] == 14
        assert (row['sheets_printed'], row['sheets_from'], row['count_pending']) == (3, 'progress', 1)
        text = recovery.alert_message(row)
        assert "P14 at most owed" in text

    def test_the_printer_s_count_sets_what_is_owed(self, kiosk, db):
        # The kiosk test: 3 sheets out, the 4th half printed and not counted
        cut_mid_print(kiosk, db, seen=2)
        assert recovery.check_printer_counts(db, read_count=lambda: 1360) == 1
        [row] = recovery.owed_payments(db)
        assert row['amount_owed'] == 14
        assert (row['sheets_printed'], row['sheets_from'], row['count_pending']) == (3, 'printer', 0)
        assert recovery.printed_summary(row) == (
            "Printer's page count: 3 of 10 sheets came out (file 1: pages 10, 9, 8).")

    def test_a_printer_that_doesnt_answer_changes_nothing_and_is_asked_again(self, kiosk, db):
        cut_mid_print(kiosk, db, seen=3)
        assert recovery.check_printer_counts(db, read_count=lambda: None) == 0
        [row] = recovery.owed_payments(db)
        assert (row['amount_owed'], row['count_pending']) == (14, 1)
        assert "hasn't been asked yet" in recovery.printed_summary(row)

    def test_the_next_print_settles_it_even_without_a_count(self, kiosk, db):
        cut_mid_print(kiosk, db, seen=3)
        recovery.apply_printer_count_before_print(db.db_path, None)
        [row] = recovery.owed_payments(db)
        assert (row['amount_owed'], row['count_pending'], row['sheets_from']) == (14, 0, 'progress')
        assert "count isn't available" in recovery.printed_summary(row)
        # Later counts include the next customer's sheets: never used
        assert recovery.check_printer_counts(db, read_count=lambda: 1367) == 0
        assert recovery.owed_payments(db)[0]['amount_owed'] == 14

    def test_the_next_print_uses_its_count_when_there_is_one(self, kiosk, db):
        cut_mid_print(kiosk, db, seen=0)
        recovery.apply_printer_count_before_print(db.db_path, 1362)
        [row] = recovery.owed_payments(db)
        assert (row['amount_owed'], row['sheets_printed']) == (10, 5)

    def test_every_sheet_out_means_nothing_owed(self, kiosk, db):
        cut_mid_print(kiosk, db, seen=9)
        assert recovery.check_printer_counts(db, read_count=lambda: 1367) == 1
        assert recovery.owed_payments(db) == []
        settled = db.conn.execute("SELECT * FROM interrupted_payments").fetchone()
        assert (settled['status'], settled['settled_how'], settled['amount_owed']) == ('settled', 'printed', 0)

    def test_a_count_below_the_start_is_not_used(self, kiosk, db):
        cut_mid_print(kiosk, db, seen=1)
        assert recovery.check_printer_counts(db, read_count=lambda: 12) == 0   # another printer
        assert recovery.owed_payments(db)[0]['amount_owed'] == 18

    def test_without_a_starting_count_only_the_files_marked_printed_count(self, kiosk, db):
        _, row = cut_mid_print(kiosk, db, count_start=None)
        assert (row['amount_owed'], row['count_pending'], row['sheets_from']) == (20, 0, 'progress')
        assert "count isn't available" in recovery.printed_summary(row)

    def test_a_cut_while_paying_has_no_pages_to_report(self, kiosk, db):
        _, model = kiosk
        from tests.test_payment_change_flow import start_payment
        start_payment(model)
        model.on_coin_inserted(1)
        recovery.recover_interrupted_payments(db)
        [row] = recovery.owed_payments(db)
        assert recovery.printed_summary(row) is None and row['count_pending'] == 0


class TestPaperCount:
    def paper(self, db):
        return int(db.get_setting('paper_count'))

    def test_the_printer_s_count_takes_the_sheets_off(self, kiosk, db):
        db.update_setting('paper_count', 70)
        cut_mid_print(kiosk, db, seen=2)
        assert self.paper(db) == 70             # nothing taken until the count is settled
        recovery.check_printer_counts(db, read_count=lambda: 1360)
        assert self.paper(db) == 66             # 3 out, plus the half-printed one
        recovery.check_printer_counts(db, read_count=lambda: 1360)
        assert self.paper(db) == 66             # once

    def test_saved_progress_is_taken_off_when_the_next_print_gives_up_on_the_count(self, kiosk, db):
        db.update_setting('paper_count', 70)
        cut_mid_print(kiosk, db, seen=3)
        recovery.apply_printer_count_before_print(db.db_path, None)
        assert self.paper(db) == 66

    def test_all_printed_takes_them_all_and_no_half_printed_one(self, kiosk, db):
        db.update_setting('paper_count', 70)
        cut_mid_print(kiosk, db, seen=9)
        recovery.check_printer_counts(db, read_count=lambda: 1367)
        assert self.paper(db) == 60

    def test_files_that_finished_already_took_their_sheets(self, kiosk, db):
        # File 2 (3 sheets) came out first and was taken off as it finished
        plan = [[2, p, 2.0] for p in (3, 2, 1)] + [[1, p, 2.0] for p in range(7, 0, -1)]
        main_app, model = kiosk
        stock_hoppers(db, ones=20, fives=20)
        pay(main_app, model, 0)
        db.conn.execute("INSERT INTO transaction_files (payment_ref, position, file_name, pages, copies, "
                        "color_mode, cost, status) VALUES (?, 2, 'b.pdf', 3, 1, 'Color', 6, 'printed')",
                        (model.payment_ref,))
        db.conn.commit()
        db.update_setting('paper_count', 67)
        PaymentJournal(db.db_path).print_started(model.payment_ref, plan, 1000)
        recovery.recover_interrupted_payments(db)
        recovery.check_printer_counts(db, read_count=lambda: 1005)
        assert self.paper(db) == 64             # file 1's 2 sheets and the half-printed one
        assert recovery.owed_payments(db)[0]['amount_owed'] == 10


# ---- #181: cancel leftover jobs at boot ------------------------------------------------

class TestBootCancel:
    UNIT = REPO / "deploy" / "systemd" / "ssp-cancel-stale-print-jobs.service"
    SCRIPT = REPO / "scripts" / "install_print_cleanup_service.sh"

    def test_unit_cancels_every_job_once_cups_is_up_and_before_the_printer_bridge(self):
        text = self.UNIT.read_text()
        assert re.search(r"^After=.*\bcups\.service\b", text, re.M)
        assert re.search(r"^Before=.*\bipp-usb\.service\b", text, re.M)
        assert re.search(r"^Type=oneshot$", text, re.M)
        assert re.search(r"^ExecStart=/usr/bin/cancel -a$", text, re.M)
        assert re.search(r"^WantedBy=multi-user\.target$", text, re.M)

    def test_installer_is_executable_and_installs_that_unit(self):
        assert os.access(self.SCRIPT, os.X_OK)
        assert self.UNIT.name in self.SCRIPT.read_text()
