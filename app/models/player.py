from __future__ import annotations

from typing import List, Optional

from sqlalchemy import Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Player(Base):
    """
    Игрок / команда.

    На уровне доменной логики это одна сущность:
    - display_name — название команды;
    - color       — цвет команды (hex);
    - avatar_url  — путь к картинке (в /static/...).
    """

    __tablename__ = "players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    display_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # Цвет команды (например "#FFAA00")
    color: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    # Относительный путь или URL до аватарки (static/avatars/...)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    device_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        index=True,
        unique=True,
    )

    # На будущее: связь с Team (если будешь использовать)
    """team_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("teams.id"),
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    team: Mapped[Optional["Team"]] = relationship("Team", back_populates="players")"""

    # связь с участием в сессиях (SessionPlayer)
    sessions: Mapped[List["SessionPlayer"]] = relationship(
        "SessionPlayer",
        back_populates="player",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Player id={self.id} name={self.display_name!r}>"
