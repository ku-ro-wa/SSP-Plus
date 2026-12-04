"""
Thank You Screen Model

Business logic for the Thank You screen shown after payment completion.
Manages print job status updates, displays appropriate messages, and handles
screen redirection timing.

States:
- initial: Screen first shown
- waiting: Print job in progress
- completed: Print job finished successfully
- error: Print job failed (paper jam or other error)
- admin_override: Admin manually overriding error state

While a job prints the customer can cancel it (ADR 0013): `cancel_available` says
when the Cancel printing button shows, request_cancel() asks the printer thread
to stop, and main_app.on_print_cancelled takes it from there.
"""

from PyQt5.QtCore import QObject, pyqtSignal, QTimer

from ui.theme import COLORS, FONT


class ThankYouModel(QObject):
    """
    Model for the Thank You screen.

    Manages state, print job monitoring, and coordinates with the printer manager
    to display appropriate status messages to users.

    Signals:
        status_updated(str, str): Emits (status_text, subtitle_text) for UI updates
        redirect_to_idle: Emitted when it's time to return to idle screen
        admin_override_requested: Emitted to show admin override button on errors
    """

    status_updated = pyqtSignal(str, str)
    redirect_to_idle = pyqtSignal()
    admin_override_requested = pyqtSignal()
    admin_override_hidden = pyqtSignal()
    cancel_available = pyqtSignal(bool)   # show/hide Cancel printing

    def __init__(self):
        """Initialize the Thank You model."""
        super().__init__()

        # Redirect timer for auto-navigation back to idle
        self.redirect_timer = QTimer()
        self.redirect_timer.setSingleShot(True)
        self.redirect_timer.timeout.connect(self._on_timer_timeout)

        # Screen state tracking
        self.current_state = "initial"
        self.print_job_started = False
        self.error_type = None
        self.error_id = None  # the error_log row this screen wrote, for the PIN override
        self.progress_text = ""   # "Printing file k of n", for a multi-file job
        self.pages_text = ""      # "4 of 10 pages done", by the printer's count (#186)
        self.counting = False     # the printer's count is followed for this job
        self.cancel_requested = False
        self.can_cancel = False

    SAFETY_REDIRECT_MS = 120000

    def _print_thread_running(self):
        """Whether the printer thread is still working on a job."""
        manager = getattr(getattr(self, 'main_app', None), 'printer_manager', None)
        thread = getattr(manager, 'print_thread', None)
        try:
            return bool(thread is not None and thread.isRunning())
        except Exception:
            return False

    def _on_timer_timeout(self):
        """Handle redirect timer timeout.

        Never goes to idle while the print thread runs: the next customer could
        start, a failure would open the refund screen over their flow, and their
        timeout would delete this job's files. One file of 20+ color pages can
        take longer than the safety timeout on its own."""
        if self._print_thread_running():
            print("DEBUG: Safety redirect fired while printing, waiting again")
            self.redirect_timer.start(self.SAFETY_REDIRECT_MS)
            return
        self.redirect_to_idle.emit()

    def _set_can_cancel(self, can):
        if can != self.can_cancel:
            self.can_cancel = can
            self.cancel_available.emit(can)

    def _on_file_started(self, position, total):
        """A file's job is being sent. Positions count down (last file first), so the
        customer sees 'file 1 of n' for the first job sent. Restarts the safety timer.
        Without the printer's count, Cancel printing goes once the last file is sent:
        cancelling it would refund nothing (ADR 0013)."""
        if position == 1 and not self.counting:
            self._set_can_cancel(False)
        if total > 1:
            self.progress_text = f"Printing file {total - position + 1} of {total}"
            self._show_progress()
        if self.current_state not in ("error", "admin_override", "completed"):
            self.redirect_timer.start(self.SAFETY_REDIRECT_MS)

    def _on_sheets_done(self, done, total):
        """The printer's count moved (#186): a running count for the whole job, not page
        numbers, which come out last page first."""
        if total <= 0:
            return
        self.counting = True
        if done >= total - 1:
            # The last sheet is under way (the count moves as each finishes): a cancel
            # would save nothing and could only feed a blank sheet.
            self._set_can_cancel(False)
        self.pages_text = f"{min(done, total)} of {total} pages done"
        if self.cancel_requested:
            self._show_cancelling()
        else:
            self._show_progress()

    CANCEL_TITLE = "Cancelling printing"
    # The thank-you waits until it's printed: shown while it prints, it read as done
    PRINTING_TITLE = "Your print is underway"
    PROCESSING_LINE = "Your document is being processed."

    def request_cancel(self):
        """The customer confirmed Cancel printing. True if the printer thread was asked to stop."""
        if self.cancel_requested or self.current_state != "waiting":
            return False
        manager = getattr(getattr(self, 'main_app', None), 'printer_manager', None)
        if manager is None or not manager.cancel_print():
            return False
        self.cancel_requested = True
        self._set_can_cancel(False)
        self._show_cancelling()
        return True

    def _show_cancelling(self):
        done = f"{self.pages_text}.\n" if self.pages_text else ""
        self.status_updated.emit(
            self.CANCEL_TITLE,
            f"{done}The printer will finish the page it's on, then stop. Please wait.")

    def show_cancelled(self):
        """A cancel with nothing to give back (every sheet came out)."""
        self.cancel_requested = False
        self._set_can_cancel(False)
        self.current_state = "completed"
        self.status_updated.emit("Printing cancelled", "Kindly collect your documents.")
        self.redirect_timer.start(5000)

    def progress_line(self):
        """'Printing file 2 of 3 · 4 of 10 pages done', or the parts known so far ('' for none)."""
        if self.progress_text and self.pages_text:
            return f"{self.progress_text} · {self.pages_text}"
        if self.pages_text:
            return f"Printing: {self.pages_text}"
        return self.progress_text

    def _show_progress(self):
        if self.current_state == "waiting" and not self.cancel_requested and self.progress_line():
            self.status_updated.emit(self.PRINTING_TITLE, self.progress_line())

    def on_enter(self, main_app):
        """
        Called when the screen is shown.

        Connects to printer signals and starts the print job if not already started.

        Args:
            main_app: Reference to main application window
        """
        print("DEBUG: Thank you screen on_enter called")
        self.main_app = main_app

        # Prevent duplicate print job starts
        if self.print_job_started:
            print("DEBUG: Print job already started, skipping")
            return

        # Check if there's a valid print job to start
        if not hasattr(main_app, 'current_print_job') or not main_app.current_print_job:
            print("DEBUG: No valid print job available, skipping print start")
            return

        # Set initial state
        self.progress_text = ""
        self.pages_text = ""
        self.counting = False
        self.cancel_requested = False
        self.current_state = "waiting"
        # Most jobs come over Wi-Fi or email: only a USB customer has a drive to take out
        from_usb = main_app.current_print_job.get('source') == 'usb'
        self.status_updated.emit(
            self.PRINTING_TITLE,
            "You may now remove your USB." if from_usb else self.PROCESSING_LINE
        )
        self.redirect_timer.stop()

        # Hide admin override button when starting new print job
        self.error_id = None
        self.admin_override_hidden.emit()

        # Connect to printer manager signals
        if hasattr(main_app, 'printer_manager'):
            print("DEBUG: Connecting to printer manager signals")
            try:
                main_app.printer_manager.file_started.connect(self._on_file_started)
                main_app.printer_manager.print_job_successful.connect(self._on_print_success)
                main_app.printer_manager.print_job_failed.connect(self._on_print_failed)
                main_app.printer_manager.sheets_done.connect(self._on_sheets_done)
                print("DEBUG: Printer signals connected successfully")
            except Exception as e:
                print(f"❌ Error connecting printer signals: {e}")

            # Start print job
            self._start_print_job(main_app)
            self._set_can_cancel(self.print_job_started and self.current_state == "waiting")

            # Start monitoring timers
            from PyQt5.QtCore import QTimer
            QTimer.singleShot(0, self._start_timers)
        else:
            print("❌ No printer manager found")
            self.redirect_timer.start(10000)

    def finish_printing(self):
        """
        Update state to show print completion.

        Called when print job completes successfully. Starts 5-second timer
        before redirecting to idle screen.
        """
        self.current_state = "completed"
        self._set_can_cancel(False)
        self.status_updated.emit(
            "Thank you for printing with us",
            "Kindly collect your documents. We hope to see you again!"
        )

        # Start 5-second timer before returning to idle
        self.redirect_timer.start(5000)

    def show_waiting_for_print(self):
        """Update state to show that print job is in progress."""
        self.current_state = "waiting"
        if self.cancel_requested:
            self._show_cancelling()
            return
        self.status_updated.emit(self.PRINTING_TITLE, self.progress_line() or self.PROCESSING_LINE)

    def show_printing_error(self, message: str):
        """
        Update state to show a printing error.

        Args:
            message: Error message from printer manager
        """
        self.current_state = "error"
        self._set_can_cancel(False)

        # Stop any existing safety timeout since we're now in error state
        if self.redirect_timer.isActive():
            self.redirect_timer.stop()

        # Check if this is a paper jam error
        is_paper_jam = "paper jam" in message.lower() or "jam" in message.lower()

        # Sanitize common verbose CUPS errors for better UX
        if "client-error-document-format-not-supported" in message:
            clean_message = "Document format is not supported by the printer."
        elif "CUPS Error" in message:
            clean_message = "Could not communicate with the printer."
        elif is_paper_jam:
            clean_message = "Paper jam detected. Please clear the paper jam."
        elif "paused" in message.lower():
            clean_message = "The printer is paused."
        else:
            clean_message = "An error occurred."

        self.error_type = "paper_jam" if is_paper_jam else "printing_error"

        self.status_updated.emit(
            "ERROR OCCURRED",
            f"Error: {clean_message}\nPlease contact an administrator."
        )

        # No SMS here: main_app.on_print_failed already sent one for this failure
        print(f"⚠️ Print job failure: {clean_message}")

        # Log error to database
        try:
            from utils.error_logger import log_error
            self.error_id = log_error("Printing Error", message, "thank_you_screen")
        except Exception as db_error:
            print(f"⚠️ Failed to log error to database: {db_error}")

        # Show admin override button
        self.admin_override_requested.emit()

    def show_no_paper_error(self, paper_count: int):
        """
        Update state to show a no paper error.

        Args:
            paper_count: Current paper count (0 to 3: the kiosk closes at 3 sheets or fewer)
        """
        self.current_state = "error"
        self.error_type = "no_paper"
        self._set_can_cancel(False)

        # The counter is software: it doesn't notice the tray being refilled, so the kiosk stays
        # closed until an admin records the refill. Say so, or loading paper looks like it did nothing.
        admin_hint = (
            "\n\nAdmin: after loading paper, tap Admin Override and record it with Refill "
            "(or the + button) under Paper Count. The kiosk stays closed until then."
        )

        # Stop any existing safety timeout since we're now in error state
        if self.redirect_timer.isActive():
            self.redirect_timer.stop()

        if paper_count == 0:
            self.status_updated.emit(
                "NO PAPER AVAILABLE",
                "The printer is out of paper. Please contact an administrator to refill paper."
                + admin_hint
            )
        else:
            pages = f"Only {paper_count} page{'s' if paper_count != 1 else ''} remaining."
            self.status_updated.emit(
                "LOW PAPER WARNING",
                f"{pages} Please contact an administrator to refill paper." + admin_hint
            )

        # Show admin override button
        self.admin_override_requested.emit()

    def show_paper_jam_error(self, message: str):
        """
        Update state to show a paper jam error specifically.

        Args:
            message: Paper jam error message
        """
        self.current_state = "error"
        self.error_type = "paper_jam"
        self._set_can_cancel(False)

        # Stop any existing safety timeout since we're now in error state
        if self.redirect_timer.isActive():
            self.redirect_timer.stop()

        self.status_updated.emit(
            "PAPER JAM DETECTED",
            "Paper jam detected. Please clear the paper jam and try again.\nContact an administrator if needed."
        )

        # Show admin override button
        self.admin_override_requested.emit()

    def handle_admin_override(self):
        """Handle admin override: marks the error this screen logged resolved
        (issue #136), then navigates to the admin screen."""
        self._resolve_logged_error()
        self.current_state = "admin_override"
        self.status_updated.emit(
            "ADMIN OVERRIDE",
            "Navigating to admin screen..."
        )
        # Hide admin override button since override is being processed
        self.admin_override_hidden.emit()
        # Navigate directly to admin screen
        if hasattr(self, 'main_app') and self.main_app:
            self.main_app.show_screen('admin')

    def _resolve_logged_error(self):
        error_id, self.error_id = self.error_id, None
        if error_id is None:
            return
        try:
            from database.db_manager import DatabaseManager
            from managers.admin_actions import ACTOR_KIOSK, WHERE_TOUCHSCREEN
            from managers.error_resolution import resolve_error
            db = DatabaseManager()
            try:
                resolve_error(db, error_id, {"actor": ACTOR_KIOSK, "where": WHERE_TOUCHSCREEN})
            finally:
                db.close()
        except Exception as e:
            print(f"⚠️ Could not mark error #{error_id} resolved: {e}")

    def _on_print_success(self):
        """Handle successful print completion."""
        # Stop all timers since we got the success signal
        if self.redirect_timer.isActive():
            self.redirect_timer.stop()

        if hasattr(self, 'warning_timer') and self.warning_timer.isActive():
            self.warning_timer.stop()

        # Hide admin override button since print succeeded
        self.admin_override_hidden.emit()
        self._set_can_cancel(False)

        # Clean up temporary files after successful printing
        self._cleanup_temp_files()

        # Update state
        self.current_state = "completed"
        self.status_updated.emit(
            "Thank you for printing with us",
            "Kindly collect your documents. We hope to see you again!"
        )

        # Start 5-second redirect timer
        self.redirect_timer.start(5000)

    def _cleanup_temp_files(self):
        """Clean up temporary files after successful printing."""
        try:
            print("🧹 Cleaning up temporary files after printing...")

            # Import USBFileManager to access cleanup methods
            try:
                from managers.usb_file_manager import USBFileManager

                # Create a temporary USB manager instance to access cleanup methods
                temp_usb_manager = USBFileManager()

                # Clean up all temp folders from previous sessions
                if hasattr(temp_usb_manager, 'cleanup_all_temp_folders'):
                    temp_usb_manager.cleanup_all_temp_folders()
                    print("✅ Cleaned up all temporary folders")
                else:
                    print("⚠️ cleanup_all_temp_folders method not available")

            except ImportError as e:
                print(f"⚠️ Could not import USBFileManager: {e}")
            except Exception as e:
                print(f"⚠️ Error during temp file cleanup: {e}")

        except Exception as e:
            print(f"⚠️ Error during temp file cleanup: {e}")

    def _start_print_job(self, main_app):
        """
        Start the print job using stored print job details.

        Args:
            main_app: Main application window with current_print_job attribute
        """
        print("DEBUG: _start_print_job called")
        print(f"DEBUG: main_app has current_print_job: {hasattr(main_app, 'current_print_job')}")
        if hasattr(main_app, 'current_print_job'):
            print(f"DEBUG: current_print_job value: {main_app.current_print_job}")
        else:
            print("DEBUG: current_print_job attribute does not exist")
            print(f"DEBUG: main_app attributes: {[attr for attr in dir(main_app) if not attr.startswith('_')]}")

        if hasattr(main_app, 'current_print_job') and main_app.current_print_job:
            try:
                print(f"DEBUG: Starting print job with details: {main_app.current_print_job}")
                job = main_app.current_print_job
                main_app.printer_manager.print_items(job['items'], payment_ref=job.get('payment_ref'))
                self.print_job_started = True
                print("DEBUG: Print job started successfully")
            except Exception as e:
                print(f"❌ Error starting print job: {e}")
                self.show_printing_error(f"Failed to start print job: {e}")
        else:
            print("DEBUG: No print job details available")
            self.show_printing_error("No print job details available")

    def _start_timers(self):
        """Start monitoring timers in the main thread."""
        # Only start safety timeout if not in error state
        # Error states should wait for admin override, not auto-redirect
        if self.current_state not in ["error", "admin_override"]:
            # Start safety timeout (2 minutes) only for non-error states
            self.redirect_timer.start(self.SAFETY_REDIRECT_MS)

    def _on_print_failed(self, error_message):
        """
        Handle print job failure.

        Args:
            error_message: Error description from printer manager
        """
        print(f"❌ Print job failed: {error_message}")
        self.show_printing_error(error_message)

    def on_leave(self):
        """Called when the screen is hidden - cleanup connections and timers."""
        # Disconnect printer signals
        if hasattr(self, 'main_app') and hasattr(self.main_app, 'printer_manager'):
            try:
                self.main_app.printer_manager.file_started.disconnect(self._on_file_started)
                self.main_app.printer_manager.print_job_successful.disconnect(self._on_print_success)
                self.main_app.printer_manager.print_job_failed.disconnect(self._on_print_failed)
                self.main_app.printer_manager.sheets_done.disconnect(self._on_sheets_done)
            except Exception:
                pass

        # Stop timers
        if self.redirect_timer.isActive():
            self.redirect_timer.stop()

        # Reset state for next transaction
        self.print_job_started = False
        self.cancel_requested = False
        self._set_can_cancel(False)

    def get_status_style(self, state):
        """
        Get CSS style for status label based on state.

        Args:
            state: Current screen state

        Returns:
            CSS style string for status label
        """
        base = f"font-size: {FONT['size_display']}px; font-weight: 700;"
        color_by_state = {
            "printing": COLORS["text"],
            "waiting": COLORS["warning"],
            "completed": COLORS["success"],
            "error": COLORS["danger"],
        }
        color = color_by_state.get(state, color_by_state["printing"])
        return f"color: {color}; {base}"
