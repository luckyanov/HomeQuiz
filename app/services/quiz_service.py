from __future__ import annotations

from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.session import GameSession
from app.models.quiz import Quiz, Question, ChoiceOption
from app.schemas.quiz import (
    QuizShortSchema,
    QuizDetailSchema,
    QuizUpsertSchema,
    QuizQuestionUpsertSchema,
    QuestionSchema,
    QuestionOptionSchema,
    QuizStyleSettings,
)


class QuizService:
    """
    Сервис для работы с квизами:
    - список квизов;
    - детальный квиз;
    - апсерт (создание/обновление) квиза;
    - вспомогательные методы для вопросов.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    #  STYLE helpers
    # ------------------------------------------------------------------

    def _build_style_from_quiz(self, quiz: Quiz) -> Optional[QuizStyleSettings]:
        """
        Собираем QuizStyleSettings из полей модели Quiz.
        Если все поля пусты — возвращаем None.
        """
        if (
            quiz.round_title_font_size is None
            and quiz.round_title_color is None
            and quiz.question_font_size is None
            and quiz.question_color is None
            and quiz.option_font_size is None
            and quiz.option_color is None
            and quiz.round_texture is None
        ):
            return None

        return QuizStyleSettings(
            round_title_font_size=quiz.round_title_font_size,
            round_title_color=quiz.round_title_color,
            question_font_size=quiz.question_font_size,
            question_color=quiz.question_color,
            option_font_size=quiz.option_font_size,
            option_color=quiz.option_color,
            round_texture=quiz.round_texture,
        )

    def _apply_style_to_quiz(self, quiz: Quiz, style: Optional[QuizStyleSettings]) -> None:
        """
        Применяет стиль из DTO к ORM-модели Quiz.
        Если style=None — сбрасываем оформление.
        """
        if style is None:
            quiz.round_title_font_size = None
            quiz.round_title_color = None
            quiz.question_font_size = None
            quiz.question_color = None
            quiz.option_font_size = None
            quiz.option_color = None
            quiz.round_texture = None
            return

        quiz.round_title_font_size = style.round_title_font_size
        quiz.round_title_color = style.round_title_color

        quiz.question_font_size = style.question_font_size
        quiz.question_color = style.question_color

        quiz.option_font_size = style.option_font_size
        quiz.option_color = style.option_color

        quiz.round_texture = style.round_texture

    # ------------------------------------------------------------------
    #  LIST QUIZZES
    # ------------------------------------------------------------------

    def list_quizzes(self) -> List[QuizShortSchema]:
        """
        Список квизов с количеством вопросов и style.
        """
        # Подзапрос с количеством вопросов
        subq = (
            self.db.query(
                Question.quiz_id.label("quiz_id"),
                func.count(Question.id).label("questions_count"),
            )
            .group_by(Question.quiz_id)
            .subquery()
        )

        rows = (
            self.db.query(Quiz, subq.c.questions_count)
            .outerjoin(subq, Quiz.id == subq.c.quiz_id)
            .order_by(Quiz.id.asc())
            .all()
        )

        result: List[QuizShortSchema] = []

        for quiz, q_count in rows:
            style = self._build_style_from_quiz(quiz)

            result.append(
                QuizShortSchema(
                    id=quiz.id,
                    name=quiz.name,
                    description=quiz.description,
                    questions_count=q_count or 0,
                    style=style,
                )
            )

        return result

    # ------------------------------------------------------------------
    #  QUIZ DETAILS
    # ------------------------------------------------------------------

    def get_quiz_details(self, quiz_id: int, include_correct: bool = False) -> QuizDetailSchema:
        """
        Детальный квиз с вопросами и вариантами.
        include_correct = True — для редактора (показываем is_correct).
        """
        quiz: Optional[Quiz] = (
            self.db.query(Quiz)
            .options(
                selectinload(Quiz.questions)
                .selectinload(Question.options)
            )
            .filter(Quiz.id == quiz_id)
            .one_or_none()
        )

        if quiz is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Quiz not found",
            )

        style = self._build_style_from_quiz(quiz)

        questions: List[QuestionSchema] = []

        questions_orm: List[Question] = sorted(
            quiz.questions,
            key=lambda q: (q.round_index, q.index),
        )

        for q in questions_orm:
            # image_url
            if q.image_path:
                if q.image_path.startswith("/"):
                    image_url = q.image_path
                else:
                    image_url = f"/static/{q.image_path.lstrip('/')}"
            else:
                image_url = None

            # audio_url
            if getattr(q, "audio_path", None):
                a_path = q.audio_path
                if a_path.startswith("/"):
                    audio_url = a_path
                else:
                    audio_url = f"/static/{a_path.lstrip('/') }"
            else:
                audio_url = None

            # options
            options_schema: Optional[List[QuestionOptionSchema]] = None
            if q.options:
                opts_sorted: List[ChoiceOption] = sorted(q.options, key=lambda o: o.id)
                options_schema = []
                for opt in opts_sorted:
                    options_schema.append(
                        QuestionOptionSchema(
                            id=opt.id,
                            text=opt.label,  # label в модели → text во внешней схеме
                            is_correct=opt.is_correct if include_correct else None,
                        )
                    )

            questions.append(
                QuestionSchema(
                    id=q.id,
                    index=q.index,
                    round_index=q.round_index,
                    round_name=q.round_name,
                    round_color=q.round_color,
                    text=q.text,
                    image_url=image_url,
                    audio_url=audio_url,
                    question_type=q.question_type,
                    time_limit_sec=q.time_limit_sec,
                    points=q.points,
                    correct_answer_pattern=q.correct_answer_pattern if include_correct else None,
                    is_hidden=q.is_hidden,
                    options=options_schema,
                )
            )

        return QuizDetailSchema(
            id=quiz.id,
            name=quiz.name,
            description=quiz.description,
            questions_count=len(questions),
            questions=questions,
            style=style,
        )

    # ------------------------------------------------------------------
    #  UPSERT QUIZ (CREATE / UPDATE)
    # ------------------------------------------------------------------

    def upsert_quiz(self, quiz_id: Optional[int], payload: QuizUpsertSchema) -> QuizDetailSchema:
        """
        Создаёт новый или обновляет существующий квиз.
        Полностью синхронизирует вопросы и варианты.
        """
        # CREATE
        if quiz_id is None:
            quiz = Quiz(
                name=payload.name,
                description=payload.description,
            )
            self.db.add(quiz)
            self.db.flush()  # нужен quiz.id
        else:
            # UPDATE
            quiz: Optional[Quiz] = (
                self.db.query(Quiz)
                .options(
                    selectinload(Quiz.questions)
                    .selectinload(Question.options)
                )
                .filter(Quiz.id == quiz_id)
                .one_or_none()
            )
            if quiz is None:
                raise HTTPException(status_code=404, detail="Quiz not found")

            quiz.name = payload.name
            quiz.description = payload.description

        # применяем style
        self._apply_style_to_quiz(quiz, payload.style)

        # ---- синхронизация вопросов ----
        existing_questions: dict[int, Question] = {q.id: q for q in quiz.questions}
        seen_ids: set[int] = set()

        for q_data in payload.questions:
            if q_data.id is not None and q_data.id in existing_questions:
                question = existing_questions[q_data.id]
            else:
                question = Question(quiz_id=quiz.id)
                self.db.add(question)

            if q_data.id is not None:
                seen_ids.add(q_data.id)

            self._apply_question_payload(question, q_data)

        # удаляем вопросы, которых нет в payload (только при update)
        if quiz_id is not None:
            for q_id, q in list(existing_questions.items()):
                if q_id not in seen_ids:
                    self.db.delete(q)

        self.db.commit()

        return self.get_quiz_details(quiz.id, include_correct=True)

    # ------------------------------------------------------------------
    #  DELETE QUIZ
    # ------------------------------------------------------------------
    def delete_quiz(self, quiz_id: int) -> None:
        """
        Удаляет квиз и все связанные вопросы/варианты.
        Выбрасывает HTTP 404, если квиз не найден.
        """
        quiz: Optional[Quiz] = (
            self.db.query(Quiz).filter(Quiz.id == quiz_id).one_or_none()
        )
        if quiz is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Quiz not found",
            )
        if self.db.query(GameSession.id).filter_by(quiz_id=quiz_id).first():
            raise HTTPException(409, "Нельзя удалить квиз с игровыми сессиями")
        # при каскадном удалении вопросы и опции удалятся автоматически
        self.db.delete(quiz)
        self.db.commit()

    # ------------------------------------------------------------------
    #  APPLY QUESTION PAYLOAD
    # ------------------------------------------------------------------

    def _apply_question_payload(self, question: Question, data: QuizQuestionUpsertSchema) -> None:
        """
        Обновляет/заполняет ORM-модель Question и её options из DTO.
        """
        question.index = data.index
        question.round_index = data.round_index
        question.round_name = data.round_name
        question.round_color = data.round_color

        question.text = data.text
        question.question_type = data.question_type
        question.time_limit_sec = data.time_limit_sec
        question.points = data.points
        question.correct_answer_pattern = data.correct_answer_pattern
        question.is_hidden = data.is_hidden

        # image_url -> image_path
        if data.image_url:
            url = data.image_url.strip()
            if url.startswith("/static/"):
                question.image_path = url[len("/static/") :]
            else:
                question.image_path = url.lstrip("/")
        else:
            question.image_path = None

        # audio_url -> audio_path
        # Если фронт передаёт путь к аудиофайлу в формате "/static/uploads/audio/...", то сохраняем относительный путь
        if hasattr(data, "audio_url") and data.audio_url:
            aurl = data.audio_url.strip()
            if aurl.startswith("/static/"):
                question.audio_path = aurl[len("/static/") :]
            else:
                question.audio_path = aurl.lstrip("/")
        else:
            question.audio_path = None

               # ---- варианты ----
        # Если вопрос только что создан, у него ещё нет id, а choice_options.question_id
        # имеет ограничение NOT NULL. Делаем flush, чтобы получить question.id.
        if question.id is None:
            self.db.flush()

        existing_opts: dict[int, ChoiceOption] = {
            opt.id: opt for opt in question.options if opt.id is not None
        }
        seen_opt_ids: set[int] = set()

        for opt_data in data.options:
            if opt_data.id is not None and opt_data.id in existing_opts:
                opt = existing_opts[opt_data.id]
            else:
                opt = ChoiceOption(question_id=question.id)
                self.db.add(opt)

            if opt_data.id is not None:
                seen_opt_ids.add(opt_data.id)

            opt.label = opt_data.text
            opt.is_correct = opt_data.is_correct

        # удаляем варианты, которых больше нет в payload
        for opt_id, opt in list(existing_opts.items()):
            if opt_id not in seen_opt_ids:
                self.db.delete(opt)

    # ------------------------------------------------------------------
    #  HELPERS: GET QUESTION
    # ------------------------------------------------------------------

    def get_question_by_index(self, quiz_id: int, index: int) -> Optional[Question]:
        """
        Получить вопрос по номеру (index) внутри квиза.
        """
        stmt = (
            select(Question)
            .where(
                Question.quiz_id == quiz_id,
                Question.index == index,
            )
            .options(selectinload(Question.options))
        )
        result = self.db.execute(stmt)
        question: Optional[Question] = result.scalars().first()
        return question

    def get_question_by_id(self, question_id: int) -> Optional[Question]:
        """
        Получить вопрос по id.
        """
        stmt = (
            select(Question)
            .where(Question.id == question_id)
            .options(selectinload(Question.options))
        )
        result = self.db.execute(stmt)
        question: Optional[Question] = result.scalars().first()
        return question
