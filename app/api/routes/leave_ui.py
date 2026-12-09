"""Routes for the manual leave screens (buttons and forms).

They call the same service functions as the chat, so every rule lives in one place.
LeaveError is turned into the right HTTP status by the global handler in main.py,
which reads exc.status_code, so there is no try/except here.

Save as app/api/routes/leave_ui.py
"""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import TenantContext, get_context
from app.db.tenant import tenant_session
from app.schemas.leave import LeaveBalanceSetIn, LeaveTypeManageIn
from app.services import leave_service as svc

router = APIRouter(prefix="/leave", tags=["leave (screens)"])


def ctx_for(*roles: str):
    """Dependency: the signed-in user's context. With roles given, any other role gets 403."""
    def dep(ctx: TenantContext = Depends(get_context)) -> TenantContext:
        if roles and ctx.role not in roles:
            raise HTTPException(403, "Your role does not allow this action")
        return ctx
    return dep


class SubmitIn(BaseModel):
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    reason: str | None = None


class DecideIn(BaseModel):
    approve: bool
    reason: str | None = None


# ---------------- any signed-in user ----------------

@router.get("/types")
def leave_types(ctx: TenantContext = Depends(ctx_for())):
    with tenant_session(ctx) as db:
        return [{"id": str(t.id), "name": t.name} for t in svc.list_types(db)]


@router.get("/balances")
def my_balances(ctx: TenantContext = Depends(ctx_for())):
    with tenant_session(ctx) as db:
        return svc.get_balances(db, ctx)


@router.get("/requests")
def my_requests(ctx: TenantContext = Depends(ctx_for())):
    with tenant_session(ctx) as db:
        names = {t.id: t.name for t in svc.list_types(db)}
        return [
            {
                "id": str(r.id),
                "leave_type": names.get(r.leave_type_id, ""),
                "start_date": r.start_date,
                "end_date": r.end_date,
                "days": svc.working_days(r.start_date, r.end_date),
                "status": r.status,
                "reason": r.reason,
                "decision_reason": r.decision_reason,
            }
            for r in svc.list_requests(db, ctx)
            if r.user_id == ctx.user_id
        ]


@router.post("/requests", status_code=201)
def submit(body: SubmitIn, ctx: TenantContext = Depends(ctx_for())):
    with tenant_session(ctx) as db:
        req = svc.submit_request(db, ctx, body.leave_type_id, body.start_date, body.end_date, body.reason)
        return {"id": str(req.id), "status": req.status}


@router.post("/requests/{request_id}/cancel")
def cancel(request_id: uuid.UUID, ctx: TenantContext = Depends(ctx_for())):
    with tenant_session(ctx) as db:
        req = svc.cancel_request(db, ctx, request_id)
        return {"id": str(req.id), "status": req.status}


# ---------------- managers and HR admins ----------------

@router.get("/pending")
def pending(ctx: TenantContext = Depends(ctx_for(*svc.APPROVER_ROLES))):
    with tenant_session(ctx) as db:
        return [
            {
                "id": str(p.id),
                "employee_name": p.employee_name,
                "start_date": p.start_date,
                "end_date": p.end_date,
                "days": svc.working_days(p.start_date, p.end_date),
                "reason": p.reason,
            }
            for p in svc.list_pending_for_approver(db, ctx)
        ]


@router.post("/requests/{request_id}/decide")
def decide(request_id: uuid.UUID, body: DecideIn,
           ctx: TenantContext = Depends(ctx_for(*svc.APPROVER_ROLES))):
    with tenant_session(ctx) as db:
        req = svc.decide_request(db, ctx, request_id, body.approve, body.reason, via="ui")
        return {"id": str(req.id), "status": req.status}


# ---------------- HR leave setup ----------------

@router.get("/admin/setup")
def admin_setup(ctx: TenantContext = Depends(ctx_for("hr_admin"))):
    with tenant_session(ctx) as db:
        return svc.get_hr_setup(db, ctx)


@router.post("/admin/types", status_code=201)
def create_type(
    body: LeaveTypeManageIn,
    ctx: TenantContext = Depends(ctx_for("hr_admin")),
):
    with tenant_session(ctx) as db:
        return svc.create_leave_type(db, ctx, body.name, body.days_per_year)


@router.patch("/admin/types/{leave_type_id}")
def update_type(
    leave_type_id: uuid.UUID,
    body: LeaveTypeManageIn,
    ctx: TenantContext = Depends(ctx_for("hr_admin")),
):
    with tenant_session(ctx) as db:
        return svc.update_leave_type(
            db, ctx, leave_type_id, body.name, body.days_per_year
        )


@router.put("/admin/balances")
def set_balance(
    body: LeaveBalanceSetIn,
    ctx: TenantContext = Depends(ctx_for("hr_admin")),
):
    with tenant_session(ctx) as db:
        return svc.set_employee_balance(
            db, ctx, body.user_id, body.leave_type_id, body.remaining_days
        )