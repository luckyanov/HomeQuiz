from fastapi import FastAPI

from .routes_health import router as health_router
from .routes_quiz import router as quiz_router
from .routes_session import router as session_router
from .routes_player import router as player_router
from .routes_admin import router as admin_router


def register_routers(app: FastAPI) -> None:
    """
    Подключение всех роутеров к приложению FastAPI.
    """
    app.include_router(health_router)
    app.include_router(quiz_router)
    app.include_router(session_router)
    app.include_router(player_router)
    app.include_router(admin_router)


__all__ = [
    "register_routers",
]
