from __future__ import annotations

import asyncio
from typing import Dict, Set, Optional, Any

from fastapi import WebSocket
from pydantic import BaseModel, ConfigDict

from .message_types import WSBaseMessage


class ConnectionInfo(BaseModel):
    """
    Метаданные о подключении.

    Храним:
    - websocket (чисто для отладки/диагностики);
    - player_id, session_id;
    - role: "player" | "host" | "presentation" (см. WSHello).
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    websocket: WebSocket
    player_id: Optional[int] = None
    session_id: Optional[int] = None
    role: str = "player"


class ConnectionManager:
    """
    Менеджер WebSocket-подключений.

    Отвечает за:
    - регистрацию/отписку клиентов;
    - отправку сообщений конкретному игроку;
    - рассылку по сессии;
    - broadcast всем.
    """

    def __init__(self) -> None:
        # player_id -> WebSocket
        self._connections_by_player: Dict[int, WebSocket] = {}

        # session_id -> set(player_id)
        self._players_by_session: Dict[int, Set[int]] = {}

        # WebSocket -> ConnectionInfo
        self._info_by_ws: Dict[WebSocket, ConnectionInfo] = {}

        # Простейшая блокировка для конкурентных операций
        self._lock = asyncio.Lock()

    # ---------- Регистрация / снятие подключения ----------

    async def register(
        self,
        websocket: WebSocket,
        player_id: Optional[int],
        session_id: Optional[int],
        role: str = "player",
    ) -> None:
        """
        Регистрируем подключение: сохранить WebSocket и метаданные.
        """
        async with self._lock:
            if player_id is not None:
                self._connections_by_player[player_id] = websocket
            self._info_by_ws[websocket] = ConnectionInfo(
                websocket=websocket,
                player_id=player_id,
                session_id=session_id,
                role=role,
            )
            if session_id is not None and player_id is not None:
                players = self._players_by_session.setdefault(session_id, set())
                players.add(player_id)

    async def unregister(self, websocket: WebSocket) -> None:
        """
        Убираем подключение из всех структур.
        """
        async with self._lock:
            info = self._info_by_ws.pop(websocket, None)
            if info is None:
                return

            player_id = info.player_id
            session_id = info.session_id

            if player_id is not None:
                if self._connections_by_player.get(player_id) is websocket:
                    self._connections_by_player.pop(player_id, None)

            if session_id is not None and player_id is not None:
                players = self._players_by_session.get(session_id)
                if players and not any(info.player_id == player_id and info.session_id == session_id for info in self._info_by_ws.values()):
                    players.discard(player_id)
                    if not players:
                        # если в сессии не осталось игроков — можно удалить запись
                        self._players_by_session.pop(session_id, None)

    # ---------- Получение информации ----------

    async def get_connection_info(self, websocket: WebSocket) -> Optional[ConnectionInfo]:
        async with self._lock:
            return self._info_by_ws.get(websocket)

    async def get_session_players(self, session_id: int) -> Set[int]:
        """
        Множество player_id, которые когда-либо присоединились к сессии
        (и ещё не были "выброшены" unregister).
        """
        async with self._lock:
            return set(self._players_by_session.get(session_id, set()))

    async def get_online_player_ids(self) -> set[int]:
        """
        Вернуть множество player_id, которые сейчас онлайн (есть активные WS-подключения).
        """
        async with self._lock:
            return set(self._connections_by_player.keys())

    async def get_online_player_ids_for_session(self, session_id: int) -> set[int]:
        """
        Вернуть множество player_id, которые сейчас онлайн именно в этой сессии.
        """
        async with self._lock:
            return set(self._players_by_session.get(session_id, set()))

    # ---------- Отправка сообщений ----------

    async def send_to_player(self, player_id: int, message: WSBaseMessage | dict) -> None:
        """
        Отправить сообщение конкретному игроку.
        """
        async with self._lock:
            ws = self._connections_by_player.get(player_id)

        if ws is None:
            return

        data = self._encode_message(message)
        try:
            await ws.send_json(data)
        except RuntimeError:
            # Соединение могло отвалиться; можно добавить логирование
            pass

    async def broadcast_to_session(
        self,
        session_id: int,
        message: WSBaseMessage | dict,
    ) -> None:
        """
        Рассылка сообщения всем игрокам в сессии.
        """
        async with self._lock:
            sockets = [ws for ws, info in self._info_by_ws.items() if info.session_id == session_id]

        if not sockets:
            return

        data = self._encode_message(message)
        send_tasks = []
        for ws in sockets:
            if ws is None:
                continue
            send_tasks.append(ws.send_json(data))

        # параллельная отправка
        await asyncio.gather(*send_tasks, return_exceptions=True)

    async def broadcast_to_all(self, message: WSBaseMessage | dict) -> None:
        """
        Глобальная рассылка всем подключенным.
        """
        async with self._lock:
            sockets = list(self._info_by_ws.keys())

        if not sockets:
            return

        data = self._encode_message(message)
        send_tasks = [ws.send_json(data) for ws in sockets]
        await asyncio.gather(*send_tasks, return_exceptions=True)

    # ---------- Внутренние утилиты ----------

    @staticmethod
    def _encode_message(message: WSBaseMessage | dict) -> Any:
        """
        Привести сообщение к JSON-совместимому dict, чтобы ws.send_json смог его отправить.
        """
        if isinstance(message, BaseModel):
            return message.model_dump(mode="json")
        return message
