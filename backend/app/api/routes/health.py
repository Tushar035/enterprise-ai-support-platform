from fastapi import APIRouter

router = APIRouter()


@router.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Return a simple liveness response for the API."""
    return {
        "status": "ok",
        "service": "enterprise-ai-support-api",
        "version": "0.1.0",
    }
