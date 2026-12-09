from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.limiter import limiter
from app.core.security import create_token, hash_password, verify_password
from app.db.models import LeaveBalance, LeaveType, Tenant, User
from app.db.session import SessionLocal
from app.schemas.auth import LoginRequest, SignupRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])
DEFAULT_SICK_LEAVE_DAYS = 10


def _ensure_default_sick_leave(db, tenant_id) -> None:
    db.execute(
        text("select set_config('app.tenant_id', :t, true)"),
        {"t": str(tenant_id)},
    )
    db.scalar(select(Tenant.id).where(Tenant.id == tenant_id).with_for_update())

    sick_leave = db.scalar(
        select(LeaveType).where(
            LeaveType.tenant_id == tenant_id,
            func.lower(LeaveType.name) == "sick leave",
        )
    )
    if sick_leave is None:
        sick_leave = LeaveType(
            tenant_id=tenant_id,
            name="Sick Leave",
            days_per_year=DEFAULT_SICK_LEAVE_DAYS,
        )
        db.add(sick_leave)
        db.flush()

    user_ids = db.scalars(select(User.id).where(User.tenant_id == tenant_id)).all()
    existing_balance_user_ids = set(
        db.scalars(
            select(LeaveBalance.user_id).where(
                LeaveBalance.tenant_id == tenant_id,
                LeaveBalance.leave_type_id == sick_leave.id,
            )
        ).all()
    )
    for user_id in user_ids:
        if user_id not in existing_balance_user_ids:
            db.add(
                LeaveBalance(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    leave_type_id=sick_leave.id,
                    remaining_days=sick_leave.days_per_year,
                )
            )
    db.flush()


@router.post("/signup", response_model=TokenResponse, status_code=201)
@limiter.limit("5/hour")
def signup(request: Request, body: SignupRequest):
    with SessionLocal() as db:
        try:
            tenant = Tenant(name=body.company_name)
            db.add(tenant)
            db.flush()  # get tenant.id
            user = User(
                tenant_id=tenant.id,
                email=body.email.lower(),
                password_hash=hash_password(body.password),
                role="hr_admin",
            )
            db.add(user)
            db.flush()
            _ensure_default_sick_leave(db, tenant.id)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Company or email already registered")
        return TokenResponse(access_token=create_token(user))


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
def login(request: Request, body: LoginRequest):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == body.email.lower()))
        if not user or not verify_password(body.password, user.password_hash):
            raise HTTPException(401, "Invalid email or password")
        _ensure_default_sick_leave(db, user.tenant_id)
        db.commit()
        return TokenResponse(access_token=create_token(user))