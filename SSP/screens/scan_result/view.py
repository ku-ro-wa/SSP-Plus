# screens/scan_result/view.py
#
# Reverses screens/wifi's QR pattern: that screen shows a QR of the upload
# portal so a phone can send files IN to the kiosk. This one shows a QR of
# the redeem portal so the user can pull a kiosk-generated file OUT to
# their own phone (download or email) — see webapp/routers/redeem.py.

from datetime import datetime
from html import escape

from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel
from PyQt5.QtCore import Qt, pyqtSignal

from ui.theme import COLORS, FONT
from ui.qr import wifi_join_payload
from ui.widgets import CaptionedQr, Header, PrimaryButton, StatusBanner


def until_text(when):
    """'9:41 PM', or 'Dec 5, 9:41 AM' when it's not today: the pickup window is 12 hours,
    so a code made in the evening runs into the next day. Not strftime: the system locale
    would change the words."""
    hour = when.hour % 12 or 12
    clock = f"{hour}:{when.minute:02d} {'AM' if when.hour < 12 else 'PM'}"
    if when.date() == datetime.now().date():
        return clock
    month = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[when.month - 1]
    return f"{month} {when.day}, {clock}"


class ScanResultScreenView(QWidget):
    """Shows the redeem-portal QR + OTP for a scan sent via Wi-Fi. Contains no logic."""
    done_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()

    def setup_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        outer_layout.addWidget(Header())

        content = QWidget()
        content.setStyleSheet(f"background-color: {COLORS['bg']};")
        body_layout = QVBoxLayout(content)
        body_layout.setContentsMargins(60, 20, 60, 24)
        body_layout.setSpacing(10)
        outer_layout.addWidget(content, 1)

        body_layout.addStretch(1)

        title = QLabel("Get Your Scan on Your Device")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"color: {COLORS['text']}; font-size: {FONT['size_xl']}px; font-weight: 700;")

        self.guide_text = QLabel("")  # the steps, set by set_network_name()
        self.guide_text.setAlignment(Qt.AlignCenter)
        self.guide_text.setWordWrap(True)
        self.guide_text.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {FONT['size_md']}px;")

        # The redeem address is on the kiosk's own network when it runs a hotspot, so a phone
        # has to join it first: the same two captioned QR codes as the Wi-Fi screen.
        self.join_qr = CaptionedQr("1. Join Wi-Fi")
        self.portal_qr = CaptionedQr("2. Get your scan")
        self.portal_url_label = QLabel("")
        self.portal_url_label.setAlignment(Qt.AlignCenter)
        self.portal_url_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.portal_url_label.setStyleSheet(
            f"color: {COLORS['text']}; font-size: {FONT['size_lg']}px; font-weight: 700;"
        )
        qr_row = QHBoxLayout()
        qr_row.setSpacing(32)
        qr_row.addStretch()
        qr_row.addWidget(self.join_qr)
        qr_row.addWidget(self.portal_qr)
        qr_row.addStretch()

        code_title = QLabel("Your code")
        code_title.setAlignment(Qt.AlignCenter)
        code_title.setStyleSheet(f"color: {COLORS['text']}; font-size: {FONT['size_lg']}px; font-weight: 700;")
        self.otp_label = QLabel("")
        self.otp_label.setAlignment(Qt.AlignCenter)
        self.otp_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.otp_label.setStyleSheet(
            f"color: {COLORS['primary']}; font-size: 48px; font-weight: 800; letter-spacing: 6px;"
        )
        # The code is on screen for 60 s and nowhere else, like a Voucher's
        self.code_note = StatusBanner()

        body_layout.addWidget(title)
        body_layout.addSpacing(8)
        body_layout.addWidget(self.guide_text)
        body_layout.addSpacing(10)
        body_layout.addLayout(qr_row)
        body_layout.addWidget(self.portal_url_label)
        body_layout.addSpacing(12)
        body_layout.addWidget(code_title)
        body_layout.addWidget(self.otp_label)
        body_layout.addWidget(self.code_note)

        self.done_button = PrimaryButton("Done")
        self.done_button.setMinimumHeight(44)
        self.done_button.clicked.connect(self.done_clicked.emit)

        body_layout.addStretch(2)

        nav_row = QHBoxLayout()
        nav_row.addStretch()
        nav_row.addWidget(self.done_button)
        nav_row.addStretch()
        body_layout.addLayout(nav_row)

        self.set_network_name(None)  # until the controller knows about the hotspot

    def set_network_name(self, ssid):
        """With the kiosk's own hotspot, the phone joins it first (QR code 1); without
        one, the address is on the network the phone already shares with the kiosk."""
        hotspot = bool(ssid)
        self.join_qr.setVisible(hotspot)
        self.portal_qr.caption.setText("2. Get your scan" if hotspot else "Get your scan")
        if hotspot:
            self.join_qr.set_data(wifi_join_payload(ssid))
            self.guide_text.setText(
                f"1. Scan QR code 1, or join the Wi-Fi network <b>{escape(ssid)}</b> (no password).<br>"
                "2. Scan QR code 2 or open the address, and enter your code to download "
                "this scan or have it emailed to you."
            )
        else:
            self.guide_text.setText(
                "Scan the QR code or open the address on your phone, tablet or laptop, and enter "
                "your code to download this scan or have it emailed to you."
            )

    def set_portal_hint(self, url: str):
        self.portal_url_label.setText(url)
        self.portal_qr.set_data(url)

    def set_otp(self, otp: str, expires_at=None):
        """The code, and until when it works. It's shown only here, so say to keep it."""
        self.otp_label.setText(otp)
        until = f" It works until {until_text(expires_at)}." if expires_at else ""
        self.code_note.show_message(f"Take a photo of your code: it's shown only here.{until}", "warning")

    def set_continue_mode(self, has_pending_print: bool):
        self.done_button.setText("Continue to Print" if has_pending_print else "Done")
