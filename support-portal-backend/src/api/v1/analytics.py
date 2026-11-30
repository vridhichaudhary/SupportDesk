from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from src.core.authorization import require_any_permission, require_permission
from src.core.dependencies import get_db
from src.core.permissions import permission_engine
from src.models import User, UserRole
from src.schemas.analytics import SupportOverviewResponse
from src.services.analytics import analytics_service


def support_staff(current_user: User = require_any_permission("view_tickets", "view_analytics")):
    if current_user.role == UserRole.CUSTOMER:
        raise HTTPException(status_code=403, detail="Support analytics requires staff access")
    return current_user


router = APIRouter(prefix="/analytics", tags=["analytics"], dependencies=[Depends(support_staff)])


def personal_scope(db, user):
    if permission_engine.has_permission(
        db, None, user.id, user.role, user.organization_id, "view_analytics"
    ):
        return None
    return user.id


@router.get("/overview", response_model=SupportOverviewResponse)
def get_support_overview(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(support_staff),
):
    return analytics_service.overview(
        db, current_user.organization_id, days, personal_scope(db, current_user)
    )


@router.get("/executive")
def get_executive_dashboard(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = require_permission("view_analytics"),
):
    return analytics_service.get_executive_dashboard(db, current_user.organization_id, days)


@router.get("/manager")
def get_manager_dashboard(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = require_permission("view_analytics"),
):
    return analytics_service.get_manager_dashboard(db, current_user.organization_id, days)


@router.get("/agent")
def get_agent_dashboard(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(support_staff),
):
    return analytics_service.get_agent_dashboard(
        db, current_user.organization_id, current_user.id, days
    )


@router.get("/trends")
def get_trends(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(support_staff),
):
    return analytics_service.get_trends(
        db, current_user.organization_id, days, personal_scope(db, current_user)
    )


@router.get("/export", response_class=PlainTextResponse)
def export_analytics(
    type: Literal["overview", "executive", "manager", "agent"] = Query("overview"),
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(support_staff),
):
    agent_id = personal_scope(db, current_user)
    if type in ("executive", "manager") and agent_id is not None:
        raise HTTPException(status_code=403, detail="Not authorized for workspace exports")
    if type == "agent":
        agent_id = current_user.id
    csv_data = analytics_service.export_csv(db, current_user.organization_id, type, days, agent_id)
    return PlainTextResponse(
        csv_data,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="supportdesk_{type}_{days}d.csv"',
            "Cache-Control": "private, no-store",
        },
    )
