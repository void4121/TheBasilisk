"""Automation rules of a case: list, add, enable/disable, delete (ADR 0017)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..automation import check_rule
from ..db import get_session
from ..models import AutoRule
from ..schemas import AutoRuleIn, AutoRuleOut, AutoRulePatch
from .cases import _case

router = APIRouter(prefix="/api/v1/cases/{case_id}/automations", tags=["automations"])


def _one(db: Session, case_id: int, rule_id: int) -> AutoRule:
    r = db.get(AutoRule, rule_id)
    if not r or r.case_id != case_id:
        raise HTTPException(404, "rule not found")
    return r


@router.get("", response_model=list[AutoRuleOut])
def list_rules(case_id: int, db: Session = Depends(get_session)):
    _case(db, case_id)
    rows = db.scalars(select(AutoRule).where(AutoRule.case_id == case_id).order_by(AutoRule.id)).all()
    return [AutoRuleOut(id=r.id, entity_type=r.entity_type, transform=r.transform, enabled=r.enabled,
                        problem=check_rule(r.entity_type, r.transform)) for r in rows]


@router.post("", response_model=AutoRuleOut)
def add_rule(case_id: int, body: AutoRuleIn, db: Session = Depends(get_session)):
    """Run `transform` on every NEW `entity_type` entity of this case (also those made by other rules, up to 3 steps)."""
    _case(db, case_id)
    if problem := check_rule(body.entity_type, body.transform):
        raise HTTPException(400, problem)
    r = AutoRule(case_id=case_id, entity_type=body.entity_type, transform=body.transform, enabled=True)
    db.add(r)
    db.commit()
    return AutoRuleOut(id=r.id, entity_type=r.entity_type, transform=r.transform, enabled=True, problem=None)


@router.patch("/{rule_id}", response_model=AutoRuleOut)
def toggle_rule(case_id: int, rule_id: int, body: AutoRulePatch, db: Session = Depends(get_session)):
    r = _one(db, case_id, rule_id)
    r.enabled = body.enabled
    db.commit()
    return AutoRuleOut(id=r.id, entity_type=r.entity_type, transform=r.transform, enabled=r.enabled,
                       problem=check_rule(r.entity_type, r.transform))


@router.delete("/{rule_id}")
def delete_rule(case_id: int, rule_id: int, db: Session = Depends(get_session)):
    db.delete(_one(db, case_id, rule_id))
    db.commit()
    return {"deleted": rule_id}
