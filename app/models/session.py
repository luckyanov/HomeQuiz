from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Integer,
    String,
    DateTime,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db import Base


class GameSession(Base):
    """
    Игровая сессия (конкретная игра по одному квизу).
    """
    __tablename__ = "game_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    quiz_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("quizzes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # "waiting" | "running" | "paused" | "finished"
    status: Mapped[Optional[str]] = mapped_column(String(32), nullable=False, default="waiting")

    # Текущий тур внутри квиза
    current_round_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    # Текущий вопрос внутри тура (по index у Question) (по индексу, не по id)
    current_question_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    quiz: Mapped["Quiz"] = relationship("Quiz")

    # Связь с игроками в сессии
    session_players: Mapped[List["SessionPlayer"]] = relationship(
        "SessionPlayer",
        #if you edited before, pay attention
        back_populates="session",
        cascade="all, delete-orphan",
    )

    # Все ответы в рамках сессии
    answers: Mapped[List["Answer"]] = relationship(
        "Answer",
        back_populates="session",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<GameSession id={self.id} quiz_id={self.quiz_id} "
            f"status={self.status} round={self.current_round_index} "
            f"q_index={self.current_question_index}>"
        )


class SessionPlayer(Base):
    """
    Связь игрока и игровой сессии, с дополнительными данными (очки и т.п.).
    """
    __tablename__ = "session_players"
    __table_args__ = (
        UniqueConstraint("session_id", "player_id", name="uq_session_player"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    session_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("game_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    player_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Токен игрока в рамках конкретной сессии. Используется для
    # идентификации клиента при реконнекте. Токен уникален для
    # комбинации (session, player).
    player_token: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    # Идентификатор устройства, которое сейчас активно для этой
    # команды в рамках сессии. Если игрок реконнектится с нового
    # устройства, это поле обновляется.
    active_device_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )

    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    session: Mapped["GameSession"] = relationship(
        "GameSession",
        back_populates="session_players",
    )
    player: Mapped["Player"] = relationship(
        "Player",
        back_populates="sessions",
    )

    def __repr__(self) -> str:
        return f"<SessionPlayer session_id={self.session_id} player_id={self.player_id} score={self.score}>"
