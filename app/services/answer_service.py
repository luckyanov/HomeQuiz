from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.orm import Session, joinedload

from app.models import Answer, Question, SessionPlayer, Player
"""ChoiceOption, GameSession,"""
from app.schemas.answer import AnswerInSchema
from app.services.session_service import SessionService
from app.services.quiz_service import QuizService

import re

class AnswerService:
    """
    Сервис для работы с ответами:
    - сохранение;
    - проверка правильности;
    - начисление очков;
    - получение статистики/счёта.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        # Можно использовать сервисы напрямую, чтобы не гонять миллион зависимостей в контроллеры
        self.quiz_service = QuizService(db)
        self.session_service = SessionService(db)

    # --------- Проверка ответа ---------

    def _evaluate_answer(
        self,
        question: Question,
        answer_in: AnswerInSchema,
    ) -> Tuple[bool, int]:
        """
        Проверить, правильный ли ответ, и посчитать количество очков.

        Логика:
          - для choice: по флагу is_correct у опции;
          - для text: через _check_text_answer (regex + fallback на точное сравнение);
          - базовые очки: question.points (если есть) или 10;
          - бонус за скорость: как раньше.
        """
        is_correct = False

        # Вариант-ответ
        if answer_in.answer_type == "choice":
            if answer_in.option_id is None:
                is_correct = False
            else:
                correct_option = None
                for opt in question.options:
                    if opt.id == answer_in.option_id:
                        correct_option = opt
                        break
                is_correct = bool(correct_option and correct_option.is_correct)

        # Текстовый ответ
        elif answer_in.answer_type == "text":
            is_correct = self._check_text_answer(
                question,
                answer_in.text or "",
            )

        # Начисление очков
        if not is_correct:
            return False, 0

        # базовые очки из вопроса (если не задано — 10)
        base_points = getattr(question, "points", None) or 10
        bonus = 0

        if question.time_limit_sec is not None and question.time_limit_sec > 0:
            time_limit_ms = question.time_limit_sec * 1000
            remaining = max(0, time_limit_ms - answer_in.answer_time_ms)
            bonus = int(remaining / 1000)

        points = base_points + bonus
        return True, points



    # --------- Сохранение ответа ---------

    def save_answer(
        self,
        player_id: int,
        answer_in: AnswerInSchema,
    ) -> Optional[Answer]:
        """
        Сохранить ответ, пересчитать очки и обновить счёт игрока в сессии.
        Если сессия/вопрос не найдены — вернёт None.
        """

        # Проверяем, что сессия существует
        session = self.session_service.get_session(answer_in.session_id)
        if not session:
            return None

        # Получаем вопрос
        question = self.quiz_service.get_question_by_id(answer_in.question_id)
        if not question:
            return None

        is_correct, points = self._evaluate_answer(question, answer_in)

        # Для choice найдём ссылку на опцию
        choice_option_id = answer_in.option_id if answer_in.answer_type == "choice" else None

        # Создаём запись ответа
        answer = Answer(
            session_id=answer_in.session_id,
            player_id=player_id,
            question_id=answer_in.question_id,
            answer_type=answer_in.answer_type,
            choice_option_id=choice_option_id,
            answer_text=answer_in.text,
            answer_time_ms=answer_in.answer_time_ms,
            is_correct=is_correct,
            points_awarded=points,
        )
        self.db.add(answer)

        # Обновляем счёт игрока в сессии
        if points > 0:
            self.session_service.update_player_score(
                session_id=answer_in.session_id,
                player_id=player_id,
                delta=points,
            )

        self.db.commit()
        self.db.refresh(answer)
        return answer

    # --------- Получение ответов и статистики ---------

    def get_answers_for_question(
        self,
        session_id: int,
        question_id: int,
    ) -> List[Answer]:
        """
        Все ответы на один вопрос в конкретной сессии.
        """
        stmt = (
            select(Answer)
            .where(
                Answer.session_id == session_id,
                Answer.question_id == question_id,
            )
            .options(
                joinedload(Answer.player),
                joinedload(Answer.choice_option),
            )
            .order_by(Answer.created_at)
        )
        result = self.db.execute(stmt)
        return list(result.scalars().all())

    def get_scores_for_session(self, session_id: int) -> List[SessionPlayer]:
        """
        Итоговый счёт игроков в сессии.
        """
        return self.session_service.get_session_players(session_id)

    def get_player_answer_for_question(
        self,
        session_id: int,
        question_id: int,
        player_id: int,
    ) -> Optional[Answer]:
        """
        Получить ответ конкретного игрока на конкретный вопрос.
        (на случай, если запрещать менять ответ).
        """
        stmt = select(Answer).where(
            Answer.session_id == session_id,
            Answer.question_id == question_id,
            Answer.player_id == player_id,
        )
        result = self.db.execute(stmt)
        return result.scalars().first()

    # --------- Очки по туру ---------

    def get_round_scores(
        self,
        session_id: int,
        round_index: int,
    ) -> List[dict]:
        """
        Подсчитать очки по конкретному туру:
        - round_score: сумма очков за вопросы этого тура;
        - total_score: общий счёт игрока по сессии.
        Возвращает список словарей:
        {
          "player_id": ...,
          "display_name": ...,
          "round_score": ...,
          "total_score": ...
        }
        """
        # Берём всех игроков сессии
        session_players = self.session_service.get_session_players(session_id)
        if not session_players:
            return []

        # Считаем очки за тур через JOIN Answer -> Question
        stmt = (
            select(
                Answer.player_id,
                func.coalesce(func.sum(Answer.points_awarded), 0).label("round_score"),
            )
            .join(Question, Question.id == Answer.question_id)
            .where(
                Answer.session_id == session_id,
                Question.round_index == round_index,
            )
            .group_by(Answer.player_id)
        )
        result = self.db.execute(stmt)
        round_scores = {row.player_id: int(row.round_score or 0) for row in result.all()}

        out: List[dict] = []
        for sp in session_players:
            player: Player = sp.player
            rs = round_scores.get(sp.player_id, 0)
            out.append(
                {
                    "player_id": sp.player_id,
                    "display_name": player.display_name,
                    "round_score": rs,
                    "total_score": sp.score,
                }
            )

        # сортируем по очкам тура, потом по общему счёту
        out.sort(key=lambda x: (-x["round_score"], -x["total_score"]))
        # добавляем номера мест
        place = 1
        for item in out:
            item["place"] = place
            place += 1

        return out

    def _check_text_answer(self, question: Question, answer_text: str) -> bool:
        """
        Проверка текстового ответа:
        1) если есть корректный regex (correct_answer_pattern) — используем его;
        2) иначе, если есть correct_answer_text — сравниваем точно, но в lower/strip;
        3) иначе считаем ответ неправильным.
        """
        user_text = (answer_text or "").strip().lower()

        # 1. Пытаемся использовать regex, если задан
        pattern = getattr(question, "correct_answer_pattern", None)
        if pattern:
            try:
                regex = re.compile(pattern, flags=re.IGNORECASE)
                if regex.search(answer_text or ""):
                    return True
            except re.error:
                # битый паттерн — молча падаем к точному сравнению
                pass

        # 2. Точное сравнение по correct_answer_text (lower/strip)
        correct_text = getattr(question, "correct_answer_text", None)
        if correct_text:
            return user_text == correct_text.strip().lower()

        # 3. Ничего не задано — считаем неверным
        return False
