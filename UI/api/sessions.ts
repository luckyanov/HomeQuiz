import { get, post } from "./clients";
import { SessionSummary, SessionDetails, SessionClient } from "../types/session";

// список всех сессий
export function fetchSessions(): Promise<SessionSummary[]> {
  return get<SessionSummary[]>("/admin/sessions");
}

// детали конкретной сессии
export function fetchSessionDetails(
  sessionId: number | string
): Promise<SessionDetails> {
  return get<SessionDetails>(`/admin/sessions/${sessionId}`);
}

// список клиентов с is_online
export function fetchSessionClients(
  sessionId: number | string
): Promise<SessionClient[]> {
  return get<SessionClient[]>(`/admin/sessions/${sessionId}/clients`);
}

// старт / финиш / управление раундами и вопросами

export function startSession(
  sessionId: number | string
): Promise<{ session_id: number; status: string }> {
  return post<{ session_id: number; status: string }>(
    `/admin/sessions/${sessionId}/start`
  );
}

export function finishSession(
  sessionId: number | string
): Promise<{ session_id: number; status: string }> {
  return post<{ session_id: number; status: string }>(
    `/admin/sessions/${sessionId}/finish`
  );
}

export function startRound(
  sessionId: number | string,
  roundIndex: number
): Promise<{ session_id: number; round_index: number }> {
  return post<{ session_id: number; round_index: number }>(
    `/admin/sessions/${sessionId}/rounds/${roundIndex}/start`
  );
}

export function finishRound(
  sessionId: number | string,
  roundIndex: number
): Promise<{ session_id: number; round_index: number }> {
  return post<{ session_id: number; round_index: number }>(
    `/admin/sessions/${sessionId}/rounds/${roundIndex}/finish`
  );
}

export function startQuestion(
  sessionId: number | string,
  questionIndex: number
): Promise<{ session_id: number; question_index: number }> {
  return post<{ session_id: number; question_index: number }>(
    `/admin/sessions/${sessionId}/questions/${questionIndex}/start`
  );
}

export function finishCurrentQuestion(sessionId: number | string) {
  return post<object | undefined>(`/admin/sessions/${sessionId}/questions/current/finish`);
}

// Поставить игру на паузу
export function pauseSession(
  sessionId: number | string
): Promise<{ session_id: number; status: string }> {
  return post<{ session_id: number; status: string }>(
    `/admin/sessions/${sessionId}/pause`
  );
}

// Снять игру с паузы (возобновить)
export function resumeSession(
  sessionId: number | string
): Promise<{ session_id: number; status: string }> {
  return post<{ session_id: number; status: string }>(
    `/admin/sessions/${sessionId}/resume`
  );
}


export function createSessionFromQuiz(
  quizId: number
): Promise<SessionDetails> {
  return post<SessionDetails>("/admin/sessions", { quiz_id: quizId });
}
