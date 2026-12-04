"""The Wi-Fi screen names the network to join when the kiosk runs its own hotspot
(the same rule as the homepage's Wi-Fi card), and stays generic when it doesn't."""
from types import SimpleNamespace

import pytest
from PyQt5.QtWidgets import QApplication

import screens.wifi.controller as wifi_controller
from screens.wifi.view import WifiScreenView


@pytest.fixture(scope='module')
def qapp():
    return QApplication.instance() or QApplication([])


def test_names_the_hotspot_and_escapes_it(qapp):
    view = WifiScreenView()
    view.set_network_name("AIO<SPARK>")
    assert "Join the Wi-Fi network <b>AIO&lt;SPARK&gt;</b> (no password)" in view.guide_text.text()


def test_generic_without_a_hotspot(qapp):
    view = WifiScreenView()
    view.set_network_name(None)
    assert "same network as this kiosk" in view.guide_text.text()


@pytest.mark.parametrize("enabled, sim_mode, named", [(True, False, True), (True, True, False), (False, False, False)])
def test_screen_names_it_only_when_the_hotspot_runs(qapp, monkeypatch, enabled, sim_mode, named):
    config = SimpleNamespace(wifi_hotspot_enabled=enabled, sim_mode=sim_mode, wifi_hotspot_ssid="AIO-SPARK")
    monkeypatch.setattr(wifi_controller, 'get_config', lambda: config)
    calls = []

    class View:
        def set_network_name(self, ssid):
            calls.append(ssid)

        def __getattr__(self, name):
            return lambda *a, **k: None

    screen = SimpleNamespace(view=View(), main_app=SimpleNamespace(), _refresh_lock=lambda: None)
    wifi_controller.WifiController.on_enter(screen)
    assert calls == (["AIO-SPARK"] if named else [None])
