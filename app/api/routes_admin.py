from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import List

from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Response, UploadFile, File
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import SessionSchema, PlayerSchema, SessionClientSchema, SessionCreateSchema
from app.services import SessionService, QuizService, AnswerService
from app.ws.message_types import (
    WSQuestionMessage,
    WSQuestionPayload,
    WSQuestionOption,
    WSQuestionResultMessage,
    WSQuestionResultPayload,
    WSQuestionResultPlayerInfo,
    WSCorrectAnswer,
    WSRoundResultMessage,
    WSRoundResultPayload,
    WSPlayerScore,
    WSFinalResultMessage,
    WSFinalResultPayload,
)
from app.game.session_state import QuestionResult, RoundResult
from app.runtime import manager, game_engine
from app.config import get_settings, Settings
from app.models import Player

import uuid


router = APIRouter(prefix="/admin", tags=["admin"])


# ---------- Вспомогалки ----------


def _session_or_404(db: Session, session_id: int):
    service = SessionService(db)
    session = service.get_session(session_id, with_players=True)
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return session


def _build_image_url(image_path: str | None) -> str | None:
    """
    Локальный helper, чтобы не тянуться к main.py и не плодить циклы.
    """
    if not image_path:
        return None
    # если ты кладёшь файлы в static/questions/..., тут можно дописать
    return f"/static/{image_path.lstrip('/')}"


def _question_ws_payload_from_db(session, question, server_ts_ms: int) -> WSQuestionPayload:
    options = None
    if question.options:
        options = [WSQuestionOption(id=o.id, text=o.label) for o in question.options]

    return WSQuestionPayload(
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
        server_ts=server_ts_ms,
        round_index=question.round_index,
        round_name=question.round_name,
    )


def _question_result_to_ws_payload(result: QuestionResult) -> WSQuestionResultPayload:
    correct = WSCorrectAnswer(
        answer_type=result.answer_type,
        option_id=result.correct_option_id,
        text=result.correct_text,
    )

    players = [
        WSQuestionResultPlayerInfo(
            player_id=p.player_id,
            display_name=p.display_name,
            is_correct=p.is_correct,
            answer_time_ms=p.answer_time_ms,
            points_awarded=p.points_awarded,
            total_score=p.total_score,
        )
        for p in result.players
    ]

    return WSQuestionResultPayload(
        session_id=result.session_id,
        question_id=result.question_id,
        correct_answer=correct,
        players=players,
    )


def _round_result_to_ws_payload(result: RoundResult) -> WSRoundResultPayload:
    players = [
        WSPlayerScore(
            player_id=p.player_id,
            display_name=p.display_name,
            round_score=p.round_score,
            total_score=p.total_score,
            place=p.place,
        )
        for p in result.players
    ]

    return WSRoundResultPayload(
        session_id=result.session_id,
        round_index=result.round_index,
        round_name=result.round_name,
        players=players,
    )


# ---------- Список / инфо по сессиям ----------


@router.get("/sessions", response_model=List[SessionSchema])
def list_sessions(db: Session = Depends(get_db)):
    """
    Список всех сессий (игр) для админки.
    """
    service = SessionService(db)
    return service.list_sessions()


@router.get("/sessions/{session_id}", response_model=SessionSchema)
def get_session(session_id: int, db: Session = Depends(get_db)):
    """
    Детальная информация по конкретной сессии.
    """
    service = SessionService(db)
    session = service.get_session(session_id, with_players=True)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.get("/sessions/{session_id}/players", response_model=List[PlayerSchema])
def get_session_players(session_id: int, db: Session = Depends(get_db)):
    """
    Список игроков/команд в сессии (без флага online/offline).
    """
    _session_or_404(db, session_id)
    service = SessionService(db)
    session_players = service.get_session_players(session_id)
    return [sp.player for sp in session_players]

@router.delete(
    "/sessions/{session_id}/players/{player_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_session_player(
    session_id: int,
    player_id: int,
    db: Session = Depends(get_db),
):
    """
    Удалить команду/игрока из сессии.
    """
    _session_or_404(db, session_id)
    service = SessionService(db)
    service.remove_player_from_session(session_id, player_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

# ------------------------------------------------------------------
#  Загрузка файлов (текстуры и изображения)
# ------------------------------------------------------------------

def validate_image(content: bytes, extension: str):
    from PIL import Image
    from io import BytesIO
    formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
    try:
        with Image.open(BytesIO(content)) as image:
            if image.format != formats.get(extension) or image.width * image.height > 32000000:
                raise ValueError()
            image.verify()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(400, "Некорректное изображение")


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
):
    """
    Загрузить изображение (например, текстуру фона). Принимает файл и возвращает
    URL, по которому этот файл будет доступен.

    Поддерживаемые форматы: PNG, JPG, JPEG, WEBP. Файлы сохраняются в
    директорию static/uploads/.
    """
    import time
    from pathlib import Path

    ext = Path(file.filename).suffix.lower()
    # Отдельные наборы для изображений и аудио
    allowed_images = {".png", ".jpg", ".jpeg", ".webp"}
    allowed_audio = {".mp3", ".ogg", ".wav", ".m4a"}
    if ext not in allowed_images and ext not in allowed_audio:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type",
        )

    # Выбираем директорию для загрузок: изображения в uploads/, аудио в uploads/audio/
    if ext in allowed_audio:
        dest_dir = Path(settings.static_dir) / "uploads" / "audio"
        url_prefix = "/static/uploads/audio/"
    else:
        dest_dir = Path(settings.static_dir) / "uploads"
        url_prefix = "/static/uploads/"
    dest_dir.mkdir(parents=True, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex}{ext}"
    contents = await file.read(32 * 1024 * 1024 + 1)
    if len(contents) > 32 * 1024 * 1024:
        raise HTTPException(413, "Максимальный размер файла — 32 МБ")
    if not contents:
        raise HTTPException(400, "Пустой файл")
    if ext in allowed_images:
        validate_image(contents, ext)
    (dest_dir / unique_name).write_bytes(contents)
    return {"url": f"{url_prefix}{unique_name}"}

