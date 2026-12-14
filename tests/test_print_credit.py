"""
Buying print credit (ADR 0014): everything put in becomes a never-expiring Voucher,
plus a bonus by amount. Drives the real "Buy print credit" screen (offscreen) against
a temp SQLite file, with the acceptors faked as in test_payment_change_flow.py, then
spends the credit at a real payment. Also: power loss mid-purchase, and the cash
refund of an Interrupted Payment capped at the cash put in.
"""
import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import managers.voucher_manager as vm  # noqa: E402
import screens.buy_credit.model as buy_model  # noqa: E402
from managers import payment_recovery as recovery  # noqa: E402
from managers.accounting_report import voucher_figures  # noqa: E402
from managers.inventory_edits import TOUCHSCREEN  # noqa: E402
from managers.payment_journal import read_entries  # noqa: E402
from managers.print_credit import bonus_for, credit_for, next_tier  # noqa: E402
from managers.voucher_manager import NEVER_EXPIRES, VoucherManager  # noqa: E402
from screens.buy_credit import BuyCreditController  # noqa: E402
from tests.test_payment_change_flow import (  # noqa: E402,F401
    FakeAcceptors, FakeMainApp, db, finish, job_cost, kiosk, logged_row, qapp, sms, start_payment,
    stock_hoppers, wait_for,
)


@pytest.mark.parametrize('paid, bonus', [
    (1, 0), (20, 0), (49, 0), (50, 5), (99, 9), (100, 15), (120, 18), (499, 74), (500, 100), (1000, 200),
])
def test_bonus_tiers(paid, bonus):
    assert bonus_for(paid) == bonus
    assert credit_for(paid) == paid + bonus


def test_next_tier_hint():
    assert next_tier(0) == (50, 10)
    assert next_tier(60) == (40, 15)
    assert next_tier(120) == (380, 20)
    assert next_tier(500) is None


class CreditApp(FakeMainApp):
    def __init__(self, db):
        super().__init__()
        # No payment on this screen, so nothing is ever carried over from one
        self.payment_screen.model = SimpleNamespace(issue_voucher_for_carried_credit=lambda continue_to: False)
        self.buy_credit_screen = BuyCreditController(self, db_manager=db)

    def show_screen(self, name):
        if self.screens and self.screens[-1] == 'buy_credit':
            self.buy_credit_screen.on_leave()
        super().show_screen(name)
        if name == 'buy_credit':
            self.timeouts.enter(name, self.buy_credit_screen.timeout_policy())
            self.buy_credit_screen.on_enter()


@pytest.fixture
def shop(qapp, db, monkeypatch):
    """The buy-credit screen showing, its acceptors faked."""
    monkeypatch.setenv('SIM_MODE', 'true')
    acceptors = FakeAcceptors()
    monkeypatch.setattr(buy_model, 'get_persistent_gpio', lambda: acceptors)
    monkeypatch.setattr(vm, '_generate_qr_bytes', lambda payload: payload.encode())
    app = CreditApp(db)
    app.acceptors = acceptors
    app.show_screen('buy_credit')
    yield app
    app.buy_credit_screen.on_leave()


def put_in(app, *, bills=(), coins=()):
    for value in bills:
        app.acceptors.bill_inserted.emit(value)
    for value in coins:
        app.acceptors.coin_inserted.emit(value)


def shown_voucher(app):
    model = app.voucher_screen.model
    return model, app.voucher_screen.view


def inventory(db):
    return {(int(i['denomination']), i['type']): i['count'] for i in db.get_cash_inventory()}


