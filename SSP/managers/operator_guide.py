"""
The operator guide: one file, three places. `docs/guides/operator.md` is
the only copy — the Admin Dashboard's /guide page renders it, Kiosk Admin's Guide
button shows it, and printing /guide is the copy kept in the cabinet.

Qt-free, so the dashboard process (a separate FastAPI app) can import it.
"""

from pathlib import Path

# docs/guides/operator.md, from SSP/managers/operator_guide.py
GUIDE_PATH = Path(__file__).resolve().parents[2] / "docs" / "guides" / "operator.md"

# Shown when the file isn't on the kiosk, instead of an empty box or a crash.
MISSING_MESSAGE = "The operator guide is missing (docs/guides/operator.md). Ask the developer for a copy."


def guide_text(path=None) -> str:
    """The guide's Markdown, or MISSING_MESSAGE when the file can't be read."""
    try:
        return Path(path or GUIDE_PATH).read_text(encoding="utf-8")
    except OSError:
        return MISSING_MESSAGE
