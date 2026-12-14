# admin_dashboard/routers/guide.py
#
# The operator guide, read from docs/guides/operator.md and rendered here, so the
# Dashboard, Kiosk Admin and the printed copy are one text. Both roles may read it
# (there is nothing to change on it), and it is read at request time, so editing the
# file needs no restart. The guide's `<!-- print-break -->` marker becomes a div the
# print stylesheet turns into a page break, keeping the Quick tasks on page one.

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from markdown import markdown

from admin_dashboard.auth import get_current_user_page
from admin_dashboard.templating import templates
from managers.operator_guide import guide_text

router = APIRouter()

PRINT_BREAK = "<!-- print-break -->"


def render_guide(text: str) -> str:
    """The guide as HTML. Tables are part of the rendered text (`tables`); lists keep
    their tight spacing (`sane_lists`)."""
    html = markdown(text, extensions=["tables", "sane_lists"])
    return html.replace(PRINT_BREAK, '<div class="print-break" aria-hidden="true"></div>')


@router.get("/guide", response_class=HTMLResponse)
def guide_page(request: Request, current_user: dict = Depends(get_current_user_page)):
    return templates.TemplateResponse(
        request, "guide.html",
        {"request": request, "active": "guide", "guide_html": render_guide(guide_text())},
    )
