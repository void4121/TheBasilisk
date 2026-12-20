"""Saved graph views per case (positions, hidden types, zoom/pan). ADR 0010."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import GraphView
from ..schemas import ViewIn, ViewOut
from .cases import _case

router = APIRouter(prefix="/api/v1/cases/{case_id}/views", tags=["views"])
MAX_POSITIONS = 20_000


def _out(v: GraphView) -> ViewOut:
    return ViewOut(id=v.id, name=v.name, **v.data)


@router.get("", response_model=list[ViewOut])
def list_views(case_id: int, db: Session = Depends(get_session)):
    _case(db, case_id)
    return [_out(v) for v in db.scalars(select(GraphView).where(GraphView.case_id == case_id).order_by(GraphView.name))]


@router.put("", response_model=ViewOut)
def save_view(case_id: int, body: ViewIn, db: Session = Depends(get_session)):
    """Create or overwrite the view with this name."""
    _case(db, case_id)
    if len(body.positions) > MAX_POSITIONS:
        raise HTTPException(400, "too many positions")
    data = body.model_dump(exclude={"name"})
    v = db.scalar(select(GraphView).where(GraphView.case_id == case_id, GraphView.name == body.name))
    if v:
        v.data = data
    else:
        v = GraphView(case_id=case_id, name=body.name, data=data)
        db.add(v)
    db.commit()
    return _out(v)


@router.delete("/{view_id}")
def delete_view(case_id: int, view_id: int, db: Session = Depends(get_session)):
    v = db.get(GraphView, view_id)
    if not v or v.case_id != case_id:
        raise HTTPException(404, "view not found")
    db.delete(v)
    db.commit()
    return {"deleted": view_id}
