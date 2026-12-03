"""
A job that has left the CUPS queue may have printed, been cancelled or been
aborted (ADR 0013). PrinterThread confirms it printed: by the printer's own
page count when it can be read, else by the job state CUPS kept. The ipptool
answers below are from the kiosk, 2026-12-03 (jobs 245 and 246).
"""
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import managers.printer_thread as pt  # noqa: E402
from managers.print_items import PrintItem  # noqa: E402
from managers.print_progress import PrintProgress  # noqa: E402
from managers.printer_ipp import JobState, cups_job_state, job_number, parse_job_state  # noqa: E402
from managers.printer_thread import PrinterThread  # noqa: E402

PRINTER = "HP_Smart_Tank"
JOB = f"{PRINTER}-246"

# Trimmed from `ipptool -tv ipp://localhost/jobs/246 get-job-attributes.test`:
# 5 sheets, cancelled with 3 out, yet CUPS counts 5.
CANCELLED_246 = """\
"/usr/share/cups/ipptool/get-job-attributes.test":
    Get-Job-Attributes:
        job-uri (uri) = ipp://localhost:631/jobs/246
    Get job info with get-job-attributes                                 [PASS]
        status-code = successful-ok (successful-ok)
        job-id (integer) = 246
        job-state (enum) = canceled
        job-state-reasons (keyword) = job-canceled-by-user
        job-impressions-completed (integer) = 5
        job-media-sheets-completed (integer) = 5
        job-printer-state-message (textWithoutLanguage) = Unable to cancel print job.
        job-printer-state-reasons (keyword) = none
"""


def ipptool_answer(state, reasons):
    return (f"        job-state (enum) = {state}\n"
            f"        job-state-reasons (keyword) = {reasons}\n"
            f"        job-media-sheets-completed (integer) = 3\n")


COMPLETED_245 = ipptool_answer("completed", "job-completed-successfully")


class TestParseJobState:
    def test_cancelled_job_from_the_kiosk(self):
        state = parse_job_state(CANCELLED_246)
        assert (state.state, state.reasons) == ("canceled", ["job-canceled-by-user"])
        assert state.finished and not state.printed

    def test_completed_job_from_the_kiosk(self):
        state = parse_job_state(COMPLETED_245)
        assert state.printed and state.finished

    @pytest.mark.parametrize("state, reasons, printed", [
        ("completed", "job-completed-with-warnings", True),
        ("completed", "job-completed-with-errors", False),
        ("aborted", "aborted-by-system", False),
        ("completed", "job-completed-successfully,job-printing", True),
    ])
    def test_what_counts_as_printed(self, state, reasons, printed):
        assert parse_job_state(ipptool_answer(state, reasons)).printed is printed

    def test_job_sheets_none_is_not_mistaken_for_the_state(self):
        assert parse_job_state("        job-sheets (nameWithoutLanguage) = none\n") is None

    @pytest.mark.parametrize("text", ["", "EXPECTED: job-state\n", None])
    def test_no_state_is_none(self, text):
        assert parse_job_state(text) is None


def test_job_number():
    assert job_number("HP_Smart_Tank-248") == 248
    assert job_number("HP_Smart_Tank_580_590_series_5E0E1D_USB-2") == 2
    assert job_number("nonsense") is None


class TestCupsJobState:
    def test_asks_for_the_job_by_its_number(self, monkeypatch):
        calls = []

        def run(cmd, **kwargs):
            calls.append(cmd)
            return SimpleNamespace(returncode=0, stdout=CANCELLED_246, stderr="")
        monkeypatch.setattr(pt.subprocess, 'run', run)

        assert cups_job_state(JOB).state == "canceled"
        assert calls == [['ipptool', '-tv', 'ipp://localhost/jobs/246', 'get-job-attributes.test']]

    @pytest.mark.parametrize("error", [FileNotFoundError("ipptool"), pt.subprocess.TimeoutExpired('ipptool', 5)])
    def test_never_raises(self, monkeypatch, error):
        def run(cmd, **kwargs):
            raise error
        monkeypatch.setattr(pt.subprocess, 'run', run)
        assert cups_job_state(JOB) is None


