from __future__ import annotations

from typing import List, Optional, Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------
#   Варианты ответов
# ---------------------------


class QuestionOptionSchema(BaseModel):
    """
    Вариант ответа на вопрос.
    Для клиента по умолчанию НЕ отдаём is_correct (чтобы нельзя было подсмотреть),
    но для админки можно использовать include_correct=1.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    is_correct: Optional[bool] = None
    # Если когда-нибудь захочешь привязать к туру сам вариант, тут можно развернуть:
    # round_index: Optional[int] = None
    # round_name: Optional[str] = None
    # round_color: Optional[str] | None = None


# ---------------------------
#   Вопрос
# ---------------------------


class QuestionSchema(BaseModel):
    """
    Вопрос квиза в формате, удобном для REST и WebSocket.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    index: int

    # Тур / раунд вопроса
    round_index: int
    round_name: Optional[str] = None
    round_color: Optional[str] = None

    text: str
    image_url: Optional[str] = None
    # URL звукового файла, если есть ("/static/uploads/audio/..." или иной путь)
    audio_url: Optional[str] = None

    # "choice" / "text" (на фронте маппится на свои типы)
    question_type: str
    time_limit_sec: Optional[int] = None
    points: int = 1

    # Для текстовых вопросов — паттерн правильного ответа
    correct_answer_pattern: Optional[str] = None

    # Скрытый вопрос (например, для технических / служебных)
    is_hidden: bool = False
    # Для вопросов с вариантами — список опций
    options: Optional[List[QuestionOptionSchema]] = None


# ---------------------------
#   Стиль квиза (style)
# ---------------------------

# Варианты фона для тура. Помимо предустановленных значений можно выбрать
# пользовательскую картинку ("custom"), адрес которой хранится отдельно.
RoundTexture = Literal["none", "paper", "noise", "custom"]


class QuizStyleSettings(BaseModel):
    """
    Настройки оформления квиза.
    Формат должен строго совпадать с тем, что ждёт фронт.
    """

    round_title_font_size: Optional[int] = None
    round_title_color: Optional[str] = None

    question_font_size: Optional[int] = None
    question_color: Optional[str] = None

    option_font_size: Optional[int] = None
    option_color: Optional[str] = None

    # Предустановленная текстура: "none" | "paper" | "noise" | "custom". Если "custom",
    # то используйте custom_texture_url, чтобы указать путь к изображению.
    round_texture: Optional[RoundTexture] = None

    # URL загруженной пользователем текстуры. Используется, если round_texture == "custom".
    custom_texture_url: Optional[str] = None


# ---------------------------
#   Краткая и детальная инфа о квизе
# ---------------------------


class QuizShortSchema(BaseModel):
    """
    Краткая информация о квизе (для списка).
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str] = None
    questions_count: int

    # Настройки оформления, если заданы
    style: Optional[QuizStyleSettings] = None


class QuizDetailSchema(QuizShortSchema):
    """
    Детальная информация о квизе, с вопросами.
    """

    questions: List[QuestionSchema]


class QuizCreateSchema(BaseModel):
    """
    Схема для создания нового квиза через REST (на будущее).
    Сейчас не используется напрямую.
    """

    name: str
    description: Optional[str] = None


# ---------------------------
#   DTO для апсерта из админки
# ---------------------------


class QuizOptionUpsertSchema(BaseModel):
    id: Optional[int] = None
    text: str
    is_correct: bool = False


class QuizQuestionUpsertSchema(BaseModel):
    id: Optional[int] = None
    index: int

    # Тур / раунд
    round_index: int = 1
    round_name: Optional[str] = None
    round_color: Optional[str] = None

    text: str
    question_type: str  # "choice" | "text"
    time_limit_sec: Optional[int] = None

    # Фронт сюда будет класть URL картинки (`/static/...`), бэк парсит в image_path
    image_url: Optional[str] = None

    # URL звука для вопроса (файл должен быть загружен через /admin/upload, возвращается как /static/uploads/audio/...)
    audio_url: Optional[str] = None

    options: List[QuizOptionUpsertSchema] = Field(default_factory=list)
    points: int = 1
    correct_answer_pattern: Optional[str] = None

    is_hidden: bool = False


class QuizUpsertSchema(BaseModel):
    """
    DTO для создания/обновления квиза из админки.
    Сюда фронт будет кидать ещё и style.
    """

    name: str
    description: Optional[str] = None
    questions: List[QuizQuestionUpsertSchema]

    # Новый блок — настройки оформления
    style: Optional[QuizStyleSettings] = None
