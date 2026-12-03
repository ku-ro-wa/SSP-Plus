from PyQt5.QtWidgets import QWidget, QGridLayout, QDialog
from .model import ThankYouModel
from .view import ThankYouScreenView
from screens.dialogs.pin_dialog import PinDialogController as PinDialog
from ui.dialogs import MessageDialog

CANCEL_CONFIRM_TITLE = "Cancel printing?"
CANCEL_CONFIRM_TEXT = (
    "Pages already printed won't be refunded. One more page may still print, and a blank "
    "sheet may come out. You'll get a voucher for the pages that don't print."
)


class ThankYouController(QWidget):
    """Controller for the Thank You screen - coordinates between model and view."""

    def __init__(self, main_app, parent=None):
        super().__init__(parent)
        self.main_app = main_app

        self._cancel_dialog = None
        self.model = ThankYouModel()
        self.model.main_app = main_app  # Pass main_app reference to model
        self.view = ThankYouScreenView()

        # The view goes inside this screen, as on every other screen. Taking only its
        # layout left the view itself a parentless window until Python's teardown.
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 0, 0)

        self._connect_signals()

    def _connect_signals(self):
        """Connect signals from the view to the model and vice-versa."""
        # --- View -> Controller ---
        self.view.admin_override_clicked.connect(self._handle_admin_override)
        self.view.cancel_printing_clicked.connect(self._confirm_cancel)

        # --- Model -> View ---
        self.model.status_updated.connect(self._update_status_display)
        self.model.redirect_to_idle.connect(self._go_to_idle)
        self.model.admin_override_requested.connect(self._show_admin_override_button)
        self.model.admin_override_hidden.connect(self._hide_admin_override_button)
        self.model.cancel_available.connect(self._on_cancel_available)

    def _update_status_display(self, status_text, subtitle_text):
        """Updates the status display in the view."""
        status_style = self.model.get_status_style(self.model.current_state)
        self.view.update_status(status_text, subtitle_text, status_style)

    def _go_to_idle(self):
        """Navigates back to the idle screen."""
        print("Thank you screen: Timer expired, navigating to idle screen...")
        self.main_app.show_screen('idle')

    def on_enter(self):
        """Called when the screen is shown."""
        self.model.on_enter(self.main_app)

    def on_leave(self):
        """Called when the screen is hidden."""
        self._close_cancel_dialog()
        self.model.on_leave()

    def show_cancelled(self):
        """A cancelled print with nothing to refund (main_app.on_print_cancelled)."""
        self.model.show_cancelled()

    # --- Cancel printing (ADR 0013) ---

    def _on_cancel_available(self, available):
        self.view.set_cancel_printing_visible(available)
        if not available:
            # Too late now (last sheet under way, or the job ended): don't let a
            # confirmation still on screen cancel anything.
            self._close_cancel_dialog()

    def _confirm_cancel(self):
        """Ask first. Opened without a local event loop (not exec_()), so the job
        can end, and the screen move on, while the question is showing."""
        if self._cancel_dialog is not None or not self.model.can_cancel:
            return
        dialog = MessageDialog(self, CANCEL_CONFIRM_TITLE, CANCEL_CONFIRM_TEXT)
        dialog.add_button("Keep printing", cancel=True)
        dialog.add_button("Cancel printing", primary=True)
        dialog.finished.connect(self._on_cancel_answer)
        self._cancel_dialog = dialog
        dialog.open()

    def _on_cancel_answer(self, result):
        self._cancel_dialog = None
        if result == QDialog.Accepted and self.model.can_cancel:
            self.model.request_cancel()

    def _close_cancel_dialog(self):
        dialog, self._cancel_dialog = self._cancel_dialog, None
        if dialog is not None:
            try:
                dialog.finished.disconnect(self._on_cancel_answer)
            except TypeError:
                pass
            dialog.reject()

    def finish_printing(self):
        """Public method to finish printing (called by external components)."""
        self.model.finish_printing()

    def show_waiting_for_print(self):
        """Public method to show waiting for print status."""
        self.model.show_waiting_for_print()

    def show_printing_error(self, message: str):
        """Public method to show printing error."""
        self.model.show_printing_error(message)

    def show_paper_jam_error(self, message: str):
        """Public method to show paper jam error specifically."""
        self.model.show_paper_jam_error(message)

    def show_no_paper_error(self, paper_count: int):
        """Public method to show no paper error."""
        self.model.show_no_paper_error(paper_count)

    def _show_admin_override_button(self):
        """Shows the admin override button when an error occurs."""
        print("Thank you screen: Showing admin override button")
        self.view.show_admin_override_button()

    def _hide_admin_override_button(self):
        """Hides the admin override button when error is resolved."""
        print("Thank you screen: Hiding admin override button")
        self.view.hide_admin_override_button()

    def _handle_admin_override(self):
        """Handles admin override button click - shows PIN dialog."""
        print("Thank you screen: Admin override button clicked")
        dialog = PinDialog(self)
        result = dialog.exec_()
        if result == QDialog.Accepted:
            print("Thank you screen: PIN accepted, processing admin override")
            self.model.handle_admin_override()
        else:
            print("Thank you screen: PIN dialog cancelled or failed")
