"""
CHANGE_HOPPERS=false: a kiosk without change hoppers. No coin is ever paid out, all
change becomes a Voucher, and the hopper-only controls and settings are hidden.
Fitted hoppers switched off in Kiosk Admin (managers/change_hoppers.py) give change
the same way. The payment tests run the real payment flow from
tests/test_payment_change_flow.py.
"""
import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import managers.hopper_manager as hm  # noqa: E402
import screens.payment.model as payment_module  # noqa: E402
from config import get_config  # noqa: E402
from managers.change_hoppers import hoppers_in_use, set_switched_off  # noqa: E402
from managers.denominations import accepted_money_text  # noqa: E402
from managers.inventory_edits import TOUCHSCREEN  # noqa: E402
from managers.payment_algorithm_manager import PaymentAlgorithmManager  # noqa: E402
from managers.settings_catalog import DASHBOARD, KIOSK, save_many, settings_for  # noqa: E402
from managers.voucher_manager import VoucherManager  # noqa: E402
from tests.test_payment_change_flow import (  # noqa: E402,F401
    db, displayed, finish, kiosk, logged_row, pay, qapp, sms, stock_hoppers, voucher_rows,
)

HOPPER_SETTINGS = {'max_change_limit', 'min_coin_threshold_1', 'min_coin_threshold_5',
                   'low_change_warning_threshold'}


@pytest.fixture
def no_hoppers(monkeypatch):
    monkeypatch.setenv('CHANGE_HOPPERS', 'false')

    def no_dispenser(*args, **kwargs):
        raise AssertionError("a kiosk without hoppers must never drive them")
    monkeypatch.setattr(payment_module, 'ChangeDispenser', no_dispenser)


@pytest.fixture
def hopperless(no_hoppers, kiosk):
    """The payment flow's kiosk, built after CHANGE_HOPPERS=false is set."""
    return kiosk


def coin_counts(db):
    return {int(i['denomination']): i['count'] for i in db.get_cash_inventory() if i['type'] == 'coin'}


