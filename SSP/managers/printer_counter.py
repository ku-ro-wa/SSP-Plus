"""
The printer's own lifetime page count (issue #182).

The HP Smart Tank publishes its usage counters on the same address as its IPP
service (the ipp-usb bridge, `localhost:60000`), as HP's LEDM XML:

    http://localhost:60000/DevMgmt/ProductUsageDyn.xml
      <pudyn:PrinterSubunit>
        <dd:TotalImpressions PEID="5082">1352</dd:TotalImpressions>

Checked on the kiosk (2026-12-01): it goes up by one as each sheet comes out,
counts only finished sheets (a sheet half printed when the power went wasn't
counted), and is kept by the printer across a power cut. CUPS doesn't pass it
on, so it's read straight from the printer.

`read_page_count()` never raises: None means "not known" (SIM_MODE, no IPP
address, the printer not answering, an unexpected reply).
"""
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

USAGE_PATH = "/DevMgmt/ProductUsageDyn.xml"
TIMEOUT_SECONDS = 2.0

_urls = {}   # printer name -> usage URL, once found


def parse_total_impressions(xml_text):
    """PrinterSubunit's TotalImpressions as an int, or None. Matched by local
    name, so a firmware with other namespace versions still parses. The
    per-paper-size TotalImpressions under UsageByMedia are ignored."""
    try:
        root = ET.fromstring(xml_text)
    except (ET.ParseError, TypeError, ValueError):
        return None
    for subunit in root:
        if not subunit.tag.endswith('}PrinterSubunit') and subunit.tag != 'PrinterSubunit':
            continue
        for child in subunit:
            if child.tag.endswith('}TotalImpressions') or child.tag == 'TotalImpressions':
                try:
                    return int((child.text or '').strip())
                except ValueError:
                    return None
    return None


def usage_url_for(device_uri):
    """ipp://localhost:60000/ipp/print -> http://localhost:60000/DevMgmt/ProductUsageDyn.xml"""
    if not device_uri:
        return None
    parsed = urllib.parse.urlsplit(device_uri)
    scheme = {'ipp': 'http', 'ipps': 'https'}.get(parsed.scheme)
    if not scheme or not parsed.hostname:
        return None
    return f"{scheme}://{parsed.netloc}{USAGE_PATH}"


def _usage_url(printer_name):
    if printer_name not in _urls:
        from managers.printer_ipp import device_uri
        url = usage_url_for(device_uri(printer_name))
        if not url:
            return None
        _urls[printer_name] = url
    return _urls[printer_name]


_last_problem = None   # why the last read failed, so each new reason is logged once


def _note(problem):
    """Log why the count can't be read, once per distinct reason (a printer that
    is off would otherwise fill app.log every few seconds). None: it worked."""
    global _last_problem
    if problem != _last_problem and problem is not None:
        print(f"Printer page count unreadable: {problem}")
    elif problem is None and _last_problem is not None:
        print("Printer page count readable again")
    _last_problem = problem


def read_page_count(printer_name=None, timeout=TIMEOUT_SECONDS):
    """The printer's lifetime page count, or None when it can't be read."""
    try:
        from config import get_config
        config = get_config()
        if config.sim_mode:
            return None
        url = _usage_url(printer_name or config.printer_name)
        if not url:
            _note(f"no IPP address for {printer_name or config.printer_name} in lpstat -v")
            return None
        with urllib.request.urlopen(url, timeout=timeout) as response:
            count = parse_total_impressions(response.read(1_000_000))
        _note(None if count is not None else f"no TotalImpressions in {url}")
        return count
    except Exception as e:
        _note(f"{type(e).__name__}: {e}")
        return None
