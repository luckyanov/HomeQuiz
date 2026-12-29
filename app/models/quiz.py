from __future__ import annotations

from typing import List, Optional

from sqlalchemy import Column, Integer, String, Text, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Quiz(Base):
    __tablename__ = "quizzes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # --- Настройки оформления (style) ---
    # Размер шрифта заголовка тура
    round_title_font_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # Цвет заголовка тура (HEX, например "#e5e7eb")
    round_title_color: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # Размер/цвет текста вопроса
    question_font_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    question_color: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # Размер/цвет вариантов ответа
    option_font_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    option_color: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # Текстура фона тура: "none" | "paper" | "noise"
    round_texture: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # Вопросы внутри квиза
    questions: Mapped[List["Question"]] = relationship(
        "Question",
        back_populates="quiz",
        cascade="all, delete-orphan",
        order_by="Question.round_index, Question.index",
    )

    def __repr__(self) -> str:  # чисто для удобной отладки
        return f"<Quiz id={self.id} name={self.name!r}>"


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    quiz_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("quizzes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Порядковый номер вопроса в квизе
    index: Mapped[int] = mapped_column(Integer, nullable=False)

    # Номер тура (раунда) внутри квиза
    round_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    # Имя тура (опционально, можно задавать, чтобы красиво выводить)
    round_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Цвет тура (для UI)
    round_color: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    # Скрытый вопрос: не показывается в игре и статистике
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    text: Mapped[str] = mapped_column(Text, nullable=False)
    image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    # Путь к звуковому файлу (если есть). Храним аналогично image_path, только для аудио (mp3/ogg/wav).
    audio_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    # "choice" / "text" (расширить при необходимости)
    question_type: Mapped[str] = mapped_column(String(32), nullable=False, default="choice")

    # Лимит времени на вопрос (опционально)
    time_limit_sec: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Для текстовых вопросов можно хранить образец правильного ответа
    correct_answer_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    points = Column(Integer, nullable=False, default=1)

    # Регулярное выражение для проверки ответа
    correct_answer_pattern = Column(String, nullable=True)

    quiz: Mapped["Quiz"] = relationship("Quiz", back_populates="questions")

    options: Mapped[List["ChoiceOption"]] = relationship(
        "ChoiceOption",
        back_populates="question",
        cascade="all, delete-orphan",
        order_by="ChoiceOption.id",
    )

    def __repr__(self) -> str:
        return (
            f"<Question id={self.id} quiz_id={self.quiz_id} "
            f"round={self.round_index} index={self.index}>"
        )


class ChoiceOption(Base):
    __tablename__ = "choice_options"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    question_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Текст, который увидит игрок
    label: Mapped[str] = mapped_column(String(255), nullable=False)

    # Внутреннее значение (если захочешь использовать отдельно)
    value: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    is_correct: Mapped[bool] = mapped_column(nullable=False, default=False)

    question: Mapped["Question"] = relationship("Question", back_populates="options")

    def __repr__(self) -> str:
        return f"<ChoiceOption id={self.id} q={self.question_id} label={self.label!r}>"