@pytest.mark.parametrize('value, expected', [(None, True), ('', True), ('true', True), ('false', False)])
def test_change_hoppers_defaults_to_on(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv('CHANGE_HOPPERS', raising=False)
    else:
        monkeypatch.setenv('CHANGE_HOPPERS', value)
    assert get_config().change_hoppers is expected


def test_all_change_becomes_a_voucher_even_with_coins_counted(hopperless, db, sms):
    main_app, model = hopperless
    stock_hoppers(db, ones=50, fives=50)  # coins in the cash box, not payable

    hints = []
    model.suggestion_updated.connect(hints.append)
    pay(main_app, model, 17)
    assert hints and all('gives all change as a Voucher' in h and 'coins' not in h for h in hints)
    shown = displayed(main_app)
    finish(main_app, model)

    assert main_app.screens == ['voucher', 'thank_you']
    assert shown.code_visible
    [voucher] = voucher_rows(db.db_path)
    assert voucher['initial_value'] == 17
    row = logged_row(db)
    assert (row['change_dispensed'], row['voucher_issued']) == (0, 17)
    assert VoucherManager(db).balance(shown.code).remaining == 17
    assert coin_counts(db) == {1: 50, 5: 50}  # nothing was taken out for change
    assert sms == []  # no hopper failed: no operator alert


def test_exact_payment_needs_no_voucher(hopperless, db):
    main_app, model = hopperless
    pay(main_app, model, 0)
    finish(main_app, model)
    assert main_app.screens == ['thank_you']
    assert voucher_rows(db.db_path) == []


def test_change_voucher_is_issued_even_with_vouchers_switched_off(hopperless, db):
    main_app, model = hopperless
    db.update_setting('vouchers_enabled', 0)
    pay(main_app, model, 3)
    finish(main_app, model)
    assert [v['initial_value'] for v in voucher_rows(db.db_path)] == [3]


def test_no_low_change_warning_and_nothing_to_dispense(no_hoppers, db):
    stock_hoppers(db, ones=500, fives=500)
    algorithm = PaymentAlgorithmManager(db)
    assert algorithm.get_max_dispensable_change() == 0
    assert algorithm.is_change_low() is False
    stock_hoppers(db, ones=0, fives=0)
    assert algorithm.is_change_low() is False


def test_hopper_motors_are_left_alone(no_hoppers, monkeypatch):
    class NoPigpio:
        def pi(self):
            raise AssertionError("the hopper pins must not be touched")
    monkeypatch.setattr(hm, 'PIGPIO_AVAILABLE', True)
    monkeypatch.setattr(hm, 'pigpio', NoPigpio(), raising=False)
    assert hm.stop_all_hopper_motors() is False


@pytest.mark.parametrize('surface', [KIOSK, DASHBOARD])
def test_coin_settings_are_hidden_and_refused(no_hoppers, db, surface):
    assert not HOPPER_SETTINGS & {s.key for s in settings_for(surface)}
    _, errors = save_many(db, {'max_change_limit': 10}, surface=surface)
    assert 'max_change_limit' in errors


@pytest.mark.parametrize('surface', [KIOSK, DASHBOARD])
def test_coin_settings_are_offered_with_hoppers(monkeypatch, surface):
    monkeypatch.delenv('CHANGE_HOPPERS', raising=False)
    assert HOPPER_SETTINGS <= {s.key for s in settings_for(surface)}


def test_kiosk_admin_shows_collect_cash_without_coin_counters(no_hoppers, qapp):
    from PyQt5.QtWidgets import QGroupBox, QPushButton
    from screens.admin.view import AdminScreenView
    view = AdminScreenView(sim_mode=True)
    groups = {g.title(): g for g in view.findChildren(QGroupBox)}
    assert 'Coin Inventory' not in groups
    assert [b.text() for b in groups['Cash'].findChildren(QPushButton)] == ['Collect cash']


def test_switched_off_hoppers_give_all_change_as_a_voucher(kiosk, db, sms, monkeypatch):
    main_app, model = kiosk  # hoppers fitted
    stock_hoppers(db, ones=50, fives=50)
    set_switched_off(db, True, **TOUCHSCREEN)
    monkeypatch.setattr(model.change_dispenser, '_dispense_coin',
                        lambda d: pytest.fail("switched-off hoppers must not pay out"))

    pay(main_app, model, 17)
    finish(main_app, model)

    assert [v['initial_value'] for v in voucher_rows(db.db_path)] == [17]
    assert (logged_row(db)['change_dispensed'], logged_row(db)['voucher_issued']) == (0, 17)
    assert coin_counts(db) == {1: 50, 5: 50}
    assert sms == []


def test_switching_off_is_recorded_and_switching_on_restores_coins(db):
    assert hoppers_in_use(db)
    set_switched_off(db, True, **TOUCHSCREEN)
    assert not hoppers_in_use(db)
    set_switched_off(db, False, **TOUCHSCREEN)
    assert hoppers_in_use(db)
    rows, _ = db.get_admin_action_page(10)
    assert [(r['action'], r['old_value'], r['new_value'], r['location']) for r in reversed(rows)] == [
        ('setting:change_hoppers_off', '0', '1', 'touchscreen'),
        ('setting:change_hoppers_off', '1', '0', 'touchscreen'),
    ]


def test_the_switch_cannot_turn_on_hoppers_that_are_not_fitted(no_hoppers, db):
    set_switched_off(db, False, **TOUCHSCREEN)
    assert not hoppers_in_use(db)


def test_kiosk_admin_offers_the_switch_only_with_hoppers_fitted(qapp, monkeypatch):
    from screens.admin.view import AdminScreenView
    monkeypatch.delenv('CHANGE_HOPPERS', raising=False)
    view = AdminScreenView()
    assert view.hoppers_toggle_button.text() == "Switch hoppers off"
    view.update_hoppers_state(True)
    assert view.hoppers_toggle_button.text() == "Switch hoppers on"
    assert "Vouchers only" in view.hoppers_state_label.text()

    monkeypatch.setenv('CHANGE_HOPPERS', 'false')
    assert not hasattr(AdminScreenView(), 'hoppers_toggle_button')


def test_payment_screen_says_how_change_is_given():
    assert accepted_money_text().endswith("Change is given in \u20b11 and \u20b15 coins.")
    assert accepted_money_text(coin_change=False).endswith("Change is given as a Voucher.")
