# ui/flow.py
"""The customer's four steps, named once.

The step bar (ui/widgets.py), the "How it works" overlay and docs/guides/customer.md all
use these labels, so a customer sees the same words on the screen, in the help and on the
sign. Change a label here and in the guide together (tests/test_customer_help.py checks
the guide still names every step).
"""

STEPS = ("Choose file", "Options", "Pay", "Print")

CHOOSE_FILE, OPTIONS, PAY, PRINT = 1, 2, 3, 4  # step numbers, for Header(step=...)


def step_label(number: int) -> str:
    """"Choose file" for 1 ... "Print" for 4."""
    return STEPS[number - 1]
