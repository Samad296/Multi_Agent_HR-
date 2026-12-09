from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.deps import TenantContext, get_context
from app.api.routes import auth, chat, documents, leave, leave_ui, users
from app.core.limiter import limiter
from app.services.leave_service import LeaveError


app = FastAPI(title="HR Knowledge Agent",
              version="0.1.0",
              description="A private HR assistant for your company. ")

# rate limiting: the limiter object is shared, and over-limit calls get a clean 429
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(leave.router)
app.include_router(leave_ui.router)      # manual screens: balances, requests, cancel, pending, decide
app.include_router(documents.router)
app.include_router(chat.router)


@app.exception_handler(LeaveError)
def leave_error_handler(request: Request, exc: LeaveError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.get("/me")
def me(ctx: TenantContext = Depends(get_context)):
    return {"tenant_id": str(ctx.tenant_id), "user_id": str(ctx.user_id), "role": ctx.role}


@app.get("/health")
def health():
    return {"status": "ok"}


# The frontend is served from BACKEND/frontend at /app. Keep this LAST so it never shadows an API route.
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")