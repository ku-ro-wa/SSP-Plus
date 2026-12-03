"""
How far a print got, for a power cut in the middle of it (issue #182).

Before this, an Interrupted Payment cut off while printing owed the cost of
every file not marked printed, so a cut on page 14 of a 15-page file owed the
whole file. Now the payment journal also holds:

- the **print plan**: every sheet of the job in the order it comes out of the
  printer, as `[position, page, price]` (items last first, each item's pages
  last first, copies collated; managers/printer_thread.py);
- the printer's own page count when the job started (managers/printer_counter.py);
- the sheets seen printed so far, saved on each of the printer thread's status
  checks.

Sheets printed N means the plan's first N sheets came out; what's owed is the
price of the rest. Recovery (managers/payment_recovery.py) uses the printer's
count when it can read it, else the last progress saved.
"""
import time


def page_prices(item):
    """Price of one sheet of each selected page of a PrintItem. Color analysis
    prices pages one by one; when that doesn't add up to the item's cost, every
    sheet costs the same share of it."""
    pages = sorted(item.pages)
    if not pages or not item.copies:
        return {}
    page_analysis = (item.analysis or {}).get('page_analysis') or {}
    prices = {}
    for page in pages:
        found = page_analysis.get(page) or page_analysis.get(str(page))
        if not found or 'final_price' not in found:
            prices = None
            break
        prices[page] = float(found['final_price'])
    if prices is not None and abs(sum(prices.values()) * item.copies - float(item.cost or 0)) < 0.005:
        return prices
    share = float(item.cost or 0) / (len(pages) * item.copies)
    return {page: share for page in pages}


def print_plan(items):
    """Every sheet of the job in the order the printer puts it out:
    [[position, page, price], ...] (positions are 1-based print order)."""
    items = list(items)
    plan = []
    for position in range(len(items), 0, -1):
        item = items[position - 1]
        prices = page_prices(item)
        for _ in range(item.copies):
            for page in sorted(item.pages, reverse=True):
                plan.append([position, page, round(prices[page], 4)])
    return plan


def sheets_of_printed_files(plan, printed_positions):
    """Sheets of the files already marked printed. Files go out last first,
    so these are the plan's first sheets."""
    count = 0
    for position, _page, _price in plan:
        if position not in printed_positions:
            break
        count += 1
    return count


def owed_for(plan, sheets_printed):
    """The price of the sheets that didn't come out, in whole pesos."""
    sheets_printed = max(0, min(int(sheets_printed or 0), len(plan)))
    return int(round(sum(price for _pos, _page, price in plan[sheets_printed:])))


def describe_printed(plan, sheets_printed):
    """'3 of 10 sheets came out (file 1: pages 10, 9, 8)', for the operator to
    check against what the customer holds."""
    sheets_printed = max(0, min(int(sheets_printed or 0), len(plan)))
    text = f"{sheets_printed} of {len(plan)} sheets came out"
    if not sheets_printed:
        return text
    by_file = {}
    for position, page, _price in plan[:sheets_printed]:
        by_file.setdefault(position, []).append(str(page))
    parts = []
    for position, pages in by_file.items():
        shown = ", ".join(pages[:12]) + (", ..." if len(pages) > 12 else "")
        parts.append(f"file {position}: pages {shown}")
    return f"{text} ({'; '.join(parts)})"


class PrintProgress:
    """The printer thread's link to the payment journal for one job, and the
    sheets-done figure the thank-you screen shows (#186). Every method is safe
    to call without a payment_ref or a readable printer, and never raises:
    printing goes on whatever happens here."""

    # The printer sometimes drops off USB just as a payment finishes (the kiosk's
    # supply dips: the touchscreen and monitor drop out at the same moment; kiosk
    # journal, 2026-12-03), and ipp-usb restarts ~1-2 s later, so the first read is
    # refused. Up to 9 s for it to come back.
    START_READ_ATTEMPTS = 4
    START_READ_DELAY = 3.0

    def __init__(self, journal, payment_ref, read_count, settle_pending=None, sleep=time.sleep):
        self.journal = journal
        self.payment_ref = payment_ref
        self.read_count = read_count
        self.settle_pending = settle_pending   # payment_recovery.apply_printer_count_before_print
        self.sleep = sleep
        self.plan = []
        self.start = None
        self.seen = None

    @property
    def total(self):
        """Sheets in the whole job."""
        return len(self.plan)

    @property
    def counting(self):
        """True once the printer's starting count is known, so sheets out can be followed."""
        return self.start is not None and bool(self.plan)

    def _journaled(self):
        return bool(self.payment_ref) and self.journal is not None

    def started(self, items):
        """Just before the first job is sent: save the plan and the printer's count.
        Nothing is printing yet, so a read that fails is tried again
        (START_READ_ATTEMPTS, START_READ_DELAY apart): without a starting count
        the job can't be followed."""
        try:
            count = None
            for attempt in range(self.START_READ_ATTEMPTS):
                if attempt:
                    self.sleep(self.START_READ_DELAY)
                count = self.read_count()
                if count is not None:
                    break
            if self.settle_pending:
                # Any earlier cut's count must be taken before this job adds to it.
                self.settle_pending(count)
            if count is None:
                print("Printer page count unavailable at the start of this job: "
                      "its sheets won't be followed (no pages done, CUPS decides how it ended)")
            else:
                print(f"Printer page count at the start of this job: {count}")
            self.plan = print_plan(items)
            self.start = count
            self.seen = 0 if count is not None else None
            if self._journaled():
                self.journal.print_started(self.payment_ref, self.plan, count)
        except Exception as e:
            print(f"WARNING: could not save the print's starting page count: {e}")

    def poll(self):
        """On each status check: the sheets out so far if that changed (saved to
        the journal), else None."""
        before = self.seen
        seen = self.read_sheets()
        return seen if seen is not None and seen != before else None

    def read_sheets(self):
        """The sheets out so far by a fresh read of the printer's count (saved to
        the journal if it moved), or None when the count can't be read now."""
        if not self.counting:
            return None
        try:
            count = self.read_count()
            if count is None:
                return None
            seen = max(0, min(count - self.start, len(self.plan)))
            if seen != self.seen:
                self.seen = seen
                if self._journaled():
                    self.journal.sheets_seen(self.payment_ref, seen)
            return seen
        except Exception as e:
            print(f"WARNING: could not save the print's progress: {e}")
            return None

    def sheets_through(self, position):
        """Sheets in the plan up to the end of file `position`: files go out last
        first, so that's every sheet of the files numbered `position` and above."""
        return sum(1 for pos, _page, _price in self.plan if pos >= position)
