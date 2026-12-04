# managers/printer_ipp.py
#
# What the printer itself reports (IPP `printer-state-reasons`), as opposed to
# the copy CUPS keeps in its queue's `Alerts:` line. CUPS only refreshes that
# line some of the time (and over the HP Smart Tank's USB bridge it can show
# `Alerts: none` with the tray out, or keep `media-empty-report` after paper
# was loaded again), so anything deciding "is the tray empty / jammed" should
# ask the printer.

import re
import subprocess

# The reasons that mean the tray is empty, as the printer or CUPS spells them.
MEDIA_EMPTY_REASONS = ("media-empty", "media-needed")


class PrinterNotAnswering(OSError):
    """The queue has an IPP address but the printer gave no state back (refused
    connection, empty or unparseable reply)."""


def device_uri(printer_name: str):
    """The queue's device URI from `lpstat -v`, if it is an IPP one (e.g. the USB bridge)."""
    result = subprocess.run(['lpstat', '-v', printer_name], capture_output=True, text=True, timeout=5)
    match = re.search(r'\b(ipps?://\S+)', result.stdout)
    return match.group(1) if match else None


def ipp_reasons(printer_name: str):
    """printer-state-reasons straight from the printer.

    A list when the printer answered (empty when it reports `none`), or None
    when the queue has no IPP address to ask. Raises PrinterNotAnswering (an
    OSError) when it has one but the printer gave no state-reasons line, and
    OSError or subprocess.TimeoutExpired when ipptool itself fails or hangs, so
    a caller can tell "reports nothing wrong" from "didn't answer"."""
    uri = device_uri(printer_name)
    if not uri:
        return None
    result = subprocess.run(['ipptool', '-tv', uri, 'get-printer-attributes.test'],
                            capture_output=True, text=True, timeout=5)
    match = re.search(r'printer-state-reasons \([^)]*\) = (\S+)', result.stdout)
    if not match:
        raise PrinterNotAnswering(f"no printer-state-reasons from {uri}")
    if match.group(1) == 'none':
        return []
    return match.group(1).split(',')


def has_reason(reasons, prefixes) -> bool:
    """Reasons carry a severity suffix (media-empty-error, media-empty-report, ...)."""
    return any(reason.startswith(prefix) for reason in reasons for prefix in prefixes)


# ---- How a job ended (ADR 0013) -----------------------------------------------
#
# A job leaves `lpstat -o` whether it printed, was cancelled or was aborted, so
# that alone can't say it printed. CUPS keeps each finished job's state
# (`PreserveJobHistory`, on by default), read with ipptool's bundled
# get-job-attributes.test. Checked on the kiosk 2026-12-03: a normal job ends
# `completed` / `job-completed-successfully` a few seconds after its last sheet
# comes out; `cancel <id>` ends it `canceled` / `job-canceled-by-user`.
# Its `job-media-sheets-completed` counts sheets sent, not sheets out (5 for a
# job cancelled with 3 out), so it is never used: managers/printer_counter.py
# reads the printer's own count.

# A `completed` job with one of these reasons printed; any other reason on a
# completed job (job-completed-with-errors, ...) didn't, or not all of it.
PRINTED_REASONS = ("job-completed-successfully", "job-completed-with-warnings")


class JobState:
    """A finished (or still running) job's `job-state` and `job-state-reasons`."""

    def __init__(self, state, reasons):
        self.state = state          # 'completed', 'canceled', 'aborted', 'processing', ...
        self.reasons = list(reasons)

    @property
    def printed(self):
        """True only for a job CUPS says finished without errors."""
        return self.state == "completed" and any(r in PRINTED_REASONS for r in self.reasons)

    @property
    def finished(self):
        return self.state in ("completed", "canceled", "aborted")

    def describe(self):
        return f"{self.state} ({', '.join(self.reasons) or 'no reason'})"

    def __repr__(self):
        return f"JobState({self.state!r}, {self.reasons!r})"


def parse_job_state(ipptool_output):
    """JobState from `ipptool -tv ... get-job-attributes.test` output, or None."""
    state = re.search(r'^\s*job-state \([^)]*\) = (\S+)', ipptool_output or "", re.M)
    if not state:
        return None
    reasons = re.search(r'^\s*job-state-reasons \([^)]*\) = (\S+)', ipptool_output, re.M)
    return JobState(state.group(1), reasons.group(1).split(',') if reasons else [])


def job_number(job_id):
    """'HP_Smart_Tank-248' -> 248 (lp's request id); None if it has no number."""
    try:
        return int(str(job_id).rsplit('-', 1)[-1])
    except (TypeError, ValueError):
        return None


def cups_job_state(job_id, timeout=5):
    """The job's JobState as CUPS has it, or None when that can't be known
    (no ipptool, CUPS not answering, the job not found). Never raises."""
    number = job_number(job_id)
    if number is None:
        return None
    try:
        result = subprocess.run(
            ['ipptool', '-tv', f'ipp://localhost/jobs/{number}', 'get-job-attributes.test'],
            capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_job_state(result.stdout)