@router.get("/sessions/{session_id}/clients", response_model=List[SessionClientSchema])
async def get_session_clients(session_id: int, db: Session = Depends(get_db)):
    """
    Список клиентов (игроков/команд) в сессии с флагом online/offline.
    Используется админкой и для реконнекта.

    Важно: response_model требует joined_at, поэтому подтягиваем его из session_players.
    """
    _session_or_404(db, session_id)

    # кто сейчас онлайн в этой сессии по данным ConnectionManager
    online_ids = await manager.get_online_player_ids_for_session(session_id)

    service = SessionService(db)

    # базовая инфа (player_id, display_name, score, is_online)
    clients = service.get_session_clients_status(session_id, online_ids)

    # joined_at лежит в связке session_players
    session_players = service.get_session_players(session_id)
    joined_map = {sp.player_id: sp.joined_at for sp in session_players}

    fallback_ts = datetime.now(timezone.utc)

    # нормализуем строго под SessionClientSchema
    normalized: List[SessionClientSchema] = []
    for c in clients:
        if hasattr(c, "model_dump"):
            data = c.model_dump()
        elif isinstance(c, dict):
            data = c
        else:
            data = {
                "player_id": getattr(c, "player_id", None),
                "display_name": getattr(c, "display_name", None),
                "score": getattr(c, "score", None),
                "is_online": getattr(c, "is_online", None),
                "joined_at": getattr(c, "joined_at", None),
            }

        player_id = data.get("player_id")
        joined_at = data.get("joined_at") or joined_map.get(player_id) or fallback_ts

        normalized.append(
            SessionClientSchema(
                player_id=player_id,
                display_name=data.get("display_name"),
                score=data.get("score", 0),
                is_online=data.get("is_online", False),
                joined_at=joined_at,
                color=data.get("color"),
                avatar_url=data.get("avatar_url"),
                )
            )

    return normalized


# ---------- Управление сессией (старт / финиш) ----------


@router.post("/sessions/{session_id}/start")
async def start_session(session_id: int, db: Session = Depends(get_db)):
    """
    Перевести сессию в статус 'running'.
    """
    state = await game_engine.start_session(db, session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"session_id": session_id, "status": state.status}


