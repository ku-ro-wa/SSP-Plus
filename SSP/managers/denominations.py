"""The money the kiosk takes and gives back, in one place.

The payment screen lists it for the customer, the change suggestion picks from it,
and `tests/test_denominations.py` checks the acceptors' pulse tables
(`managers/persistent_gpio.py`) credit exactly these values, so the screen can't
promise a coin or bill the acceptors don't read.
"""

PESO = "\u20b1"

COINS = (1, 5, 10, 20)           # what the coin acceptor credits
BILLS = (20, 50, 100, 500)       # what the bill acceptor credits
NOT_ACCEPTED = ("\u20b1200", "\u20b11000", "centavos")  # common money customers might try
CHANGE_COINS = (1, 5)            # what the hoppers pay out

# Every value a customer can put in, smallest first (a ₱20 is both a coin and a bill).
ACCEPTED = tuple(sorted(set(COINS) | set(BILLS)))


def _pesos(values):
    return " ".join(f"{PESO}{v}" for v in values)


def accepted_money_text(coin_change: bool = True) -> str:
    """Two lines for the payment screen: what goes in, then what comes back
    (`coin_change` False: the hoppers aren't in use, so change is a Voucher)."""
    change = (f"Change is given in {' and '.join(f'{PESO}{v}' for v in CHANGE_COINS)} coins."
              if coin_change else "Change is given as a Voucher.")
    return (f"Coins: {_pesos(COINS)}  \u00b7  Bills: {_pesos(BILLS)}  \u00b7  "
            f"Not accepted: {', '.join(NOT_ACCEPTED)}\n{change}")
