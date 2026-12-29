from __future__ import annotations

from typing import Generator
from fastapi import HTTPException

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker, declarative_base, Session

from .config import get_settings

settings = get_settings()

# Доп. параметры для SQLite (иначе будут проблемы с многопоточностью)
connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

# Создаём движок SQLAlchemy
engine = create_engine(
    settings.database_url,
    future=True,
    echo=settings.sql_echo,
    connect_args=connect_args,
)

# Фабрика сессий
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# Базовый класс для моделей
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """
    Dependency для FastAPI: выдаёт сессию БД на время обработки запроса.

    Пример использования:
        def endpoint(db: Session = Depends(get_db)):
            ...
    """
    try:
        db = SessionLocal()
    except OperationalError:
        # даже при создании сессии может бахнуть, если сервер недоступен
        raise HTTPException(
            status_code=500,
            detail="DB_CONNECTION_FAILED",
        )

    try:
        yield db
    finally:
        db.close()
