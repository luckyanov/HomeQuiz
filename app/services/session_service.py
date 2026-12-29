# app/services/session_service.py
from __future__ import annotations

from typing import List, Optional, Any, Set

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import GameSession, SessionPlayer, Player


class SessionService:
    """
    Сервис для работы с игровыми сессиями (GameSession / SessionPlayer).

    Здесь:
    - создание сессии;
    - получение списка/одной сессии;
    - присоединение игрока к сессии;
    - обновление статуса и текущего вопроса;
    - изменение счёта;
    - подготовка данных для админки (online/offline).
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # ---------- Сессии ----------

    def create_session(self, quiz_id: int) -> GameSession:
        """
        Создать новую игровую сессию для конкретного квиза.
        Статус по умолчанию: 'waiting'.
        """
        session = GameSession(quiz_id=quiz_id)
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def list_sessions(self) -> List[GameSession]:
        """
        Список всех сессий (игр), отсортированных от новых к старым.
        """
        stmt = select(GameSession).order_by(GameSession.created_at.desc())
        return list(self.db.scalars(stmt).all())

    def get_session(
        self,
        session_id: int,
        with_players: bool = False,
    ) -> Optional[GameSession]:
        """
        Получить сессию по id.
        Если with_players = True — подгружаем SessionPlayer + Player.
        """
        if with_players:
            stmt = (
                select(GameSession)
                .options(
                    joinedload(GameSession.session_players)
                    .joinedload(SessionPlayer.player)
                )
                .where(GameSession.id == session_id)
            )
            return self.db.scalars(stmt).first()

        return self.db.get(GameSession, session_id)

    def start_session(self, session_id: int) -> Optional[GameSession]:
        """
        Перевести сессию в статус 'running'.
        """
        session = self.get_session(session_id)
        if not session:
            return None

        session.status = "running"
        self.db.commit()
        self.db.refresh(session)
        return session

    def finish_session(self, session_id: int) -> Optional[GameSession]:
        """
        Перевести сессию в статус 'finished'.
        """
        session = self.get_session(session_id)
        if not session:
            return None

        session.status = "finished"
        self.db.commit()
        self.db.refresh(session)
        return session

    # ------------------------------------------------------------------
    # Пауза и возобновление сессии
    # ------------------------------------------------------------------

    def pause_session(self, session_id: int) -> Optional[GameSession]:
        """
        Перевести сессию в статус 'paused'.

        Эта операция не изменяет текущее положение в туре или вопросе, она
        лишь устанавливает флаг статуса. Если сессия не найдена — возвращает None.
        """
        session = self.get_session(session_id)
        if not session:
            return None
        session.status = "paused"
        self.db.commit()
        self.db.refresh(session)
        return session

    def resume_session(self, session_id: int) -> Optional[GameSession]:
        """
        Возобновить сессию после паузы: установить статус 'running'.

        Если сессия не найдена, возвращает None.
        """
        session = self.get_session(session_id)
        if not session:
            return None
        session.status = "running"
        self.db.commit()
        self.db.refresh(session)
        return session

    def set_current_question_index(
        self,
        session_id: int,
        question_index: int,
    ) -> Optional[GameSession]:
        """
        Обновить текущий индекс вопроса в сессии.
        """
        session = self.get_session(session_id)
        if not session:
            return None

        session.current_question_index = question_index
        self.db.commit()
        self.db.refresh(session)
        return session

    # ---------- Игроки в сессии ----------

    def join_session(
        self,
        session_id: int,
        player_id: int,
        *,
        player_token: Optional[str] = None,
        device_id: Optional[str] = None,
    ) -> SessionPlayer:
        """
        Добавить игрока в сессию (SessionPlayer).

        Если уже есть запись для этого player_id — обновляем токен/active_device_id при необходимости
        и возвращаем существующую запись. В противном случае создаём новую.

        :param player_token: уникальный токен для игрока в рамках сессии
        :param device_id: устройство, с которого игрок подключается
        """
        stmt = select(SessionPlayer).where(
            SessionPlayer.session_id == session_id,
            SessionPlayer.player_id == player_id,
        )
        existing = self.db.scalars(stmt).first()
        if existing:
            # Обновляем токен и активное устройство, если передали
            updated = False
            if player_token and existing.player_token != player_token:
                existing.player_token = player_token
                updated = True
            if device_id and existing.active_device_id != device_id:
                existing.active_device_id = device_id
                updated = True
            if updated:
                self.db.commit()
                self.db.refresh(existing)
            return existing

        # Если токен не передан — генерируем базовый токен (будет перезаписан позже)
        token = player_token or ""
        sp = SessionPlayer(
            session_id=session_id,
            player_id=player_id,
            player_token=token,
            active_device_id=device_id,
        )
        self.db.add(sp)
        self.db.commit()
        self.db.refresh(sp)
        return sp

    def get_session_player_by_token(self, session_id: int, player_token: str) -> Optional[SessionPlayer]:
        """
        Найти SessionPlayer по токену. Токен уникален в рамках сессии.
        """
        stmt = select(SessionPlayer).where(
            SessionPlayer.session_id == session_id,
            SessionPlayer.player_token == player_token,
        )
        return self.db.scalars(stmt).first()

    def get_session_player_by_device(self, session_id: int, device_id: str) -> Optional[SessionPlayer]:
        """
        Найти SessionPlayer по активному устройству. Может вернуть None.
        """
        stmt = select(SessionPlayer).where(
            SessionPlayer.session_id == session_id,
            SessionPlayer.active_device_id == device_id,
        )
        return self.db.scalars(stmt).first()

    def get_session_players(self, session_id: int) -> List[SessionPlayer]:
        """
        Все игроки в сессии с подгруженными Player.
        """
        stmt = (
            select(SessionPlayer)
            .options(joinedload(SessionPlayer.player))
            .where(SessionPlayer.session_id == session_id)
            .order_by(SessionPlayer.joined_at)
        )
        return list(self.db.scalars(stmt).all())


    # Для админки: возможность удалить клиента из игры
    def remove_player_from_session(self, session_id: int, player_id: int) -> None:
        sp = (
            self.db.query(SessionPlayer)
            .filter_by(session_id=session_id, player_id=player_id)
            .first()
        )
        if sp:
            self.db.delete(sp)
            self.db.commit()

    def update_player_score(
        self,
        session_id: int,
        player_id: int,
        delta: int,
    ) -> Optional[SessionPlayer]:
        """
        Изменить счёт игрока в сессии на delta (может быть отрицательной).
        """
        stmt = select(SessionPlayer).where(
            SessionPlayer.session_id == session_id,
            SessionPlayer.player_id == player_id,
        )
        sp = self.db.scalars(stmt).first()
        if not sp:
            return None

        sp.score += delta
        self.db.commit()
        self.db.refresh(sp)
        return sp

    # ---------- Для админки: online/offline ----------

    def get_session_clients_status(
        self,
        session_id: int,
        online_player_ids: Set[int],
    ) -> list[dict[str, Any]]:
        """
        Подготовить данные для списка клиентов в админке:
        [
          {
            "player_id": ...,
            "display_name": ...,
            "score": ...,
            "is_online": True/False,
          },
          ...
        ]
        """
        session_players = self.get_session_players(session_id)
        result: list[dict[str, Any]] = []

        for sp in session_players:
            player: Player = sp.player
            result.append(
                {
                    "player_id": sp.player_id,
                    "display_name": player.display_name,
                    "avatar_url": player.avatar_url,
                    "color": player.color,
                    "score": sp.score,
                    "is_online": sp.player_id in online_player_ids,
                }
            )

        return result
