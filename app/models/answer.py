# app/models/answer.py
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db import Base


class Answer(Base):
    """
    Ответ игрока на конкретный вопрос в конкретной сессии.
    """
    __tablename__ = "answers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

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
    question_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    answer_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # "choice" | "text"

    choice_option_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("choice_options.id", ondelete="SET NULL"),
        nullable=True,
    )

    answer_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    answer_time_ms: Mapped[int] = mapped_column(Integer, nullable=False)

    is_correct: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    points_awarded: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    session: Mapped["GameSession"] = relationship("GameSession", back_populates="answers")
    player: Mapped["Player"] = relationship("Player")
    question: Mapped["Question"] = relationship("Question")
    choice_option: Mapped[Optional["ChoiceOption"]] = relationship("ChoiceOption")

    def __repr__(self) -> str:
        return (
            f"<Answer id={self.id} session_id={self.session_id} "
            f"player_id={self.player_id} question_id={self.question_id}>"
        )
