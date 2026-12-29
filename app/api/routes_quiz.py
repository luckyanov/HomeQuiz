from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Query, HTTPException, status, Response

from app.db import get_db
from sqlalchemy.orm import Session

from app.services.quiz_service import QuizService
from app.schemas.quiz import (
    QuizShortSchema,
    QuizDetailSchema,
    QuizUpsertSchema,
)

router = APIRouter(
    prefix="/quizzes",
    tags=["quizzes"],
)


def get_quiz_service(db: Session = Depends(get_db)) -> QuizService:
    """
    DI-обёртка для QuizService.
    """
    return QuizService(db=db)


# ----------------------------------------------------------------------
#  СПИСОК КВИЗОВ
# ----------------------------------------------------------------------

@router.get("", response_model=List[QuizShortSchema])
def list_quizzes(
    service: QuizService = Depends(get_quiz_service),
):
    """
    Список квизов для админки/клиента.
    Возвращает:
    - id, name, description
    - questions_count
    - style (оформление квиза)
    """
    return service.list_quizzes()


# ----------------------------------------------------------------------
#  ДЕТАЛЬНЫЙ КВИЗ
# ----------------------------------------------------------------------

@router.get("/{quiz_id}", response_model=QuizDetailSchema)
def get_quiz_details(
    quiz_id: int,
    include_correct: bool = Query(
        False,
        description="Включать ли is_correct у вариантов (для редактора).",
    ),
    service: QuizService = Depends(get_quiz_service),
):
    """
    Детальный квиз с вопросами и вариантами.
    Для редактора фронт должен вызывать с ?include_correct=1.
    """
    try:
        return service.get_quiz_details(quiz_id=quiz_id, include_correct=include_correct)
    except HTTPException:
        # просто пробрасываем HTTPException дальше
        raise


# ----------------------------------------------------------------------
#  СОЗДАНИЕ КВИЗА
# ----------------------------------------------------------------------

@router.post("", response_model=QuizDetailSchema, status_code=status.HTTP_201_CREATED)
def create_quiz(
    payload: QuizUpsertSchema,
    service: QuizService = Depends(get_quiz_service),
):
    """
    Создать новый квиз из админки.
    """
    return service.upsert_quiz(quiz_id=None, payload=payload)


# ----------------------------------------------------------------------
#  ОБНОВЛЕНИЕ КВИЗА
# ----------------------------------------------------------------------

@router.put("/{quiz_id}", response_model=QuizDetailSchema)
def update_quiz(
    quiz_id: int,
    payload: QuizUpsertSchema,
    service: QuizService = Depends(get_quiz_service),
):
    """
    Обновить существующий квиз из админки.
    """
    return service.upsert_quiz(quiz_id=quiz_id, payload=payload)

# ----------------------------------------------------------------------
#  УДАЛЕНИЕ КВИЗА
# ----------------------------------------------------------------------

@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quiz(
    quiz_id: int,
    service: QuizService = Depends(get_quiz_service),
):
    """
    Удалить существующий квиз.
    Возвращает 204 при успешном удалении.
    """
    service.delete_quiz(quiz_id=quiz_id)
    # возвращаем пустой ответ с кодом 204
    return Response(status_code=status.HTTP_204_NO_CONTENT)
