from __future__ import annotations

from typing import TypeAlias

from app.ws.message_types import (
    WSHelloMessage,
    WSWelcomeMessage,
    WSQuestionMessage,
    WSAnswerMessage,
    WSQuestionResultMessage,
    WSErrorMessage,
)

# TypeAlias'ы чисто для логической группировки "схемы WS" в одном месте.
# По сути, это те же самые Pydantic-модели, что и в ws/message_types.py,
# просто переименованы для REST-слоя/документации.

HelloRequestSchema: TypeAlias = WSHelloMessage
WelcomeResponseSchema: TypeAlias = WSWelcomeMessage
QuestionWSchema: TypeAlias = WSQuestionMessage
AnswerWSchema: TypeAlias = WSAnswerMessage
QuestionResultWSchema: TypeAlias = WSQuestionResultMessage
ErrorWSchema: TypeAlias = WSErrorMessage
