from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.services import SessionService, QuizService
from app.schemas import (
    SessionCreateSchema,
    SessionSchema,
    SessionPlayerSchema,
)

router = APIRouter(
    prefix="/sessions",
    tags=["sessions"],
)


@router.post("/", response_model=SessionSchema, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateSchema,
    db: Session = Depends(get_db),
):
    """
    Создать новую игровую сессию по квизу.
    """
    quiz_service = QuizService(db)
    if not quiz_service.get_quiz_details(payload.quiz_id).questions:
        raise HTTPException(422, "Добавьте хотя бы один вопрос")

    session_service = SessionService(db)
    session = session_service.create_session(quiz_id=payload.quiz_id)
    return SessionSchema.model_validate(session)


@router.get("/", response_model=List[SessionSchema])
def list_sessions(db: Session = Depends(get_db)):
    """
    Список сессий (для ведущего/админки).
    """
    service = SessionService(db)
    sessions = service.list_sessions()
    return [SessionSchema.model_validate(s) for s in sessions]


@router.get("/{session_id}", response_model=SessionSchema)
def get_session(
    session_id: int,
    db: Session = Depends(get_db),
):
    """
    Получить информацию о сессии.
    """
    service = SessionService(db)
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    return SessionSchema.model_validate(session)


@router.post("/{session_id}/start", response_model=SessionSchema)
async def start_session(session_id: int, db: Session = Depends(get_db)):
    from .routes_admin import start_session as start
    await start(session_id, db)
    return get_session(session_id, db)


@router.post("/{session_id}/finish", response_model=SessionSchema)
async def finish_session(session_id: int, db: Session = Depends(get_db)):
    from .routes_admin import finish_session as finish
    await finish(session_id, db)
    return get_session(session_id, db)


@router.post("/{session_id}/current-question/{index}", response_model=SessionSchema)
async def set_current_question_index(session_id: int, index: int, db: Session = Depends(get_db)):
    from .routes_admin import start_question
    await start_question(session_id, index, db)
    return get_session(session_id, db)


@router.get("/sessions/{session_id}/players", include_in_schema=False)
@router.get("/{session_id}/players", response_model=list[SessionPlayerSchema])
async def get_session_players(session_id: int, db: Session = Depends(get_db)):
    from .routes_admin import get_session_clients
    clients = await get_session_clients(session_id, db)
    return [SessionPlayerSchema(**client.model_dump(), total_score=client.score) for client in clients]
