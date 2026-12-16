
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db


router = APIRouter()


@router.get("/health", tags=["Health"])
def health_check():

    return {
        "status": "ok",
        "service": "enterprise-ai-support-api",
        "version": "0.2.0"
    }


@router.get("/health/database", tags=["Health"])
def database_health(
    db: Session = Depends(get_db)
):

    try:
        result = db.execute(text("SELECT 1"))

        result.scalar()

        return {
            "status": "ok",
            "database": "PostgreSQL",
            "message": "Database connection successful"
        }

    except Exception:
        raise HTTPException(
        status_code=503,
        detail="Database connection unavailable"
        )
