# ui/help_text.py
"""What the Help button and "How it works" say: every word of it, in one table.

HELP maps a screen name (the SCREEN_MAP key main_app navigates by) to a HelpEntry, plus
HOW_IT_WORKS for the homepage's "How it works" button. Screens don't hold help text; a
header's help_key names a row here (tests/test_customer_help.py checks every Help button
has one).

Short plain sentences, written for a customer who is stuck on that screen and alone. Facts
(money, prices, limits, fees) are {placeholders} filled from the code and settings when the
overlay opens (help_facts), so the text can't drift from what the kiosk does and a fee the
operator changed is the fee shown. The step names come from ui/flow.py.
"""

from dataclasses import dataclass
from typing import Tuple

from config import get_config
from managers import denominations as money
from managers.print_credit import BONUS_TIERS
from managers.print_items import MAX_FILES_PER_TRANSACTION
from ui.flow import STEPS


@dataclass(frozen=True)
class HelpEntry:
    title: str
    lines: Tuple[str, ...]      # one short sentence each, with {placeholders}
    numbered: bool = False      # a numbered list (the steps) instead of bullets
    notes: Tuple[str, ...] = ()  # plain lines under the list


HOW_IT_WORKS = "how_it_works"

# The screens that have a Help button, by SCREEN_MAP name. Payment is the one screen whose
# inactivity timeout keeps running while Help is open (cash is in play).
HELP = {
    "homepage": HelpEntry("Choosing how to start", (
        "USB: plug in a flash drive. Wi-Fi: upload from your phone. Email: send the PDF to the kiosk.",
        "Scanner: photocopy a paper document, or get a digital copy of it.",
        "Files must be PDFs.",
        "Already uploaded by Wi-Fi or email? Open that screen and type your 6-digit code. "
        "It works for {pickup_window} after you upload.",
        "Have a voucher? You use it when you pay. Tap Check voucher balance to see what is left on it.",
        "Tap Buy print credit to put in cash now and get a voucher with a bonus, to use on a later print.",
        "Tap How it works to see the whole way through.",
    )),
    "usb": HelpEntry("Using a USB flash drive", (
        "Push your flash drive into the USB port. The kiosk finds it on its own.",
        "Only PDF files can be printed.",
        "Nothing happens? Take the drive out, push it in again and wait a moment.",
        "Tap Back to choose another way to send your file.",
    )),
    "wifi": HelpEntry("Sending a file from your phone", (
        "Join the Wi-Fi network named on this screen (scan QR code 1). It has no password.",
        "Open the upload page (QR code 2 or the address) and upload your PDF files. "
        "Each file can be up to {max_upload_mb} MB.",
        "Your phone may say this Wi-Fi has no internet or is not secure. That is normal. "
        "Stay connected.",
        "After the upload you get a 6-digit code. Type it on the keypad here and tap Send.",
        "The page will not load? Turn off any VPN on your phone.",
        "Your code works for {pickup_window}. After several wrong codes, typing is paused for a few minutes.",
    )),
    "email": HelpEntry("Sending a file by email", (
        "Email your PDF files to the address on this screen. The subject must contain the keyword shown.",
        "A reply with a 6-digit code arrives, usually within a minute. Type it on the keypad and tap Send.",
        "Only PDF attachments are accepted. Each can be up to {email_max_mb} MB, "
        "and {email_total_mb} MB in all.",
        "No reply? Check the keyword in the subject and that your files are PDFs.",
        "Your code works for {pickup_window}. After several wrong codes, typing is paused for a few minutes.",
    )),
    "scanner": HelpEntry("Scanning a document", (
        "Put the page face-down on the scanner glass and tap Scan Page.",
        "Not happy with a page? Tap Rescan Last Page.",
        "More pages? Put the next page on the glass and tap Scan Page again. Tap Done when you have them all.",
        "Black and white scans faster. Color takes longer.",
        "Next you choose what to do with the scan: print it, or get a digital copy.",
    )),
    "scan_destination": HelpEntry("What to do with your scan", (
        "Print Now prints your scan. You choose the options and pay next.",
        "Download or Email gives you a code to get the scan on your own device. "
        "It costs a flat \u20b1{digital_fee}.",
        "Tap one or both, then tap Continue.",
        "Nothing is printed or delivered until you have paid.",
    )),
    "file_browser": HelpEntry("Choosing your files", (
        "Tap the tick box beside a file to print it. You can tick up to {max_files} files. "
        "The numbers show the order they print in.",
        "Tap a file to see its pages. All its pages are chosen at first. Untick a page to leave it out.",
        "Every ticked file needs at least one page chosen.",
        "A file marked Can't be opened cannot be printed.",
        "Pages come out last page first, so the stack ends up in order.",
        "When you are ready, tap Set Print Options.",
    )),
    "printing_options": HelpEntry("Print options", (
        "Each file has its own row: Black and White or Color, and the number of copies.",
        "Black and White costs \u20b1{bw_price} a page. Color costs \u20b1{color_price} a page, "
        "but only for pages that really have color. Black-only pages stay \u20b1{bw_price}.",
        "You can print up to {max_copies} copies of a file. Copies come out in complete sets.",
        "The price takes a moment to work out. Continue to Payment turns on when every file has one.",
        "Tap Back to change your files. Tap Check voucher balance to see what a voucher has left. "
        "You stay on this screen.",
    )),
    "payment": HelpEntry("Paying", (
        "Coins: {coins}. Bills: {bills}. Not accepted: {not_accepted}.",
        "Put in coins and bills until Amount Received reaches the total. Printing starts by itself.",
        "Change comes out in {change_coins} coins. Paying close to the total gives the most change in coins.",
        "Change the kiosk cannot give back becomes a voucher. It shows a code to write down or photograph. "
        "Use it on a later print within {voucher_days} days.",
        "Have a voucher? Tap Use a voucher and type its code.",
        "Tap Back to Options and your cash is kept. If you walk away, cash you put in becomes a voucher.",
        "This screen has a time limit. The countdown keeps running while you read this.",
    )),
    "buy_credit": HelpEntry("Buying print credit", (
        "Coins: {coins}. Bills: {bills}. Not accepted: {not_accepted}.",
        "Put in any amount, then tap Get my credit. No change is given: all of it becomes credit.",
        "You get a bonus on top: {bonus_tiers}.",
        "Your credit is a voucher. The next screen shows its code. Write it down or photograph it.",
        "Use it at payment: tap Use a voucher and type the code. It never expires.",
        "Back works only before you put money in.",
        "This screen has a time limit. If it runs out, the money you put in is saved as credit.",
    )),
    HOW_IT_WORKS: HelpEntry("How it works", (
        f"{STEPS[0]}: send a PDF by USB, Wi-Fi or email, or scan a paper document. Then tick your files.",
        f"{STEPS[1]}: pick Black and White or Color, and how many copies.",
        f"{STEPS[2]}: put in coins or bills. Printing starts when you have paid.",
        f"{STEPS[3]}: your pages come out of the printer. Take them and any change.",
    ), numbered=True, notes=(
        "Coins: {coins}. Bills: {bills}.",
        "Change comes out in {change_coins} coins. Any change the kiosk cannot give becomes a voucher.",
    )),
}


