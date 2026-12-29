from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError

from app.config import get_settings
from app.db import get_db

router = APIRouter(prefix="/health", tags=["health"])#router = APIRouter(tags=["system"])

settings = get_settings()

@router.get("")
def health_check(db: Session = Depends(get_db)):
    """
    Простой health-check
    """
    try:
        db.execute(text("SELECT 1"))
    except OperationalError:
        return {
            "status": "error",
            "database": "unavailable",
        }

    return {
        "status": "ok",
        "database": "ok",
    }

"""@router.get("/health")
async def health_check():
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
    }"""
