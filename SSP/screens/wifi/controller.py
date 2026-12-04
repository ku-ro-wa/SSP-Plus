# screens/wifi/controller.py

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QWidget, QGridLayout

from config import get_config
from managers.pickup_code_lockout import locked_message
from managers.timeout_manager import TimeoutPolicy
from managers.webapp_thread import wifi_portal_url

from .model import WifiModel
from .view import WifiScreenView


class WifiController(QWidget):
    """Manages the WiFi upload screen's logic and UI."""

    def __init__(self, main_app, parent=None):
        super().__init__(parent)
        self.main_app = main_app

        self.model = WifiModel()
        self.view = WifiScreenView()

        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 0, 0)

        self._connect_signals()

        # Live countdown while typed entry is locked; the deadline itself is
        # wall-clock state in the model, so this timer only drives the display.
        self._lock_timer = QTimer(self)
        self._lock_timer.setInterval(1000)
        self._lock_timer.timeout.connect(self._refresh_lock)

    def _connect_signals(self):
        self.view.back_button_clicked.connect(self._go_back)

        self.view.send_otp_clicked.connect(self._handle_send_otp)

        self.model.otp_result.connect(self._handle_otp_result)

    def _handle_send_otp(self, otp_text):
        self.model.validate_otp(otp_text)

    def _handle_otp_result(self, is_valid, message, files):
        if is_valid:
            self.view.show_status(message, is_error=False)
            print("WiFi screen: OTP accepted")

            if not self.main_app.open_session_files("wifi", files):
                self.view.show_status("Could not load the uploaded file(s).", is_error=True)
        else:
            self.view.show_status(message, is_error=True)
            # This guess may have tripped the lockout: disable the keypad and
            # start the countdown now, not on the next tick.
            self._refresh_lock()

    def _refresh_lock(self):
        """Mirror the stored lockout into the view, counting down every second."""
        remaining = self.model.lock_remaining()
        self.view.set_locked(remaining > 0, locked_message(remaining) if remaining else "")
        if remaining > 0 and not self._lock_timer.isActive():
            self._lock_timer.start()
        elif remaining <= 0:
            self._lock_timer.stop()

    def show_qr_message(self, message):
        """A message about a QR read (from main_app), shown like a typed-code error."""
        self.view.show_status(message, is_error=True)

    def _go_back(self):
        self.main_app.show_screen('homepage')

    # --- Public API for main_app ---

    def on_enter(self):
        print("WiFi screen entered")
        self.view.clear_otp_input()
        self.view.show_status("")
        self._refresh_lock()
        # Same rule as the homepage's Wi-Fi card: in SIM_MODE no hotspot is running
        config = get_config()
        hotspot = config.wifi_hotspot_enabled and not config.sim_mode
        self.view.set_network_name(config.wifi_hotspot_ssid if hotspot else None)
        try:
            webapp_thread = getattr(self.main_app, "webapp_thread", None)
            tls = getattr(webapp_thread, "tls_enabled", None)
            self.view.set_portal_hint(wifi_portal_url(tls=tls))
        except Exception as e:
            print(f"Could not resolve Wi-Fi portal URL: {e}")

    def on_leave(self):
        print("WiFi screen leaving")
        self._lock_timer.stop()

    def refresh_files(self):
        """Called by file_browser when the user wants to add another
        wifi-sourced document — send them back to enter a fresh code."""
        self.main_app.show_screen('wifi')

    def timeout_policy(self):
        return TimeoutPolicy(seconds=60, action=self._on_timeout)

    def _on_timeout(self):
        # No file has been chosen yet, so nothing to clear: back to idle.
        print("⏰ WiFi screen timeout - returning to idle screen")
        self.main_app.show_screen('idle')
