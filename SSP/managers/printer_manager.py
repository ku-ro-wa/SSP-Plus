"""
Printer Manager Module

Coordinates print jobs by spawning PrinterThread instances.
PrinterThread implementation lives in managers/printer_thread.py.
"""

import os
import subprocess
from PyQt5.QtCore import QObject, pyqtSignal
from config import get_config
from managers.printer_thread import PrinterThread

# Seconds per read of the printer's page count from the printer thread.
PRINT_THREAD_COUNT_TIMEOUT = 5


class PrinterManager(QObject):
    """
    Manages print jobs and printer availability.

    Creates PrinterThread instances for executing print jobs in the background.
    Checks printer availability before starting jobs and forwards thread signals
    to the main application.

    Each printed file's temporary PDF is kept alive for ink analysis: file_printed
    hands over its path, and the receiver calls cleanup_temp_pdf(path) once the
    analysis is done. file_printed always reaches the main thread before the
    print_job_failed/print_job_successful that follows it, so keep every
    forward below a queued connection (no Qt.DirectConnection).
    """

    file_started = pyqtSignal(int, int)    # position, total
    file_printed = pyqtSignal(int, str)    # position, temp PDF path
    print_job_successful = pyqtSignal()
    print_job_failed = pyqtSignal(str)
    print_job_waiting = pyqtSignal()
    paper_empty = pyqtSignal()
    sheets_done = pyqtSignal(int, int)     # sheets out so far, sheets in the job (#186)
    print_job_cancelled = pyqtSignal(int)  # sheets out by the printer's count, -1 unknown (ADR 0013)

    def __init__(self):
        super().__init__()
        config = get_config()
        self.printer_name = config.printer_name
        self.print_thread = None
        self.db_path = None   # the kiosk's database unless set (tests)
        self.check_printer_availability()

    def print_items(self, items, payment_ref=None):
        """Print a transaction's items (managers/print_items.py). With the
        payment_ref, how far it got is kept in the payment journal (#182)."""
        items = list(items)
        print(f"Print request: {len(items)} file(s), {sum(i.sheets for i in items)} sheet(s)")

        if hasattr(self, 'print_thread') and self.print_thread and self.print_thread.isRunning():
            print("Print job already running, rejecting duplicate request")
            # A paid job dropped silently would neither print nor fail (#59).
            self.print_job_failed.emit("A print job is already running.")
            return

        if not self.check_printer_availability():
            self.print_job_failed.emit("Printer is not available. Please check printer connection.")
            return

        for item in items:
            if not item.path or not os.path.exists(item.path):
                self.print_job_failed.emit(f"File not found: {item.path}")
                return

        self.print_thread = PrinterThread(items=items, printer_name=self.printer_name,
                                          progress=self._progress_for(payment_ref))
        self.print_thread.file_started.connect(self.file_started.emit)
        self.print_thread.file_printed.connect(self.file_printed.emit)
        self.print_thread.print_success.connect(self.print_job_successful.emit)
        self.print_thread.print_failed.connect(self.print_job_failed.emit)
        self.print_thread.print_waiting.connect(self.print_job_waiting.emit)
        self.print_thread.paper_empty.connect(self.paper_empty.emit)
        self.print_thread.sheets_done.connect(self.sheets_done.emit)
        self.print_thread.print_cancelled.connect(self.print_job_cancelled.emit)
        self.print_thread.finished.connect(self.on_thread_finished)
        self.print_thread.start()

    def cancel_print(self):
        """The customer's Cancel printing (ADR 0013). True if a running job was
        asked to stop; it ends with print_job_cancelled."""
        thread = getattr(self, 'print_thread', None)
        try:
            if thread is None or not thread.isRunning():
                return False
        except RuntimeError:
            return False
        print("Customer asked to cancel printing")
        thread.request_cancel()
        return True

    def _progress_for(self, payment_ref):
        """The printer thread's link to the payment journal (#182), or None."""
        try:
            from database.models import default_db_path
            from managers.payment_journal import PaymentJournal
            from managers.payment_recovery import apply_printer_count_before_print
            from managers.print_progress import PrintProgress
            from managers.printer_counter import read_page_count
            name, db_path = self.printer_name, self.db_path or default_db_path()
            return PrintProgress(
                PaymentJournal(db_path) if payment_ref else None, payment_ref,
                # Longer than the 2 s default: this is the printer thread, not the UI, and
                # the printer's web page has taken 6.5 s to answer mid-print (2026-12-03).
                read_count=lambda: read_page_count(name, timeout=PRINT_THREAD_COUNT_TIMEOUT),
                settle_pending=lambda count: apply_printer_count_before_print(db_path, count))
        except Exception as e:
            print(f"WARNING: print progress not tracked: {e}")
            return None

    def check_printer_availability(self):
        sim_mode = os.getenv('SIM_MODE', 'false').lower() in ('true', '1', 'yes')
        if sim_mode:
            return True

        try:
            result = subprocess.run(['which', 'lp'], capture_output=True, text=True)
            if result.returncode != 0:
                print("'lp' command not found. Is CUPS installed?")
                return False

            # No pgrep for cupsd: CUPS is socket-activated and cupsd exits when idle,
            # so it's often not running. lpstat below wakes it via cups.sock, and fails
            # if CUPS can't be reached.
            result = subprocess.run(
                ['lpstat', '-p', self.printer_name],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode != 0:
                print(f"Printer '{self.printer_name}' not found")
                return False

            output = result.stdout.lower()
            if 'offline' in output or 'stopped' in output or 'disabled' in output or 'jam' in output:
                print("Printer is in error state")
                return False

            return True

        except Exception as e:
            print(f"Error checking printer availability: {e}")
            return False

    def check_printer_status(self):
        try:
            result = subprocess.run(
                ['lpstat', '-p', self.printer_name],
                capture_output=True, text=True
            )
            if result.returncode != 0:
                return {
                    'status': 'error',
                    'message': f"Printer '{self.printer_name}' not found or not responding",
                    'details': result.stderr.strip()
                }
            output = result.stdout.lower()
            if 'jam' in output or 'paper jam' in output:
                return {'status': 'paper_jam', 'message': 'Paper jam detected',
                        'details': 'Please clear the paper jam and try again'}
            elif 'offline' in output or 'stopped' in output:
                return {'status': 'offline', 'message': 'Printer is offline or stopped',
                        'details': 'Please check printer connection and power'}
            elif 'error' in output:
                return {'status': 'error', 'message': 'Printer error detected', 'details': output}
            elif 'idle' in output or 'ready' in output:
                return {'status': 'ready', 'message': 'Printer is ready',
                        'details': 'Printer is available for printing'}
            else:
                return {'status': 'unknown', 'message': 'Unknown printer status', 'details': output}
        except Exception as e:
            return {'status': 'error', 'message': f"Error checking printer status: {e}", 'details': str(e)}

    def check_for_paper_jam(self):
        return self.check_printer_status()['status'] == 'paper_jam'

    def cleanup_temp_pdf(self, path):
        """Delete one printed file's temporary PDF (after its ink analysis)."""
        if path and os.path.exists(path):
            try:
                os.remove(path)
                print(f"Cleaned up temp PDF: {path}")
            except Exception as e:
                print(f"Error cleaning up temp PDF: {e}")

    def on_thread_finished(self):
        self.print_thread = None
