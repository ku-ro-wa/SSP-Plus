"""The payment screen's accepted-money lines and the change suggestion read
managers/denominations.py, so it must name exactly what the acceptors credit:
a coin or bill on screen that the pulse tables can't produce would be refused
in front of the customer, and one the tables credit but the screen leaves out
is money the customer doesn't know they can use."""
import pytest

import managers.persistent_gpio as pg
from managers.denominations import ACCEPTED, BILLS, CHANGE_COINS, COINS, accepted_money_text


@pytest.fixture
def gpio(monkeypatch):
    monkeypatch.setattr(pg, 'PIGPIO_AVAILABLE', False)
    pg.PersistentGPIO._instance = None
    yield pg.PersistentGPIO()
    pg.PersistentGPIO._instance = None


def credited(decode):
    """Every value a pulse table can credit (pulse counts past 100 aren't sent)."""
    return {decode(n) for n in range(101)} - {0}


def test_coins_are_what_the_coin_acceptor_credits(gpio):
    assert credited(gpio._get_coin_value) == set(COINS)


def test_bills_are_what_the_bill_acceptor_credits(gpio):
    assert credited(gpio._get_bill_value) == set(BILLS)


def test_change_suggestion_picks_from_every_accepted_value():
    assert ACCEPTED == tuple(sorted(set(COINS) | set(BILLS)))


def test_screen_lines_name_every_coin_bill_and_the_change_coins():
    first, second = accepted_money_text().split("\n")
    for value in COINS + BILLS:
        assert f"\u20b1{value}" in first
    assert "Not accepted" in first
    for value in CHANGE_COINS:
        assert f"\u20b1{value}" in second