class TestBuying:
    def test_credit_with_bonus_never_expires_and_is_not_revenue(self, shop, db):
        screen = shop.buy_credit_screen
        put_in(shop, bills=[100], coins=[20])
        assert screen.view.credit_label.text() == "Your credit: \u20b1138  (+\u20b118 bonus)"
        assert screen.view.hint_label.text() == "Put in \u20b1380 more for a 20% bonus."
        assert screen.view.back_button.isHidden()  # money can't be given back

        screen.view.get_credit_button.click()

        assert shop.screens[-1] == 'voucher'
        model, view = shown_voucher(shop)
        assert model.title() == "Here's your print credit"
        assert model.body() == "You put in \u20b1120 and get \u20b1138 of print credit, including a \u20b118 bonus."
        assert "It never expires." in model.footnote()
        code = view.code_label.text()
        # A recipient is needed, or the iPhone camera opens a contact card: a placeholder to replace
        assert code in model.mailto_payload()
        assert model.mailto_payload().startswith("mailto:your.email@here?subject=")
        assert not view.email_qr.isHidden()

        row = logged_row(db)
        assert (row['status'], row['amount_paid'], row['voucher_issued'], row['change_dispensed']) == \
            ('credit_purchase', 120, 138, 0)
        assert inventory(db) == {(100, 'bill'): 1, (20, 'bill'): 1}  # a ₱20 coin is counted with the bills, as at payment
        assert read_entries(db.conn) == []
        figures = voucher_figures(db, None)
        assert (figures['credit_sold'], figures['credit_bonus'], figures['voucher_issued']) == (120, 18, 138)
        assert figures['liability'] == 138
        assert all(r['revenue'] == 0 for r in db.get_accounting_summary())

        balance = VoucherManager(db, now_fn=lambda: datetime.now() + timedelta(days=3650)).balance(code)
        assert (balance.success, balance.remaining, balance.expires_at) == (True, 138, NEVER_EXPIRES)

        view.continue_button.click()
        assert shop.screens[-1] == 'homepage'

    def test_small_amounts_get_no_bonus(self, shop, db):
        put_in(shop, coins=[5, 1])
        shop.buy_credit_screen.view.get_credit_button.click()
        model, _ = shown_voucher(shop)
        assert model.value == 6
        assert model.body() == "You put in \u20b16 and get \u20b16 of print credit."

    def test_old_design_five_is_credited_but_not_counted_in_the_hopper(self, shop, db):
        shop.acceptors.old_five_inserted.emit()
        shop.buy_credit_screen.view.get_credit_button.click()
        assert shown_voucher(shop)[0].value == 5
        assert (5, 'coin') not in inventory(db)

    def test_back_before_any_money_goes_home_and_saves_nothing(self, shop, db):
        view = shop.buy_credit_screen.view
        assert not view.get_credit_button.isEnabled() and not view.back_button.isHidden()
        view.back_button.click()
        assert shop.screens[-1] == 'homepage'
        assert db.get_transaction_history() == []

    def test_walking_away_with_money_in_still_gets_the_credit(self, shop, db):
        put_in(shop, bills=[50])
        shop.advance_time(61)
        assert shop.screens[-1] == 'voucher'
        assert shown_voucher(shop)[0].value == 55

    def test_walking_away_with_nothing_in_goes_to_idle(self, shop):
        shop.advance_time(61)
        assert shop.screens[-1] == 'idle'

    def test_coins_are_ignored_off_the_screen(self, shop, db):
        shop.show_screen('homepage')
        put_in(shop, bills=[100])
        assert shop.buy_credit_screen.model.amount == 0

    def test_a_credit_that_cant_be_saved_saves_nothing_and_stays_owed(self, shop, db, sms, monkeypatch):
        def broken(*args, **kwargs):
            raise RuntimeError("disk full")
        monkeypatch.setattr(VoucherManager, 'issue', broken)
        monkeypatch.setattr('screens.buy_credit.controller.send_operator_alert', sms.append)
        put_in(shop, bills=[100])
        shop.buy_credit_screen.view.get_credit_button.click()

        model, view = shown_voucher(shop)
        assert model.state == model.FAILED and view.code_row.isHidden()
        assert "\u20b1100" in model.body() and "attendant" in model.body()
        assert db.get_transaction_history() == [] and inventory(db) == {}
        assert sms and "P100" in sms[0]
        # The journal still holds the cash: the next start owes it (no bonus).
        recovery.recover_interrupted_payments(db)
        [owed] = recovery.owed_payments(db)
        assert owed['amount_owed'] == 100


def test_power_cut_mid_purchase_owes_the_cash_without_the_bonus(shop, db):
    put_in(shop, bills=[500])   # then the power goes: nothing else runs
    recovery.recover_interrupted_payments(db)
    [owed] = recovery.owed_payments(db)
    assert owed['amount_owed'] == 500
    assert recovery.cash_refund_allowed(owed)


def test_credit_pays_for_a_print(kiosk, db, monkeypatch):
    """Bought credit is Applied at payment like any Voucher, and the job is revenue then."""
    from managers.print_credit import record_purchase
    monkeypatch.setattr(vm, '_generate_qr_bytes', lambda payload: payload.encode())
    voucher = record_purchase(db, {50: 1})
    main_app, model = kiosk
    stock_hoppers(db, ones=20, fives=20)
    start_payment(model)
    assert model.apply_voucher(voucher.code)
    wait_for(lambda: {'voucher', 'thank_you'} & set(main_app.screens), "payment to finish")
    finish(main_app, model)
    cost = job_cost()
    assert VoucherManager(db).balance(voucher.code).remaining == 55 - cost
    usb = {r['source']: r for r in db.get_accounting_summary()}['usb']
    assert usb['revenue'] == cost


class TestCashRefundCap:
    def owed_row(self, db, cash, applied, owed, dispensed=0):
        db.conn.execute(
            "INSERT INTO interrupted_payments (payment_ref, interrupted_at, recovered_at, stage, cash_received, "
            "voucher_applied, change_dispensed, amount_owed, status) VALUES (?, ?, ?, 'payment', ?, ?, ?, ?, ?)",
            ("ref" + str(owed), datetime.now(), datetime.now(), cash, applied, dispensed, owed, recovery.OWED))
        db.conn.commit()
        return recovery.owed_payments(db)[-1]

    def test_more_owed_than_cash_kept_must_be_a_voucher(self, db):
        row = self.owed_row(db, cash=20, applied=115, owed=135)
        assert not recovery.cash_refund_allowed(row)
        with pytest.raises(recovery.CashRefundRefused):
            recovery.settle_in_cash(db, row['id'], TOUCHSCREEN)
        assert [r['id'] for r in recovery.owed_payments(db)] == [row['id']]

    def test_cash_only_is_still_refunded_in_cash(self, db):
        row = self.owed_row(db, cash=50, applied=0, owed=47, dispensed=3)
        assert recovery.settle_in_cash(db, row['id'], TOUCHSCREEN) is True

    def test_dashboard_refuses_and_offers_no_cash_button(self, db):
        from fastapi.testclient import TestClient
        from SSP.admin_dashboard.main import app
        from admin_dashboard.cli import create_account
        from admin_dashboard.dependencies import get_db
        row = self.owed_row(db, cash=20, applied=115, owed=135)
        app.dependency_overrides[get_db] = lambda: db
        try:
            client = TestClient(app)
            create_account(db, "ann", "s3cret!", "admin")
            client.post("/login", json={"username": "ann", "password": "s3cret!"})
            assert "Voucher only, at the kiosk" in client.get("/kiosk").text
            r = client.post(f"/kiosk/owed/{row['id']}/refunded-in-cash")
            assert r.status_code == 409 and "voucher" in r.json()["error"]
        finally:
            app.dependency_overrides.pop(get_db, None)
