from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class AnswerInSchema(BaseModel):
    """
    Входные данные ответа (REST или WebSocket).
    """

    session_id: int
    question_id: int
    answer_type: str  # "choice" | "text"
    option_id: Optional[int] = None
    text: Optional[str] = None
    answer_time_ms: int


class AnswerSchema(BaseModel):
    """
    Ответ в том виде, как храним/отдаём.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    player_id: int
    question_id: int
    answer_type: str
    choice_option_id: Optional[int] = None
    answer_text: Optional[str] = None
    answer_time_ms: int
    is_correct: Optional[bool] = None
    points_awarded: Optional[int] = None
    created_at: datetime
