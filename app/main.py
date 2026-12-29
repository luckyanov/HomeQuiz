from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional
from sqlalchemy.exc import OperationalError

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from app.api import register_routers
from app.config import get_settings
from app.db import Base, engine, SessionLocal
from app.runtime import manager, game_engine
#from app.game import GameEngine
from app.schemas import AnswerInSchema
from app.services import PlayerService, SessionService, QuizService, AnswerService
from app.ws import (
    WSMessageType,
    WSRole,

    WSHelloMessage,
    WSWelcomeMessage,
    WSWelcomePayload,

    WSQuestionMessage,
    WSQuestionPayload,
    WSQuestionOption,

    WSAnswerMessage,

    WSStateUpdateMessage,
    WSStateUpdatePayload,

    WSErrorPayload,
    WSErrorMessage,

    WSPlayerUpdateMessage,
    WSPlayerUpdatePayload,
    WSPlayerUpdateAckMessage,
    WSPlayerUpdateAckPayload,

    WSPingMessage,
    WSPongPayload,
    WSPongMessage,

    WSAnswerProgressMessage,

    WSAnswerAckMessage,
    WSAnswerAckPayload,
)


settings = get_settings()

# Глобальные объекты, которыми будем пользоваться из WS/игровой логики грузятся из runtime
# manager = ConnectionManager()
# game_engine = GameEngine()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Жизненный цикл приложения.

    Здесь выполняем действия при старте/остановке приложения:
    - инициализация БД;
    - (позже) поднятие кешей, фоновых задач и т.п.
    """
    # --- startup ---
    Base.metadata.create_all(bind=engine)

    # Если захочешь — сюда можно будет добавить pre-load квизов в память.
    yield

    # --- shutdown ---
    # Здесь можно останавливать фоновые задачи, если появятся.
    pass


app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
)

# Подключаем REST-роутеры (health, quizzes, sessions, players)
register_routers(app)

# ---------- CORS ----------

@app.middleware("http")
async def db_error_middleware(request: Request, call_next):
    try:
        response = await call_next(request)
        return response
    except OperationalError as exc:
        # здесь можно залогировать детальнее в файл/консоль
        # logger.exception("Database error", exc_info=exc)

        # Клиенту отдаём аккуратную, но не слишком подробную ошибку
        return JSONResponse(
            status_code=500,
            content={
                "error": "database_unavailable",
                "message": "Сервер не может подключиться к базе данных. "
                           "Попробуйте позже или свяжитесь с ведущим.",
            },
        )

app.add_middleware(

    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=settings.cors_allow_methods,
    allow_headers=settings.cors_allow_headers,
)

def _build_image_url(image_path: Optional[str]) -> Optional[str]:
    if not image_path:
        return None
    return f"/static/{image_path.lstrip('/')}"

# ---------- Static files (картинки для вопросов и т.п.) ----------

static_path = Path(settings.static_dir)
static_path.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")


# ---------- WebSocket-эндпоинт ----------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    Основной WS-эндпоинт.

    Протокол:
    1) Клиент первым делом отправляет HELLO:
       {
         "type": "hello",
         "payload": {
           "player_name": "Вася",
           "role": "player",
           "session_code": "1"  // ID сессии как строка
         }
       }

    2) Сервер:
       - создаёт/находит Player;
       - присоединяет его к сессии;
       - регистрирует подключение в ConnectionManager;
       - отвечает WELCOME.

    3) Далее:
       - при type="answer" сохраняет ответ через GameEngine.
    """
    origin = websocket.headers.get("origin")
    if origin and "*" not in settings.cors_origins and origin not in settings.cors_origins:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    raw_id = websocket.query_params.get("session_id")
    try:
        requested_session_id = int(raw_id) if raw_id is not None else None
    except ValueError:
        await websocket.close(code=1008)
        return

    db = SessionLocal()

    try:
        # 1. Ждём первое сообщение HELLO
        raw = await websocket.receive_json()

        # Небольшая толерантность к клиентам: некоторые (особенно UI/черновики)
        # могут прислать тип в верхнем регистре ("HELLO").
        # Первый пакет критичен: если его не распарсить, мы закрываем сокет.
        # Поэтому нормализуем тип до нижнего регистра.
        try:
            if isinstance(raw, dict) and isinstance(raw.get("type"), str):
                raw["type"] = raw["type"].lower()
        except Exception:
            pass
        try:
            hello_msg = WSHelloMessage.model_validate(raw)
        except Exception:
            err = WSErrorMessage(
                payload=WSErrorPayload(
                    code="invalid_hello",
                    message="First message must be a valid 'hello' message.",
                    details={"received": raw},
                )
            )
            await websocket.send_json(err.model_dump(mode="json"))
            await websocket.close()
            db.close()
            return

        hello = hello_msg.payload

        # ----- Определяем/создаём Player и SessionPlayer -----
        player_service = PlayerService(db)
        session_service = SessionService(db)
        quiz_service = QuizService(db)

        # Проверяем поддерживаемую версию протокола (пока не используется).
        if hello.protocol_version is not None:
            supported_versions = {1}
            if hello.protocol_version not in supported_versions:
                err = WSErrorMessage(
                    payload=WSErrorPayload(
                        code="unsupported_protocol_version",
                        message=f"Unsupported protocol version {hello.protocol_version}",
                        details={"supported": list(supported_versions)},
                    )
                )
                await websocket.send_json(err.model_dump(mode="json"))
                await websocket.close()
                db.close()
                return

        # Для игрока требуем хотя бы device_id или player_token. Для host/presentation — нет.
        if hello.role == WSRole.PLAYER:
            if not hello.device_id and not hello.player_token:
                err = WSErrorMessage(
                    payload=WSErrorPayload(
                        code="invalid_hello",
                        message="Must provide either device_id or player_token.",
                        details={"hello": hello.model_dump(mode="json")},
                    )
                )
                await websocket.send_json(err.model_dump(mode="json"))
                await websocket.close()
                db.close()
                return

        # Определяем сессию (берём самую свежую или создаём новую)
        session = None
        if requested_session_id:
            session = session_service.get_session(requested_session_id)

        if hello.role == WSRole.HOST:
            if not session:
                await websocket.close(code=1008, reason="Session not found")
                return
            # A presentation is a read-only subscriber, never a competing team.
            await manager.register(websocket, None, session.id, "host")
            await websocket.send_json({"type": "state_update", "payload": {
                "session_id": session.id, "quiz_id": session.quiz_id,
                "status": session.status, "current_round_index": session.current_round_index,
                "current_question_index": session.current_question_index,
            }})
            if session.status in ("running", "paused") and session.current_question_index:
                from app.api.routes_admin import _question_ws_payload_from_db
                import time
                question = quiz_service.get_question_by_index(session.quiz_id, session.current_question_index)
                if question:
                    payload = _question_ws_payload_from_db(session, question, int(time.time() * 1000))
                    await websocket.send_json({"type": "question", "payload": payload.model_dump(mode="json")})
            db.close()
            while True:
                await websocket.receive_text()

        if not session and requested_session_id is None:
            sessions = session_service.list_sessions()
            session = sessions[0] if sessions else None
        if not session:
            await websocket.send_json({"type": "error", "payload": {
                "code": "session_not_found", "message": "Сессия не найдена",
            }})
            await websocket.close(code=1008)
            return

        # Try to find existing SessionPlayer by token or device
        sp = None
        player = None
        if hello.player_token:
            sp = session_service.get_session_player_by_token(session.id, hello.player_token)
            if sp:
                player = player_service.get_player(sp.player_id)

        # If not found by token, try by device_id
        if not sp and hello.device_id:
            sp = session_service.get_session_player_by_device(session.id, hello.device_id)
            if sp:
                player = player_service.get_player(sp.player_id)

        # If we still have no SessionPlayer (new team)
        if not sp:
            # Создаём или находим глобального игрока по device_id
            default_name = hello.player_name or "Unnamed Team"
            if hello.device_id:
                player = player_service.get_or_create_by_device(
                    device_id=hello.device_id,
                    display_name=default_name,
                )
            else:
                # device_id отсутствует, создаём игрока без device_id
                player = player_service.create_player(
                    display_name=default_name,
                    device_id=None,
                )
            # Установим цвет и аватар, если прислали
            player_service.update_player_profile(
                player,
                color=hello.color,
                avatar_url=hello.avatar_url,
            )
            # Сгенерируем новый токен для сессии
            import secrets
            new_token = secrets.token_hex(16)
            sp = session_service.join_session(
                session_id=session.id,
                player_id=player.id,
                player_token=new_token,
                device_id=hello.device_id,
            )
        else:
            # Существующий игрок. Обновим профиль, если в hello есть новые поля
            if player is None:
                # safety fallback
                player = player_service.get_player(sp.player_id)
            if hello.color is not None or hello.avatar_url is not None:
                player_service.update_player_profile(
                    player,
                    color=hello.color,
                    avatar_url=hello.avatar_url,
                )
            # Обновляем active_device_id, если прислали device_id и он отличается
            if hello.device_id and hello.device_id != sp.active_device_id:
                # Разрываем старое соединение, если было
                old_ws = None
                try:
                    old_ws = manager._connections_by_player.get(player.id)
                except Exception:
                    old_ws = None
                if old_ws and old_ws != websocket:
                    # Отправим ошибку на старый девайс и закроем его
                    try:
                        await old_ws.send_json(WSErrorMessage(
                            payload=WSErrorPayload(
                                code="replaced",
                                message="This device has been disconnected due to a new connection on another device.",
                            )
                        ).model_dump(mode="json"))
                    except Exception:
                        pass
                    await manager.unregister(old_ws)
                    try:
                        await old_ws.close()
                    except Exception:
                        pass
                # Обновляем active_device_id в БД
                sp.active_device_id = hello.device_id
                session_service.db.add(sp)
                session_service.db.commit()
                session_service.db.refresh(sp)

        # Теперь у нас есть sp и player. Обновим токен, если оно отсутствует
        if not sp.player_token:
            import secrets
            sp.player_token = secrets.token_hex(16)
            session_service.db.add(sp)
            session_service.db.commit()
            session_service.db.refresh(sp)

        # Регистрируем подключение в ConnectionManager
        await manager.register(
            websocket=websocket,
            player_id=player.id,
            session_id=session.id,
            role=hello.role.value,
        )

        # Отправляем WELCOME с токеном
        welcome = WSWelcomeMessage(
            payload=WSWelcomePayload(
                player_id=player.id,
                session_id=session.id,
                player_token=sp.player_token,
                state=session.status,
            )
        )
        await websocket.send_json(welcome.model_dump(mode="json"))

        # Отправляем текущее состояние игрока (для реконнекта)
        snapshot = await game_engine.get_player_state_snapshot(
            db=db,
            session_id=session.id,
            player_id=player.id,
        )
        if snapshot:
            snapshot["player_score"] = sp.score
            state_msg = WSStateUpdateMessage(
                payload=WSStateUpdatePayload(**snapshot)
            )
            await websocket.send_json(state_msg.model_dump(mode="json"))

        # Если игрок уже имеет профиль (display_name/color/avatar) — отправляем его клиенту
        update_payload = WSPlayerUpdatePayload(
            player_name=player.display_name,
            color=player.color,
            avatar_url=player.avatar_url,
        )
        await websocket.send_json(WSPlayerUpdateMessage(payload=update_payload).model_dump(mode="json"))

        # Если игра уже идёт и есть текущий вопрос — отправим вопрос
        if session.status == "running" and session.current_question_index > 0:
            question = quiz_service.get_question_by_index(
                quiz_id=session.quiz_id,
                index=session.current_question_index,
            )
            if question:
                options = [
                    WSQuestionOption(id=o.id, text=o.label) for o in question.options
                ] if question.options else None

                q_msg = WSQuestionMessage(
                    payload=WSQuestionPayload(
                        session_id=session.id,
                        question_id=question.id,
                        number=question.index,
                        points=question.points,
                        text=question.text,
                        image_url=_build_image_url(question.image_path),
                        audio_url=_build_image_url(getattr(question, "audio_path", None)),
                        question_type=question.question_type,
                        time_limit_sec=question.time_limit_sec,
                        options=options,
                        server_ts=None,
                        round_index=question.round_index,
                        round_name=question.round_name,
                    )
                )
                await websocket.send_json(q_msg.model_dump(mode="json"))
        # 2. Основной цикл приёма сообщений
        while True:
            # Release the pooled database connection while waiting for the next message.
            db.rollback()
            raw_msg = await websocket.receive_json()
            if not isinstance(raw_msg, dict):
                continue
            msg_type = raw_msg.get("type")

            # ----- Обработка ANSWER (финального) -----
            if msg_type == WSMessageType.ANSWER.value:
                try:
                    answer_msg = WSAnswerMessage.model_validate(raw_msg)
                except Exception as e:
                    err = WSErrorMessage(
                        payload=WSErrorPayload(
                            code="invalid_answer",
                            message="Invalid 'answer' message format.",
                            details={"error": str(e), "received": raw_msg},
                        )
                    )
                    await websocket.send_json(err.model_dump(mode="json"))
                    continue

                payload = answer_msg.payload
                conn_info = await manager.get_connection_info(websocket)
                if (not conn_info or conn_info.player_id != payload.player_id
                        or conn_info.session_id != payload.session_id):
                    await websocket.send_json(WSAnswerAckMessage(payload=WSAnswerAckPayload(
                        question_id=payload.question_id, status="error", error="invalid_player",
                    )).model_dump(mode="json"))
                    continue
                existing_answer = AnswerService(db).get_player_answer_for_question(
                    session_id=payload.session_id,
                    question_id=payload.question_id,
                    player_id=payload.player_id,
                )
                if existing_answer:
                    # Игнорируем дубликат и отправляем ack с ошибкой
                    ack = WSAnswerAckMessage(
                        payload=WSAnswerAckPayload(
                            question_id=payload.question_id,
                            status="error",
                            error="duplicate",
                        )
                    )
                    await websocket.send_json(ack.model_dump(mode="json"))
                    continue

                answer_in = AnswerInSchema(
                    session_id=payload.session_id,
                    question_id=payload.question_id,
                    answer_type=payload.answer_type,
                    option_id=payload.option_id,
                    text=payload.text,
                    answer_time_ms=payload.answer_time_ms,
                )
                # Сохраняем ответ и обновляем состояние игры
                saved = await game_engine.submit_answer(
                    db=db,
                    session_id=payload.session_id,
                    player_id=payload.player_id,
                    answer_in=answer_in,
                )
                # Confirm only answers accepted by the engine.
                ack = WSAnswerAckMessage(
                    payload=WSAnswerAckPayload(
                        question_id=payload.question_id,
                        status="ok" if saved else "error",
                        error=None if saved else "question_closed",
                    )
                )
                await websocket.send_json(ack.model_dump(mode="json"))
                continue

            # ----- Обработка ANSWER_PROGRESS -----
            elif msg_type == WSMessageType.ANSWER_PROGRESS.value:
                try:
                    progress_msg = WSAnswerProgressMessage.model_validate(raw_msg)
                except Exception as e:
                    err = WSErrorMessage(
                        payload=WSErrorPayload(
                            code="invalid_answer_progress",
                            message="Invalid 'answer_progress' message format.",
                            details={"error": str(e), "received": raw_msg},
                        )
                    )
                    await websocket.send_json(err.model_dump(mode="json"))
                    continue
                # Мы пока просто игнорируем прогресс, можно сохранить в in-memory state
                # TODO: store last draft for multi-choice
                continue

            # ----- Обработка PLAYER_UPDATE -----
            elif msg_type == WSMessageType.PLAYER_UPDATE.value:
                try:
                    update_msg = WSPlayerUpdateMessage.model_validate(raw_msg)
                except Exception as e:
                    err = WSErrorMessage(
                        payload=WSErrorPayload(
                            code="invalid_player_update",
                            message="Invalid 'player_update' message format.",
                            details={"error": str(e), "received": raw_msg},
                        )
                    )
                    await websocket.send_json(err.model_dump(mode="json"))
                    continue
                upd = update_msg.payload
                # Получаем игрока и обновляем профиль
                conn_info = await manager.get_connection_info(websocket)
                player_id = conn_info.player_id if conn_info else None
                if player_id is None:
                    ack = WSPlayerUpdateAckMessage(
                        payload=WSPlayerUpdateAckPayload(
                            status="error",
                            error="unknown_player",
                        )
                    )
                    await websocket.send_json(ack.model_dump(mode="json"))
                    continue
                player = player_service.get_player(player_id)
                # Update display name if provided
                if upd.player_name:
                    player.display_name = upd.player_name
                if upd.color is not None:
                    player.color = upd.color
                if upd.avatar_url is not None:
                    player.avatar_url = upd.avatar_url
                db.add(player)
                db.commit()
                db.refresh(player)
                ack = WSPlayerUpdateAckMessage(
                    payload=WSPlayerUpdateAckPayload(
                        status="ok",
                        error=None,
                    )
                )
                await websocket.send_json(ack.model_dump(mode="json"))
                continue

            # ----- Обработка PING -----
            elif msg_type == WSMessageType.PING.value:
                try:
                    ping_msg = WSPingMessage.model_validate(raw_msg)
                except Exception as e:
                    err = WSErrorMessage(
                        payload=WSErrorPayload(
                            code="invalid_ping",
                            message="Invalid 'ping' message format.",
                            details={"error": str(e), "received": raw_msg},
                        )
                    )
                    await websocket.send_json(err.model_dump(mode="json"))
                    continue
                # Отвечаем pong
                import time
                pong = WSPongMessage(
                    payload=WSPongPayload(
                        seq=ping_msg.payload.seq,
                        client_ts_ms=ping_msg.payload.client_ts_ms,
                        server_ts_ms=int(time.time() * 1000),
                    )
                )
                await websocket.send_json(pong.model_dump(mode="json"))
                continue

            # ----- Неизвестный тип -----
            else:
                err = WSErrorMessage(
                    payload=WSErrorPayload(
                        code="unknown_type",
                        message=f"Unknown WS message type: {msg_type!r}",
                        details={"received": raw_msg},
                    )
                )
                await websocket.send_json(err.model_dump(mode="json"))

    except WebSocketDisconnect:
        pass
    finally:
        await manager.unregister(websocket)
        db.close()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
