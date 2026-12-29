from functools import lru_cache
from typing import List, Optional

try:
    # pydantic v2 + pydantic-settings
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ImportError:
    # fallback для pydantic v1 (если что – просто поменяешь импорты/сигнатуры)
    from pydantic import BaseSettings  # type: ignore

    SettingsConfigDict = dict  # заглушка, чтобы не падало при проверке типов


class Settings(BaseSettings):
    """
    Глобальные настройки приложения.

    Всё, что потенциально может меняться между окружениями
    (dev/stage/prod/домашний сервер) — выносим сюда.
    """
    # Общие настройки
    app_name: str = "Home Quiz Server"
    debug: bool = False
    environment: str = "development"

    # Настройки сервера
    host: str = "127.0.0.1"
    port: int = 8000

    # База данных
    # Пример для SQLite:
    # sqlite:///./quiz.db
    # Пример для Postgres:
    database_url: str = "sqlite:///./quiz.db"
    sql_echo: bool = False  # логировать SQL-запросы (можно включать в отладке)

    # CORS — потом можно ограничить под конкретные домены/клиентов
    cors_origins: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    cors_allow_credentials: bool = True
    cors_allow_methods: List[str] = ["*"]
    cors_allow_headers: List[str] = ["*"]

    # Директория для статики (изображения вопросов и т.п.)
    static_dir: str = "static"

    # Секреты / токены (на будущее, для авторизации/подписей)
    secret_key: Optional[str] = None
    access_token_expire_minutes: int = 60 * 24  # на будущее

    # pydantic-settings конфиг (для v2)
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # игнорировать лишние env-переменные
    )


@lru_cache
def get_settings() -> Settings:
    """
    Кэшируем настройки, чтобы не пересоздавать объект Settings
    на каждый запрос (рекомендация FastAPI).
    """
    return Settings()
