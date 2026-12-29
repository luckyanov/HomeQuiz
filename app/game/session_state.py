from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional, List


@dataclass
class PlayerState:
    """
    Текущее состояние игрока внутри сессии (in-memory).
    """
    player_id: int
    display_name: str
    score: int = 0
    last_answer_time_ms: Optional[int] = None


@dataclass
class AnswerState:
    """
    Ответ игрока на текущий вопрос (in-memory).
    """
    player_id: int
    answer_type: str  # "choice" | "text"
    option_id: Optional[int] = None
    text: Optional[str] = None
    answer_time_ms: int = 0
    is_correct: Optional[bool] = None
    points_awarded: Optional[int] = None


@dataclass
class QuestionState:
    """
    Состояние текущего вопроса внутри сессии.
    """
    question_id: int
    started_at: datetime
    finished_at: Optional[datetime] = None
    answers: Dict[int, AnswerState] = field(default_factory=dict)  # player_id -> AnswerState


@dataclass
class GameSessionState:
    """
    In-memory состояние игровой сессии.

    Это дополняет данные в БД (GameSession, SessionPlayer, Answer),
    но не заменяет их — используется для оперативной логики.
    """
    session_id: int
    quiz_id: int
    status: str
    current_round_index: int
    current_question_index: int
    players: Dict[int, PlayerState] = field(default_factory=dict)  # player_id -> PlayerState
    current_question: Optional[QuestionState] = None


# ---------- Результаты по вопросу ----------


@dataclass
class PlayerResult:
    """
    Результат одного игрока по текущему вопросу.
    Используем и для REST/WS.
    """
    player_id: int
    display_name: str
    is_correct: bool
    answer_time_ms: int
    points_awarded: int
    total_score: int


@dataclass
class QuestionResult:
    """
    Итог по вопросу: правильный ответ + список игроков и их результаты.
    """
    session_id: int
    question_id: int
    answer_type: str  # "choice" | "text"
    correct_option_id: Optional[int] = None
    correct_text: Optional[str] = None
    players: List[PlayerResult] = field(default_factory=list)

# ---------- Результаты по туру ----------


@dataclass
class RoundPlayerResult:
    player_id: int
    display_name: str
    round_score: int
    total_score: int
    place: int


@dataclass
class RoundResult:
    session_id: int
    round_index: int
    round_name: Optional[str]
    players: List[RoundPlayerResult] = field(default_factory=list)
