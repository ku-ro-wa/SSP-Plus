"""The Wi-Fi and scan pickup screens name the network to join, with a QR code that
joins it, when the kiosk runs its own hotspot, and stay generic when it doesn't."""
from datetime import datetime

import pytest
from PyQt5.QtWidgets import QApplication

from config import get_config
from screens.scan_result.view import ScanResultScreenView, until_text
from screens.wifi.view import WifiScreenView
from ui.qr import wifi_join_payload


@pytest.fixture(scope='module')
def qapp():
    return QApplication.instance() or QApplication([])


def test_names_the_hotspot_and_escapes_it(qapp):
    view = WifiScreenView()
    view.set_network_name("AIO<SPARK>")
    assert "join the Wi-Fi network <b>AIO&lt;SPARK&gt;</b> (no password)" in view.guide_text.text()


def test_join_qr_shown_with_a_hotspot(qapp):
    view = WifiScreenView()
    view.set_network_name("AIO-SPARK")
    assert not view.join_qr.isHidden() and not view.join_qr.image.pixmap().isNull()
    assert view.portal_qr.caption.text() == "2. Upload page"


def test_generic_and_no_join_qr_without_a_hotspot(qapp):
    view = WifiScreenView()
    view.set_network_name(None)
    assert "same network as this kiosk" in view.guide_text.text()
    assert view.join_qr.isHidden()
    assert view.portal_qr.caption.text() == "Upload page"


@pytest.mark.parametrize("ssid, payload", [
    ("AIO-SPARK", "WIFI:T:nopass;S:AIO-SPARK;;"),
    ('a;b,c:d"e\\f', 'WIFI:T:nopass;S:a\\;b\\,c\\:d\\"e\\\\f;;'),
])
def test_join_payload_is_the_standard_open_network_format(ssid, payload):
    assert wifi_join_payload(ssid) == payload


@pytest.mark.parametrize("enabled, sim_mode, named", [(True, False, True), (True, True, False), (False, False, False)])
def test_customers_are_told_to_join_the_hotspot_only_when_it_runs(monkeypatch, enabled, sim_mode, named):
    """config.customer_hotspot_ssid: the one rule the homepage card, the Wi-Fi screen and
    the scan pickup screen go by."""
    from config import Config
    monkeypatch.setattr(Config, 'wifi_hotspot_enabled', property(lambda self: enabled))
    monkeypatch.setattr(Config, 'sim_mode', property(lambda self: sim_mode))
    monkeypatch.setattr(Config, 'wifi_hotspot_ssid', property(lambda self: "AIO-SPARK"))
    assert get_config().customer_hotspot_ssid == ("AIO-SPARK" if named else None)


def test_scan_pickup_names_the_hotspot_with_a_join_qr(qapp):
    view = ScanResultScreenView()
    view.set_network_name("AIO-SPARK")
    assert "join the Wi-Fi network <b>AIO-SPARK</b>" in view.guide_text.text()
    assert not view.join_qr.isHidden()
    view.set_network_name(None)
    assert view.join_qr.isHidden() and view.portal_qr.caption.text() == "Get your scan"


def test_scan_pickup_says_to_keep_the_code_and_until_when(qapp):
    view = ScanResultScreenView()
    view.set_otp("482913", datetime(2026, 12, 5, 21, 41))
    note = view.code_note._label.text()
    assert "shown only here" in note and "Dec 5, 9:41 PM" in note


def test_until_text_leaves_out_the_date_today():
    now = datetime.now().replace(hour=9, minute=5)
    assert until_text(now) == "9:05 AM"
    assert until_text(now.replace(hour=0)) == "12:05 AM"
    assert until_text(datetime(2026, 1, 2, 12, 30)) == "Jan 2, 12:30 PM"
