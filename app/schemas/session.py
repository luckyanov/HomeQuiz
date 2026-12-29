from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class SessionCreateSchema(BaseModel):
    """
    Данные для создания игровой сессии.
    """

    quiz_id: int


class SessionSchema(BaseModel):
    """
    Базовое представление GameSession для REST/админки.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    quiz_id: int
    created_at: datetime
    status: str
    current_round_index: int
    current_question_index: int


class SessionPlayerSchema(BaseModel):
    """
    Игрок (команда) в контексте конкретной сессии: кто, сколько очков и когда присоединился.
    """

    #model_config = ConfigDict(from_attributes=True)

    player_id: int
    display_name: str
    score: int
    joined_at: datetime
    is_online: bool
    total_score: int
    color: Optional[str]
    avatar_url: Optional[str]

class SessionClientSchema(BaseModel):
    """
    Игрок/команда для экрана админки: с цветом, аватаром и флагом online.
    """
    player_id: int
    display_name: str
    color: Optional[str] = None
    avatar_url: Optional[str] = None
    score: int
    joined_at: datetime
    is_online: bool
