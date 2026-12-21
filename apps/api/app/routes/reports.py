"""Case timeline and report downloads (ADR 0009)."""
import re

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import activity, report
from ..db import get_session
from .cases import _case
from ..schemas import TimelineEventOut

router = APIRouter(prefix="/api/v1/cases/{case_id}", tags=["reports"])


@router.get("/timeline", response_model=list[TimelineEventOut])
def get_timeline(case_id: int, db: Session = Depends(get_session)):
    """Entities added, jobs, notes and evidence of the case, newest first (max 1000)."""
    _case(db, case_id)
    return report.timeline(db, case_id)


@router.get("/report")
def get_report(case_id: int, request: Request, format: str = Query("html", pattern="^(html|md)$"), confirmed_only: bool = False,
               db: Session = Depends(get_session)):
    """`html`: printable page (use the browser's Print -> Save as PDF). `md`: Markdown download.
    `confirmed_only`: only links rated confirmed (and what they touch) - for the client version (ADR 0018)."""
    case = _case(db, case_id)
    activity.log(db, case_id, "report", f"{format} report{' (confirmed only)' if confirmed_only else ''}", activity.actor(request))
    db.commit()
    data = report.report_data(db, case, confirmed_only)
    slug = re.sub(r"[^a-z0-9]+", "-", case.name.lower()).strip("-") or f"case-{case_id}"
    if format == "md":
        return Response(report.render_markdown(data), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{slug}.md"'})
    return Response(report.render_html(data), media_type="text/html; charset=utf-8",
                    headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
                             "X-Content-Type-Options": "nosniff"})
