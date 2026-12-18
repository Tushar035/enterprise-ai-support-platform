from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.health import router as health_router
from app.api.routes.tenants import router as tenants_router
from app.api.routes.users import router as users_router
from app.api.routes.auth import router as auth_router
from app.api.routes.profile import router as profile_router
from app.api.routes.tickets import router as tickets_router
from app.api.routes.ticket_comments import router as ticket_comments_router


app = FastAPI(
    title="Enterprise AI Support Platform API",
    description="Backend API for the multi-tenant AI customer support platform.",
    version="0.1.0",
)

# Local development only. Restrict CORS origins explicitly in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(tenants_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(profile_router, prefix="/api/v1")
app.include_router(tickets_router, prefix="/api/v1")
app.include_router(ticket_comments_router, prefix="/api/v1")

@app.get("/", tags=["Root"])
def root() -> dict[str, str]:
    return {
        "message": "Enterprise AI Support Platform API is running",
        "docs": "/docs",
    }