def _duration(minutes: int) -> str:
    """720 -> "12 hours", 90 -> "90 minutes", 2880 -> "2 days"."""
    if minutes % 1440 == 0:
        days = minutes // 1440
        return f"{days} day{'s' if days != 1 else ''}"
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour{'s' if hours != 1 else ''}"
    return f"{minutes} minutes"


def _pesos(values) -> str:
    return ", ".join(f"{money.PESO}{v}" for v in values)


def _setting(db_manager, key: str) -> int:
    """A runtime setting's current value; the catalog's default when the database can't say."""
    from managers import settings_catalog
    try:
        return settings_catalog.get_value(db_manager, key)
    except Exception as e:
        print(f"\u26a0\ufe0f Help: could not read setting {key}: {e}")
        return settings_catalog.get_setting_def(key).current_default()


def help_facts(db_manager=None) -> dict:
    """Every {placeholder} the help text uses. Settings are read when the overlay opens,
    so a fee or window an operator changed shows its current value. Never raises."""
    config = get_config()
    facts = {
        "coins": _pesos(money.COINS),
        "bills": _pesos(money.BILLS),
        "not_accepted": ", ".join(money.NOT_ACCEPTED),
        "change_coins": " and ".join(f"{money.PESO}{v}" for v in money.CHANGE_COINS),
        "bw_price": f"{config.black_and_white_price:g}",
        "color_price": f"{config.color_price:g}",
        "max_copies": config.max_copies,
        "max_files": MAX_FILES_PER_TRANSACTION,
        "max_upload_mb": config.max_upload_size_mb,
        "email_max_mb": config.email_max_attachment_size_mb,
        "email_total_mb": config.email_max_total_attachment_mb,
        "bonus_tiers": ", ".join(f"+{percent}% from {money.PESO}{floor}"
                                 for floor, percent in sorted(BONUS_TIERS)),
    }
    if db_manager is None:
        from managers import settings_catalog as catalog
        facts["pickup_window"] = _duration(catalog.get_setting_def("session_expiry_minutes").default)
        facts["voucher_days"] = catalog.get_setting_def("voucher_expiry_days").default
        facts["digital_fee"] = catalog.get_setting_def("scan_digital_fee").current_default()
    else:
        facts["pickup_window"] = _duration(_setting(db_manager, "session_expiry_minutes"))
        facts["voucher_days"] = _setting(db_manager, "voucher_expiry_days")
        facts["digital_fee"] = _setting(db_manager, "scan_digital_fee")
    return facts


def render_help(key: str, facts: dict) -> HelpEntry:
    """The entry for `key` with its placeholders filled in."""
    entry = HELP[key]
    return HelpEntry(
        entry.title,
        tuple(line.format(**facts) for line in entry.lines),
        entry.numbered,
        tuple(note.format(**facts) for note in entry.notes),
    )
