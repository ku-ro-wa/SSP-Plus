# Bought print credit: a never-expiring Voucher with a bonus

_Amends ADR 0003 (a Voucher can now be bought) and ADR 0011 (cash refunds are capped)._

Our supervisor asked for a way to buy credit on the kiosk ahead of time, made attractive with
a discount, without user accounts. We decided that "Buy print credit" (a homepage button,
`screens/buy_credit`) takes any amount of cash and turns all of it into one **Voucher**, plus
a bonus by how much went in. The Voucher is the same bearer credit as ADR 0003: shown once
with its code and QR, saved as a salted hash, Applied at payment like any other.

## Decisions

- **The discount is a bonus at purchase, not a price cut at payment.** ₱50 or more gets 10%,
  ₱100 or more 15%, ₱500 or more 20%, rounded down to whole pesos
  (`managers/print_credit.py`, `BONUS_TIERS`). The payment screen, pricing and the Voucher
  Apply rules don't change, and Shortfall and refund Vouchers never get a discount by mistake.
- **Everything put in becomes credit,** so a purchase never needs change and works the same
  with or without hoppers (`CHANGE_HOPPERS`). Money can't be given back: Back is offered only
  before anything goes in, and the timeout with money in saves it as credit.
- **Bought credit never expires.** RA 10962 (Gift Check Act of 2017) bars an expiry date on
  stored value sold for money. Keeping the bonus in the same never-expiring value is simpler
  than splitting it. `expires_at` holds `NEVER_EXPIRES` (9999-12-31), so every
  `expires_at > now` query works unchanged; the screens say "never expires".
- **Cash only.** The payment can't take a Voucher, so credit can't be bought with credit and
  the bonus can't compound.
- **Accounting.** A purchase is a `credit_purchase` transaction: `amount_paid` the cash,
  `voucher_issued` the credit. It isn't revenue; the jobs it pays for are, at their price, when
  it is Applied. The Dashboard and Reports show credit sold and bonus given, and the bonus is
  part of the Voucher value issued and the outstanding liability.
- **Saved all together.** The transaction, the cash added to the inventory, the payment
  journal row's deletion and the Voucher are one SQLite transaction. If it fails nothing is
  saved, the customer is sent to the attendant, and the journal row makes the cash an
  Interrupted Payment at the next start (ADR 0011), owed without the bonus.
- **Cash refunds of Interrupted Payments are capped** at the cash that stayed in the kiosk
  (put in less change given). Owing more means Vouchers paid part of it, possibly bonus
  credit, so that part goes back only as a Voucher (`cash_refund_allowed`).
- **Email yourself the code.** Every Voucher screen also shows a `mailto:` QR that opens a new
  email holding the code; the customer puts their address in "To" and sends it. The QR's
  recipient is the placeholder `your.email@here`: on an iPhone (camera app) a `mailto:` with
  no recipient opens a contact card, whatever we tried (no recipient, a space, a comma, an
  empty `to=`, the `MATMSG:` format). "here" isn't a domain, so an unchanged placeholder
  can't deliver the code anywhere. Not yet tried on Android. The kiosk sends nothing and
  keeps no plaintext code, as ADR 0003 requires.

## Why these tiers

The thesis's financial analysis (§3.10.3) puts a blended page at ₱3.93 with ₱0.55 of ink and
paper, a ₱3.38 margin. A 20% bonus brings the effective price to ₱3.28 and the margin to ₱2.73
(83%); a page would only sell at a loss at a discount of about 86%. The cost is a slower
payback if every page were bought at the top tier: one kiosk at 1,000 pages a month goes from
9.1 to 11.7 months. The bonus pays for itself if credit buyers print 12% (10% tier), 18% or
24% more than they otherwise would.

## Considered options

- **A percentage off at checkout when paying with credit:** needs a rule for part-credit
  payments, a Voucher type so change Vouchers don't qualify, and changes to pricing and the
  payment screen.
- **Fixed packages (pay exactly ₱100 for ₱115):** an overpaid bill then needs change.
- **A subscription:** without accounts it is a bearer pass with a page quota and renewals, a
  new thing to build; the bonus gives the same "pay upfront, pay less" reason to commit.
- **The kiosk emails the code:** needs a text keyboard on the touchscreen, and a mistyped
  address loses the customer's money.

## Consequences

- The outstanding liability no longer shrinks by expiry for bought credit; it lasts until
  spent or lost. The thesis's payback figures don't count it (§3.10.3).
- The tiers live in code; making them settings is a small change if they need adjusting.
