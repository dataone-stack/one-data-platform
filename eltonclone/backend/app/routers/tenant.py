from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import airflow
from ..db import get_db
from ..models import Pipeline, Tag, Tenant, User
from ..schedule import CUSTOM_EXAMPLES, SCHEDULE_OPTIONS
from ..security import current_user
from ..serializers import ok, paginate, user_out

router = APIRouter(prefix="/tenant", tags=["tenant"])


@router.get("/schedule_frequency_options")
def schedule_options(user: User = Depends(current_user)):
    return ok({"schedule_frequency_options": SCHEDULE_OPTIONS, "custom_examples": CUSTOM_EXAMPLES})


@router.get("/settings")
def settings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok({"settings": db.get(Tenant, user.tenant_id).settings})


@router.get("/users")
def users(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).where(User.tenant_id == user.tenant_id, User.is_active)).all()
    return ok({"users": [user_out(u) for u in rows]})


@router.get("/tags")
def tags(page: int = 1, page_size: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Tag).where(Tag.tenant_id == user.tenant_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Tag.name).offset((page - 1) * page_size).limit(page_size)).all()
    return ok([{"id": t.id, "name": t.name, "color": t.color} for t in rows], paginate(page, page_size, total))


class TagIn(BaseModel):
    name: str
    color: str = "blue"


@router.post("/tags")
def create_tag(body: TagIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = Tag(tenant_id=user.tenant_id, name=body.name.strip(), color=body.color)
    db.add(t)
    db.commit()
    return ok({"id": t.id, "name": t.name, "color": t.color})


@router.get("/usage")
def usage(feature_name: str = "data_pipeline", user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.scalar(select(func.count(Pipeline.id)).where(Pipeline.tenant_id == user.tenant_id, Pipeline.is_active))
    return ok({"usage": {"feature_name": feature_name, "feature_usage": n, "feature_limit": None,
                         "reach_limit": False, "exceed_limit": False}})


@router.get("/airflow/health")
def airflow_health(user: User = Depends(current_user)):
    if not airflow.enabled():
        return ok({"enabled": False})
    try:
        return ok({"enabled": True, "health": airflow.health()})
    except Exception as e:  # surfaced to the UI as a banner, never fatal
        return ok({"enabled": True, "error": str(e)})