class FakeCups:
    """The job is already gone from `lpstat -o`; ipptool answers `job_answer`."""

    def __init__(self, job_answer=""):
        self.job_answer = job_answer

    def run(self, cmd, **kwargs):
        if cmd[0] == 'ipptool':
            return SimpleNamespace(returncode=0, stdout=self.job_answer, stderr="")
        if cmd[:2] == ['lpstat', '-o']:
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=0, stdout=f"printer {PRINTER} is idle.\n\tAlerts: none\n", stderr="")


class Counter:
    """The printer's lifetime page count: `readings` in turn, then the last one forever."""

    def __init__(self, *readings):
        self.readings = list(readings)

    def __call__(self):
        return self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]


def make_thread(monkeypatch, cups, counter=None, sheets=5):
    monkeypatch.setattr(pt.time, 'sleep', lambda s: None)
    monkeypatch.setattr(pt, 'send_no_paper_sms', lambda: None)
    monkeypatch.setattr(pt.subprocess, 'run', cups.run)
    items = [PrintItem({'path': 'x.pdf'}, list(range(1, sheets + 1)), cost=float(sheets))]
    progress = None
    if counter is not None:
        progress = PrintProgress(journal=None, payment_ref=None, read_count=counter)
        progress.started(items)
    t = PrinterThread(items, PRINTER, progress=progress)
    t.failures, t.sheets = [], []
    t.print_failed.connect(t.failures.append)
    t.sheets_done.connect(lambda done, total: t.sheets.append(done))
    return t


class TestByCupsJobState:
    """No page count (SIM, or ipp-usb not answering): CUPS' job state decides."""

    def test_completed_successfully_printed(self, monkeypatch):
        t = make_thread(monkeypatch, FakeCups(COMPLETED_245))
        assert t.wait_for_print_completion(JOB) is True
        assert t.failures == []

    @pytest.mark.parametrize("answer", [
        CANCELLED_246,
        ipptool_answer("aborted", "aborted-by-system"),
        ipptool_answer("completed", "job-completed-with-errors"),
    ])
    def test_cancelled_aborted_or_with_errors_did_not_print(self, monkeypatch, answer):
        t = make_thread(monkeypatch, FakeCups(answer))
        assert t.wait_for_print_completion(JOB) is False
        [message] = t.failures
        assert JOB in message and "did not print" in message

    def test_no_answer_keeps_the_old_behaviour(self, monkeypatch):
        t = make_thread(monkeypatch, FakeCups(""))
        assert t.wait_for_print_completion(JOB) is True
        assert t.failures == []


