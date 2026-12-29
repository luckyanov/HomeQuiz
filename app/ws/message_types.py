from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field
from pydantic.aliases import AliasChoices


class WSMessageType(str, Enum):
    HELLO = "hello"
    WELCOME = "welcome"
    QUESTION_PRELOAD = "question_preload"
    QUESTION_START = "question_start"
    QUESTION = "question"
    ANSWER = "answer"
    QUESTION_RESULT = "question_result"
    ROUND_RESULT = "round_result"
    FINAL_RESULT = "final_result"
    STATE_UPDATE = "state_update"
    ERROR = "error"
    PLAYER_UPDATE = "player_update"
    PLAYER_UPDATE_ACK = "player_update_ack"
    PING = "ping"
    PONG = "pong"
    ANSWER_PROGRESS = "answer_progress"
    ANSWER_ACK = "answer_ack"
    # при необходимости добавим:
    # PING = "ping"
    # PONG = "pong"
    # STATE_UPDATE = "state_update"


class WSRole(str, Enum):
    PLAYER = "player"
    HOST = "host"


# ---------- Базовая модель сообщения ----------


class WSBaseMessage(BaseModel):
    """
    Базовое WS-сообщение.

    Все сообщения имеют поле `type`, а полезная нагрузка
    уходит в отдельные модели (payload), чтобы было проще валидировать.
    """

    type: WSMessageType


# ---------- HELLO / WELCOME ----------


class WSHelloPayload(BaseModel):
    """
    Сообщение от клиента при подключении.

    Добавили:
    - player_id: чтобы можно было вернуться к существующей команде;
    - device_id: чтобы привязаться к устройству.
    """

    # Имя игрока (команды). Допускаем alias 'display_name'.
    player_name: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("player_name", "display_name"),
        serialization_alias="player_name",
        min_length=1,
        max_length=64,
    )
    role: WSRole = WSRole.PLAYER
    session_code: Optional[str] = Field(
        default=None,
        description="Код сессии/комнаты. Более не используется, оставлено для совместимости.",
    )

    # Устаревшее поле. Не используем player_id для реконнекта.
    player_id: Optional[int] = Field(
        default=None,
        exclude=True,
    )

    player_token: Optional[str] = Field(
        default=None,
        description="Уникальный токен участника в рамках конкретной сессии. Используется для реконнекта.",
    )

    device_id: Optional[str] = Field(
        default=None,
        description="Идентификатор устройства (например, ANDROID_ID).",
    )

    color: Optional[str] = Field(
        default=None,
        description="Цвет команды в формате '#RRGGBB'.",
    )
    avatar_url: Optional[str] = Field(
        default=None,
        description="Относительный путь /static/session/avatars/... или внешний URL.",
    )

    protocol_version: Optional[int] = Field(
        default=None,
        description="Версия протокола клиента. Позволяет проверять совместимость.",
    )

class WSHelloMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.HELLO, frozen=True)
    payload: WSHelloPayload


class WSWelcomePayload(BaseModel):
    """
    Ответ сервера на HELLO.
    """

    player_id: int
    session_id: Optional[int] = None
    # Токен игрока в рамках конкретной сессии. Клиент должен сохранять его,
    # чтобы при реконнекте можно было восстановить принадлежность к команде.
    player_token: str
    state: str = "waiting_for_start"


class WSWelcomeMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.WELCOME, frozen=True)
    payload: WSWelcomePayload


# ---------- QUESTION ----------


class WSQuestionOption(BaseModel):
    id: int
    text: str


class WSQuestionPayload(BaseModel):
    """
    Вопрос, отправляемый игрокам.
    """

    session_id: int
    question_id: int
    number: int
    points: int = 1
    text: str
    image_url: Optional[str] = None
    # URL звукового файла (если вопрос сопровождается аудио)
    audio_url: Optional[str] = None
    question_type: str  # "choice" | "text" | ...
    time_limit_sec: Optional[int] = None
    options: Optional[List[WSQuestionOption]] = None
    server_ts: Optional[int] = Field(
        default=None,
        description="Unix timestamp (ms) отправки вопроса сервером.",

    )
    round_index: Optional[int] = None
    round_name: Optional[str] = None


class WSQuestionMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.QUESTION, frozen=True)
    payload: WSQuestionPayload


# ---------- ANSWER ----------


class WSAnswerPayload(BaseModel):
    """
    Ответ игрока на вопрос.
    """

    session_id: int
    question_id: int
    player_id: int

    answer_type: str  # "choice" | "text"
    # Для choice-ответов можно прислать option_id либо choice_option_id
    option_id: Optional[int] = Field(
        default=None,
        validation_alias=AliasChoices("option_id", "choice_option_id"),
        serialization_alias="option_id",
    )
    text: Optional[str] = None

    answer_time_ms: int = Field(
        ...,
        ge=0,
        description="Время ответа в миллисекундах от момента появления вопроса на клиенте.",
    )


class WSAnswerMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.ANSWER, frozen=True)
    payload: WSAnswerPayload


# ---------- QUESTION_RESULT ----------


class WSQuestionResultPlayerInfo(BaseModel):
    player_id: int
    display_name: str
    is_correct: bool
    answer_time_ms: int
    points_awarded: int
    total_score: int


class WSCorrectAnswer(BaseModel):
    """
    Универсальное описание правильного ответа,
    чтобы и choice, и text поместились.
    """

    answer_type: str  # "choice" | "text"
    option_id: Optional[int] = None
    text: Optional[str] = None


class WSQuestionResultPayload(BaseModel):
    session_id: int
    question_id: int
    correct_answer: WSCorrectAnswer
    players: List[WSQuestionResultPlayerInfo]


class WSQuestionResultMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.QUESTION_RESULT, frozen=True)
    payload: WSQuestionResultPayload

# ---------- ROUND_RESULT / FINAL_RESULT ----------


class WSPlayerScore(BaseModel):
    player_id: int
    display_name: str
    round_score: int
    total_score: int
    place: int


class WSRoundResultPayload(BaseModel):
    session_id: int
    round_index: int
    round_name: Optional[str] = None
    players: List[WSPlayerScore]


class WSRoundResultMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.ROUND_RESULT, frozen=True)
    payload: WSRoundResultPayload


class WSFinalResultPayload(BaseModel):
    session_id: int
    players: List[WSPlayerScore]


class WSFinalResultMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.FINAL_RESULT, frozen=True)
    payload: WSFinalResultPayload


# ---------- STATE_UPDATE (для реконнекта) ----------


class WSStateUpdatePayload(BaseModel):
    """
    Краткое описание текущего состояния для конкретного игрока:
    - статус сессии;
    - текущий тур/вопрос;
    - текущий счёт;
    - ответил ли он уже на текущий вопрос.
    """

    session_id: int
    status: str
    current_round_index: int
    current_question_index: int

    player_id: int
    player_score: int
    has_answered_current: bool


class WSStateUpdateMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.STATE_UPDATE, frozen=True)
    payload: WSStateUpdatePayload

# ---------- ERROR ----------


class WSErrorPayload(BaseModel):
    code: str
    message: str
    details: Optional[dict] = None


class WSErrorMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.ERROR, frozen=True)
    payload: WSErrorPayload


# ---------- PLAYER_UPDATE ----------

class WSPlayerUpdatePayload(BaseModel):
    """
    Обновление профиля игрока/команды. Клиент отправляет это сообщение
    после получения токена, чтобы заполнить/обновить имя, цвет и аватар.
    Все поля опциональны: сервер обновляет только те, которые присутствуют.
    """

    player_name: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("player_name", "display_name"),
        serialization_alias="player_name",
    )
    color: Optional[str] = None
    avatar_url: Optional[str] = None


class WSPlayerUpdateMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.PLAYER_UPDATE, frozen=True)
    payload: WSPlayerUpdatePayload


class WSPlayerUpdateAckPayload(BaseModel):
    status: str
    error: Optional[str] = None


class WSPlayerUpdateAckMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.PLAYER_UPDATE_ACK, frozen=True)
    payload: WSPlayerUpdateAckPayload


# ---------- PING / PONG ----------

class WSPingPayload(BaseModel):
    seq: int
    client_ts_ms: int


class WSPingMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.PING, frozen=True)
    payload: WSPingPayload


class WSPongPayload(BaseModel):
    seq: int
    client_ts_ms: int
    server_ts_ms: int


class WSPongMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.PONG, frozen=True)
    payload: WSPongPayload


# ---------- ANSWER_PROGRESS ----------

class WSAnswerProgressPayload(BaseModel):
    session_id: int
    question_id: int
    player_id: int
    # Для multiple-choice: массив выбранных option_id.
    selected_option_ids: Optional[List[int]] = None
    # Так же поддерживаем одиночный option_id для обратной совместимости
    option_id: Optional[int] = Field(
        default=None,
        validation_alias=AliasChoices("option_id", "choice_option_id"),
        serialization_alias="option_id",
    )
    # Время, прошедшее с начала вопроса, в миллисекундах
    elapsed_ms: Optional[int] = None


class WSAnswerProgressMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.ANSWER_PROGRESS, frozen=True)
    payload: WSAnswerProgressPayload


# ---------- ANSWER_ACK ----------

class WSAnswerAckPayload(BaseModel):
    question_id: int
    status: str
    error: Optional[str] = None


class WSAnswerAckMessage(WSBaseMessage):
    type: WSMessageType = Field(default=WSMessageType.ANSWER_ACK, frozen=True)
    payload: WSAnswerAckPayload