@router.post("/sessions/{session_id}/pause")
async def pause_session(session_id: int, db: Session = Depends(get_db)):
    """
    Перевести сессию в статус 'paused'.

    Приостановка игры не изменяет текущий тур или вопрос, но позволяет клиентам
    отображать сообщение о паузе и блокировать таймер.
    """
    state = await game_engine.pause_session(db, session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    await manager.broadcast_to_session(session_id, {"type": "paused"})
    return {"session_id": session_id, "status": state.status}


@router.post("/sessions/{session_id}/resume")
async def resume_session(session_id: int, db: Session = Depends(get_db)):
    """
    Возобновить сессию из статуса 'paused'.

    Сессия переходит обратно в статус 'running'.
    """
    state = await game_engine.resume_session(db, session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    await manager.broadcast_to_session(session_id, {"type": "resumed"})
    return {"session_id": session_id, "status": state.status}


@router.post("/sessions/{session_id}/finish")
async def finish_session(session_id: int, db: Session = Depends(get_db)):
    """
    Перевести сессию в статус 'finished' + отправить FINAL_RESULT по WS.
    """
    state = await game_engine.finish_session(db, session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")

    answer_service = AnswerService(db)
    session_players = answer_service.get_scores_for_session(session_id)

    players_scores = [
        WSPlayerScore(
            player_id=sp.player_id,
            display_name=sp.player.display_name,
            round_score=0,
            total_score=sp.score,
            place=idx + 1,
        )
        for idx, sp in enumerate(
            sorted(session_players, key=lambda sp: -sp.score)
        )
    ]

    final_payload = WSFinalResultPayload(
        session_id=session_id,
        players=players_scores,
    )
    final_msg = WSFinalResultMessage(payload=final_payload)

    try:
        await manager.broadcast_to_session(session_id, final_msg)
    except Exception:
        pass

    return {"session_id": session_id, "status": state.status}

# ---------- Аватарки ----------
settings = get_settings()
STATIC_ROOT = Path(settings.static_dir)


@router.post(
    "/sessions/{session_id}/players/{player_id}/avatar",
    response_model=PlayerSchema,
)
async def upload_player_avatar(
    session_id: int,
    player_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """
    Загрузить аватар игрока для конкретной сессии.

    Кладём файл в /static/session/avatars/{session_id}/player_{player_id}.ext
    и обновляем player.avatar_url.
    """
    _session_or_404(db, session_id)

    player = db.get(Player, player_id)
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")

    # простая валидация
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Файл должен быть картинкой")

    # путь: static/session/avatars/{session_id}/
    avatars_dir = STATIC_ROOT / "session" / "avatars" / str(session_id)
    avatars_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(file.filename or "").suffix.lower()
    filename = f"player_{player_id}{ext}"
    filepath = avatars_dir / filename

    content = await file.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Максимальный размер аватара — 5 МБ")
    validate_image(content, ext)
    with open(filepath, "wb") as f:
        f.write(content)

    # относительный URL, доступный через StaticFiles("/static")
    relative_url = f"/static/session/avatars/{session_id}/{filename}"

    player.avatar_url = relative_url
    db.add(player)
    db.commit()
    db.refresh(player)

    return PlayerSchema.model_validate(player)


# ---------- Тур (раунд): старт / итоги ----------


@router.post("/sessions/{session_id}/rounds/{round_index}/start")
async def start_round(
    session_id: int,
    round_index: int,
    db: Session = Depends(get_db),
):
    """
    Установить текущий тур (round_index) в сессии.
    """
    state = await game_engine.start_round(db, session_id, round_index)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")

    await manager.broadcast_to_session(session_id, {"type": "round_started", "payload": {"round_index": round_index}})
    return {
        "session_id": session_id,
        "current_round_index": state.current_round_index,
        "current_question_index": state.current_question_index,
    }


@router.post("/sessions/{session_id}/rounds/{round_index}/finish")
async def finish_round(
    session_id: int,
    round_index: int,
    db: Session = Depends(get_db),
):
    """
    Подвести итоги тура и разослать ROUND_RESULT всем клиентам.
    """
    result = await game_engine.finish_round(db, session_id, round_index)
    if not result:
        raise HTTPException(status_code=404, detail="Round or session not found")

    payload = _round_result_to_ws_payload(result)
    msg = WSRoundResultMessage(payload=payload)

    try:
        await manager.broadcast_to_session(session_id, msg)
    except Exception:
        pass

    return payload


# ---------- Вопросы: старт / завершение ----------


@router.post("/sessions/{session_id}/questions/{question_index}/start")
async def start_question(
    session_id: int,
    question_index: int,
    db: Session = Depends(get_db),
):
    """
    Начать вопрос с заданным index внутри квиза и разослать QUESTION по WS.
    """
    db_session = _session_or_404(db, session_id)

    q_state = await game_engine.start_question(db, session_id, question_index)
    if not q_state:
        raise HTTPException(status_code=404, detail="Question or session not found")

    quiz_service = QuizService(db)
    question = quiz_service.get_question_by_index(db_session.quiz_id, question_index)
    if not question:
        raise HTTPException(status_code=404, detail="Question not found in quiz")

    server_ts_ms = int(time.time() * 1000)
    payload = _question_ws_payload_from_db(db_session, question, server_ts_ms)
    msg = WSQuestionMessage(payload=payload)

    try:
        await manager.broadcast_to_session(session_id, msg)
    except Exception:
        pass

    return payload


@router.post("/sessions/{session_id}/questions/current/finish")
async def finish_current_question(session_id: int, db: Session = Depends(get_db)):
    """
    Завершить текущий вопрос:
    - GameEngine.finish_current_question собирает статистику;
    - рассылаем QUESTION_RESULT всем клиентам.
    """
    result = await game_engine.finish_current_question(db, session_id)
    if not result:
        return Response(status_code=204)
        """raise HTTPException(
            status_code=400,
            detail="No active question for this session",
        )"""

    payload = _question_result_to_ws_payload(result)
    msg = WSQuestionResultMessage(payload=payload)

    try:
        await manager.broadcast_to_session(session_id, msg)
    except Exception:
        pass

    return payload

@router.post("/sessions", response_model=SessionSchema)
def create_session_from_quiz(
    payload: SessionCreateSchema,
    db: Session = Depends(get_db),
):
    """
    Создать новую игровую сессию по quiz_id.
    Статус по умолчанию: waiting.
    """
    service = SessionService(db)
    quiz = QuizService(db).get_quiz_details(payload.quiz_id)
    if not quiz.questions:
        raise HTTPException(422, "Добавьте хотя бы один вопрос")
    session = service.create_session(quiz_id=payload.quiz_id)
    return SessionSchema.model_validate(session)