class TestByPrinterCount:
    """The printer's count, when it can be read, beats what CUPS says."""

    def test_every_sheet_out_printed_even_if_cups_says_cancelled(self, monkeypatch):
        # Cancelled after its last sheet: the customer has every page.
        t = make_thread(monkeypatch, FakeCups(CANCELLED_246), Counter(1437, 1442))
        assert t.wait_for_print_completion(JOB, expected_sheets=5) is True
        assert t.failures == [] and t.sheets == [5]

    def test_sheets_missing_did_not_print_even_if_cups_says_completed(self, monkeypatch):
        t = make_thread(monkeypatch, FakeCups(COMPLETED_245), Counter(1437, 1440))
        assert t.wait_for_print_completion(JOB, expected_sheets=5) is False
        [message] = t.failures
        assert "3 of 5 sheets" in message and "completed" in message

    def test_cancelled_job_246_three_of_five(self, monkeypatch):
        t = make_thread(monkeypatch, FakeCups(CANCELLED_246), Counter(1437, 1440))
        assert t.wait_for_print_completion(JOB, expected_sheets=5) is False
        assert "3 of 5 sheets" in t.failures[0] and "canceled" in t.failures[0]

    def test_waits_for_a_count_that_lags_the_queue(self, monkeypatch):
        t = make_thread(monkeypatch, FakeCups(COMPLETED_245), Counter(1437, 1441, 1441, 1442))
        assert t.wait_for_print_completion(JOB, expected_sheets=5) is True
        assert t.sheets == [4, 5]

    def test_gives_up_waiting_after_the_settle_time(self, monkeypatch):
        slept = []
        t = make_thread(monkeypatch, FakeCups(COMPLETED_245), Counter(1437, 1441))
        monkeypatch.setattr(pt.time, 'sleep', slept.append)
        assert t.wait_for_print_completion(JOB, expected_sheets=5) is False
        after_queue = slept[-(PrinterThread.COUNT_SETTLE_SECONDS // PrinterThread.COUNT_CHECK_INTERVAL):]
        assert sum(after_queue) == PrinterThread.COUNT_SETTLE_SECONDS

    def test_count_lost_falls_back_to_cups(self, monkeypatch):
        t = make_thread(monkeypatch, FakeCups(CANCELLED_246), Counter(1437, None))
        assert t.wait_for_print_completion(JOB, expected_sheets=5) is False
        assert "did not print" in t.failures[0]

    def test_a_slow_read_is_retried_not_taken_as_no_count(self, monkeypatch):
        # Kiosk 2026-12-03: one read of the printer's page took 6.5 s mid-print.
        t = make_thread(monkeypatch, FakeCups(CANCELLED_246), Counter(1437, None, None, 1440))
        assert t.wait_for_print_completion(JOB, expected_sheets=5) is False
        assert "3 of 5 sheets" in t.failures[0]

    def test_a_count_that_stops_answering_leaves_it_to_cups(self, monkeypatch):
        # A reading from before the last sheets came out would fail a good print.
        t = make_thread(monkeypatch, FakeCups(COMPLETED_245), Counter(1437, 1440, None))
        assert t.wait_for_print_completion(JOB, expected_sheets=5) is True
        assert t.failures == []


class TestStartingCount:
    """Without a starting count the job can't be followed at all (check 3 on the
    kiosk, 2026-12-03: no "pages done"), so a failed first read is tried again."""

    def test_a_failed_first_read_is_tried_again_after_a_pause(self):
        # Kiosk 2026-12-03: refused in the very second ipp-usb restarted.
        slept = []
        progress = PrintProgress(journal=None, payment_ref=None, read_count=Counter(None, None, 1437),
                                 sleep=slept.append)
        progress.started([PrintItem({'path': 'a'}, [1, 2], cost=2.0)])
        assert progress.counting and progress.start == 1437
        assert slept == [PrintProgress.START_READ_DELAY] * 2
        assert PrintProgress.START_READ_DELAY * (PrintProgress.START_READ_ATTEMPTS - 1) >= 6

    def test_a_first_read_that_works_waits_for_nothing(self):
        slept = []
        progress = PrintProgress(journal=None, payment_ref=None, read_count=Counter(1437), sleep=slept.append)
        progress.started([PrintItem({'path': 'a'}, [1], cost=1.0)])
        assert progress.counting and slept == []

    def test_gives_up_after_three_reads(self):
        reads = []
        progress = PrintProgress(journal=None, payment_ref=None,
                                 read_count=lambda: reads.append(1), sleep=lambda s: None)
        progress.started([PrintItem({'path': 'a'}, [1], cost=1.0)])
        assert not progress.counting and len(reads) == PrintProgress.START_READ_ATTEMPTS


def test_the_printer_thread_reads_the_count_with_a_longer_timeout(monkeypatch):
    import managers.printer_counter as counter
    from managers.printer_manager import PRINT_THREAD_COUNT_TIMEOUT, PrinterManager
    seen = []
    monkeypatch.setattr(counter, 'read_page_count', lambda name, timeout=2.0: seen.append(timeout))
    manager = PrinterManager.__new__(PrinterManager)
    manager.printer_name, manager.db_path = PRINTER, None
    manager._progress_for("ref").read_count()
    assert seen == [PRINT_THREAD_COUNT_TIMEOUT] and PRINT_THREAD_COUNT_TIMEOUT > 2

    def test_second_file_needs_the_sheets_of_both(self, monkeypatch):
        # Two files of 2 sheets each: after file 1 (sent last), all 4 must be out.
        monkeypatch.setattr(pt.subprocess, 'run', FakeCups(COMPLETED_245).run)
        items = [PrintItem({'path': 'a.pdf'}, [1, 2], cost=2.0), PrintItem({'path': 'b.pdf'}, [1, 2], cost=2.0)]
        progress = PrintProgress(journal=None, payment_ref=None, read_count=Counter(100))
        progress.started(items)
        assert (progress.sheets_through(2), progress.sheets_through(1)) == (2, 4)


def test_job_state_repr_and_describe():
    state = JobState("canceled", ["job-canceled-by-user"])
    assert state.describe() == "canceled (job-canceled-by-user)"
    assert "canceled" in repr(state)
