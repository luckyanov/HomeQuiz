from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Dict, Optional

from sqlalchemy.orm import Session

from app.game.session_state import (
    GameSessionState,
    QuestionState,
    PlayerState,
    AnswerState,
    QuestionResult,
    PlayerResult,
    RoundResult,
    RoundPlayerResult,
)
from app.services import QuizService, SessionService, AnswerService
from app.schemas import AnswerInSchema


class GameEngine:
    """
    Игровой движок квиза.

    Отвечает за:
    - поддержку in-memory состояния игровых сессий (игра, текущий тур, вопрос, ответы);
    - синхронизацию этого состояния с БД через сервисы;
    - старт/завершение туров и вопросов;
    - приём ответов и пересчёт очков;
    - подготовку кратких snapshot'ов для реконнекта клиентов.
    """

    def __init__(self) -> None:
        # session_id -> GameSessionState
        self._sessions: Dict[int, GameSessionState] = {}
        self._lock = asyncio.Lock()

    # ---------- Вспомогательные методы ----------

    async def _get_or_create_session_state(
        self,
        db: Session,
        session_id: int,
    ) -> Optional[GameSessionState]:
        """
        Найти in-memory состояние сессии или создать его,
        подтянув данные из БД (GameSession + SessionPlayer).
        """
        async with self._lock:
            if session_id in self._sessions:
                return self._sessions[session_id]

        session_service = SessionService(db)
        session = session_service.get_session(session_id, with_players=True)
        if not session:
            return None

        state = GameSessionState(
            session_id=session.id,
            quiz_id=session.quiz_id,
            status=session.status,
            current_round_index=session.current_round_index,
            current_question_index=session.current_question_index,
        )

        # загрузим игроков
        for sp in session.session_players:
            ps = PlayerState(
                player_id=sp.player_id,
                display_name=sp.player.display_name,
                score=sp.score,
            )
            state.players[sp.player_id] = ps

        async with self._lock:
            # может, за время загрузки кто-то уже создал состояние
            existing = self._sessions.get(session_id)
            if existing is not None:
                return existing
            self._sessions[session_id] = state
            return state

    # ---------- Управление сессией ----------

    async def start_session(self, db: Session, session_id: int) -> Optional[GameSessionState]:
        """
        Перевести сессию в статус 'running' и обновить in-memory состояние.
        """
        session_service = SessionService(db)
        db_session = session_service.start_session(session_id)
        if not db_session:
            return None

        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None

        async with self._lock:
            state.status = db_session.status
        return state

    async def finish_session(self, db: Session, session_id: int) -> Optional[GameSessionState]:
        """
        Перевести сессию в статус 'finished' и обновить in-memory состояние.
        """
        session_service = SessionService(db)
        db_session = session_service.finish_session(session_id)
        if not db_session:
            return None

        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None

        async with self._lock:
            state.status = db_session.status
        return state

    # ------------------------------------------------------------------
    # Пауза и возобновление
    # ------------------------------------------------------------------

    async def pause_session(self, db: Session, session_id: int) -> Optional[GameSessionState]:
        """
        Перевести сессию в статус 'paused' и обновить in-memory состояние.

        Пауза не изменяет текущий тур или вопрос.
        """
        session_service = SessionService(db)
        db_session = session_service.pause_session(session_id)
        if not db_session:
            return None
        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None
        async with self._lock:
            state.status = db_session.status
        return state

    async def resume_session(self, db: Session, session_id: int) -> Optional[GameSessionState]:
        """
        Перевести сессию из статуса 'paused' в 'running' и обновить in-memory состояние.
        """
        session_service = SessionService(db)
        db_session = session_service.resume_session(session_id)
        if not db_session:
            return None
        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None
        async with self._lock:
            state.status = db_session.status
        return state


    # ---------- Тур (раунд) ----------

    async def start_round(
        self,
        db: Session,
        session_id: int,
        round_index: int,
    ) -> Optional[GameSessionState]:
        """
        Установить текущий тур в сессии.
        """
        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None

        session_service = SessionService(db)
        db_session = session_service.get_session(session_id)
        if not db_session:
            return None

        db_session.current_round_index = round_index
        db_session.current_question_index = 0
        db.commit()
        db.refresh(db_session)

        async with self._lock:
            state.current_round_index = round_index
            state.current_question_index = 0
            state.current_question = None

        return state

    async def finish_round(
        self,
        db: Session,
        session_id: int,
        round_index: int,
    ) -> Optional[RoundResult]:
        """
        Подвести итоги тура: используется для "промежуточных результатов".
        """
        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None

        quiz_service = QuizService(db)
        quiz = quiz_service.get_quiz_details(quiz_id=state.quiz_id, include_correct=True)
        if quiz is None:
            raise ValueError(f"Quiz {state.quiz_id} not found")

        # имя тура: берём из первого вопроса этого тура, если есть
        round_name = None
        for q in quiz.questions:
            if q.round_index == round_index:
                round_name = q.round_name
                break

        answer_service = AnswerService(db)
        scores = answer_service.get_round_scores(session_id, round_index)

        players: list[RoundPlayerResult] = []
        for row in scores:
            players.append(
                RoundPlayerResult(
                    player_id=row["player_id"],
                    display_name=row["display_name"],
                    round_score=row["round_score"],
                    total_score=row["total_score"],
                    place=row["place"],
                )
            )

        result = RoundResult(
            session_id=session_id,
            round_index=round_index,
            round_name=round_name,
            players=players,
        )

        # Обновим in-memory очки игроков
        async with self._lock:
            for row in scores:
                ps = state.players.get(row["player_id"])
                if ps:
                    ps.score = row["total_score"]

        return result

    # ---------- Вопросы ----------

    async def start_question(
        self,
        db: Session,
        session_id: int,
        question_index: int,
    ) -> Optional[QuestionState]:
        """
        Начать новый вопрос в сессии:
        - обновить current_question_index в БД и in-memory;
        - создать QuestionState с текущим временем.
        """
        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None

        quiz_service = QuizService(db)
        question = quiz_service.get_question_by_index(state.quiz_id, question_index)
        if not question:
            return None

        session_service = SessionService(db)
        db_session = session_service.set_current_question_index(session_id, question_index)
        if not db_session:
            return None

        q_state = QuestionState(
            question_id=question.id,
            started_at=datetime.now(timezone.utc),
        )

        async with self._lock:
            state.current_question_index = question_index
            state.current_question = q_state

        return q_state

    async def finish_current_question(
        self,
        db: Session,
        session_id: int,
    ) -> Optional[QuestionResult]:
        """
        Завершить текущий вопрос:
        - зафиксировать время окончания;
        - собрать ответы и счёт из БД;
        - подготовить агрегированный QuestionResult.
        """
        state = await self._get_or_create_session_state(db, session_id)
        if not state or not state.current_question:
            return None

        async with self._lock:
            if not state.current_question or state.current_question.finished_at is not None:
                return None
            q_state = state.current_question
            question_id = q_state.question_id

        quiz_service = QuizService(db)
        question = quiz_service.get_question_by_id(question_id)
        if not question:
            return None

        answer_service = AnswerService(db)
        answers = answer_service.get_answers_for_question(session_id, question_id)
        session_players = answer_service.get_scores_for_session(session_id)

        # Определяем "правильный ответ" для question_result
        answer_type = question.question_type
        correct_option_id: Optional[int] = None
        correct_text: Optional[str] = None

        if answer_type in ("choice", "single_choice", "multiple_choice"):
            correct = [opt for opt in question.options if opt.is_correct]
            if correct:
                correct_option_id = correct[0].id
                correct_text = ", ".join(opt.label for opt in correct)
        elif answer_type == "text":
            correct_text = question.correct_answer_text or question.correct_answer_pattern

        # Собираем результаты по игрокам
        player_score_by_id = {sp.player_id: sp.score for sp in session_players}
        players_map = {sp.player_id: sp.player.display_name for sp in session_players}

        player_results: list[PlayerResult] = []

        for ans in answers:
            display_name = players_map.get(ans.player_id, f"Player {ans.player_id}")
            is_correct = bool(ans.is_correct)
            points = ans.points_awarded or 0
            total_score = player_score_by_id.get(ans.player_id, 0)
            pr = PlayerResult(
                player_id=ans.player_id,
                display_name=display_name,
                is_correct=is_correct,
                answer_time_ms=ans.answer_time_ms,
                points_awarded=points,
                total_score=total_score,
            )
            player_results.append(pr)

        result = QuestionResult(
            session_id=session_id,
            question_id=question_id,
            answer_type=answer_type,
            correct_option_id=correct_option_id,
            correct_text=correct_text,
            players=player_results,
        )

        # Обновим in-memory state очков игроков
        async with self._lock:
            if state.current_question is not q_state or q_state.finished_at is not None:
                return None
            q_state.finished_at = datetime.now(timezone.utc)
            for sp in session_players:
                ps = state.players.get(sp.player_id)
                if ps:
                    ps.score = sp.score

        return result

    # ---------- Приём ответа игрока ----------


    async def submit_answer(
        self,
        db: Session,
        session_id: int,
        player_id: int,
        answer_in: AnswerInSchema,
    ) -> Optional[AnswerState]:
        """
        Принять ответ от игрока:
        - сохранить его через AnswerService (с подсчётом очков);
        - обновить in-memory состояние.
        """
        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None

        # safety: если кто-то попытался ответить не на текущий вопрос
        async with self._lock:
            current_q = state.current_question

        if (state.status != "running" or not current_q or current_q.finished_at is not None
                or current_q.question_id != answer_in.question_id):
            # Можно вернуть None или бросить исключение — на уровне WS/REST ты решишь,
            # что делать (например, послать ошибку).
            return None

        answer_service = AnswerService(db)
        session_service = SessionService(db)

        answer = answer_service.save_answer(player_id=player_id, answer_in=answer_in)
        if not answer:
            return None

        # обновляем in-memory AnswerState и PlayerState
        a_state = AnswerState(
            player_id=player_id,
            answer_type=answer.answer_type,
            option_id=answer.choice_option_id,
            text=answer.answer_text,
            answer_time_ms=answer.answer_time_ms,
            is_correct=answer.is_correct,
            points_awarded=answer.points_awarded,
        )

        async with self._lock:
            # обновим ответ в текущем вопросе
            if (
                state.current_question
                and state.current_question.question_id == answer.question_id
            ):
                state.current_question.answers[player_id] = a_state

            # обновим очки игрока, если он есть в state.players
            ps = state.players.get(player_id)
            if ps:
                # перезагрузим фактический счёт из БД (чтобы не плодить расхождения)
                session_players = session_service.get_session_players(session_id)
                for sp in session_players:
                    if sp.player_id == player_id:
                        ps.score = sp.score
                        ps.last_answer_time_ms = answer.answer_time_ms
                        break

        return a_state

    # ---------- Snapshot для реконнекта ----------

    async def get_player_state_snapshot(
        self,
        db: Session,
        session_id: int,
        player_id: int,
    ) -> Optional[dict]:
        """
        Вернуть краткую инфу для STATE_UPDATE:
        - статус сессии;
        - текущие round_index / question_index;
        - текущий счёт игрока;
        - ответил ли на текущий вопрос.
        """
        state = await self._get_or_create_session_state(db, session_id)
        if not state:
            return None

        async with self._lock:
            ps = state.players.get(player_id)
            current_q = state.current_question

            has_answered = False
            if current_q and player_id in current_q.answers:
                has_answered = True

            return {
                "session_id": state.session_id,
                "status": state.status,
                "current_round_index": state.current_round_index,
                "current_question_index": state.current_question_index,
                "player_id": player_id,
                "player_score": ps.score if ps else 0,
                "has_answered_current": has_answered,
            }
