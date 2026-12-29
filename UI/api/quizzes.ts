// src/api/quizzes.ts

import { get, post, put, del } from "./clients";
import {
  QuizSummary,
  QuizDetails,
  QuizQuestion,
  QuizChoiceOption,
  QuizUpsertPayload,
  QuizQuestionUpsertPayload,
  QuizOptionUpsertPayload,
} from "../types/quiz";

/**
 * Список квизов (краткая информация).
 * GET /quizzes
 */
export function fetchQuizzes(): Promise<QuizSummary[]> {
  return get<QuizSummary[]>("/quizzes");
}

/**
 * Детали квиза для просмотра (без правильных ответов).
 * GET /quizzes/{id}
 */
export function fetchQuizDetails(id: number | string): Promise<QuizDetails> {
  // для обычных клиентов / просмотра — БЕЗ правильных ответов
  return get<QuizDetails>(`/quizzes/${id}`);
}

/**
 * Детали квиза для редактора.
 * Предполагается, что бэк по include_correct=1 отдаёт is_correct и correct_answer_pattern.
 * GET /quizzes/{id}?include_correct=1
 *
 * Здесь мы НОРМАЛИЗУЕМ ответ:
 * - options[].is_correct: null/undefined → false
 * - добавляем questions_count и style, если они есть.
 */
export async function fetchQuizDetailsForEditor(
  id: number | string
): Promise<QuizDetails> {

  // Берём сырой ответ без строгой типизации,
  // чтобы спокойно его нормализовать
  const raw: any = await get<any>(`/quizzes/${id}?include_correct=1`);

  const normalizedQuestions: QuizQuestion[] = (raw.questions ?? []).map(
    (q: any): QuizQuestion => {
      const options: QuizChoiceOption[] | undefined = q.options
        ? (q.options as any[]).map(
            (opt: any): QuizChoiceOption => ({
              id: opt.id,
              text: opt.text ?? "",
              // null / undefined / 0 → false
              // true / 1 → true
              is_correct: opt.is_correct === true || opt.is_correct === 1,
            })
          )
        : undefined;

      return {
        id: q.id,
        index: q.index,
        round_index: q.round_index ?? 1,
        round_name: q.round_name ?? null,
        round_color: q.round_color ?? null,
        text: q.text ?? "",
        question_type: q.question_type,
        time_limit_sec:
          typeof q.time_limit_sec === "number"
            ? q.time_limit_sec
            : q.time_limit_sec ?? null,
        image_url: q.image_url ?? null,
        audio_url: q.audio_url ?? null,
        options,
        points: typeof q.points === "number" ? q.points : q.points ?? 1,
        correct_answer_pattern: q.correct_answer_pattern ?? null,
        is_hidden: q.is_hidden ?? false,
      };
    }
  );

  const details: QuizDetails = {
    id: raw.id,
    name: raw.name ?? "",
    description: raw.description ?? null,
    questions: normalizedQuestions,
    questions_count:
      raw.questions_count ?? (normalizedQuestions ? normalizedQuestions.length : 0),
    style: raw.style ?? null,
  };

  return details;
}

/**
 * Нормализация вариантов ответа для upsert-а:
 * - убираем id и прочий мусор
 * - приводим is_correct к boolean
 */
function normalizeOptionsForUpsert(
  options: QuizChoiceOption[] | undefined
): QuizOptionUpsertPayload[] {
  if (!options || options.length === 0) {
    return [];
  }

  return options.map((opt) => ({
    id: opt.id,
    text: opt.text ?? "",
    is_correct: !!opt.is_correct,
  }));
}

/**
 * Нормализация вопросов для upsert-а:
 * - группируем по round_index
 * - сортируем раунды по номеру
 * - внутри раунда сохраняем порядок как есть
 * - проставляем глобальный index (1..N)
 * - приводим options к формату QuizOptionUpsertSchema
 */
export function normalizeQuestionsForUpsert(
  questions: QuizQuestion[]
): QuizQuestionUpsertPayload[] {
  if (!questions || questions.length === 0) {
    return [];
  }

  // Группируем по round_index
  const byRound = new Map<number, QuizQuestion[]>();

  for (const q of questions) {
    const ri = q.round_index ?? 1;
    if (!byRound.has(ri)) {
      byRound.set(ri, []);
    }
    byRound.get(ri)!.push(q);
  }

  // Сортируем раунды по номеру
  const sortedRounds = Array.from(byRound.entries()).sort(
    ([a], [b]) => a - b
  );

  const result: QuizQuestionUpsertPayload[] = [];
  let globalIndex = 1;

  for (const [roundIndex, roundQuestions] of sortedRounds) {
    // внутри тура сохраняем текущий порядок
    for (const q of roundQuestions) {
      const optionsUpsert = normalizeOptionsForUpsert(q.options);

      result.push({
        id: q.id,
        is_hidden: q.is_hidden,
        index: globalIndex++,
        round_index: roundIndex,
        round_name: q.round_name ?? null,
        round_color: q.round_color ?? null,
        text: q.text ?? "",
        question_type: q.question_type,
        time_limit_sec:
          typeof q.time_limit_sec === "number"
            ? q.time_limit_sec
            : q.time_limit_sec ?? null,
        image_url: q.image_url ?? null,
        // Добавляем аудио, если оно есть
        audio_url: q.audio_url ?? null,
        options: optionsUpsert,
        points: q.points ?? 1,
        correct_answer_pattern: q.correct_answer_pattern ?? null,
      });
    }
  }

  return result;
}

/**
 * Сборка payload-а под QuizUpsertSchema.
 * На вход можно давать QuizDetails или локальный стейт редактора с теми же полями.
 */
export function buildQuizUpsertPayload(
  quiz: Pick<QuizDetails, "name" | "description" | "questions">
): QuizUpsertPayload {
  return {
    name: quiz.name,
    description: quiz.description ?? null,
    questions: normalizeQuestionsForUpsert(quiz.questions),
  };
}

/**
 * Создать новый квиз.
 * POST /quizzes
 */
export function createQuiz(
  payload: QuizUpsertPayload
): Promise<QuizDetails> {
  return post<QuizDetails>("/quizzes", payload);
}

/**
 * Обновить существующий квиз.
 * PUT /quizzes/{id}
 */
export function updateQuiz(
  id: number | string,
  payload: QuizUpsertPayload
): Promise<QuizDetails> {
  return put<QuizDetails>(`/quizzes/${id}`, payload);
}

/**
 * Удалить существующий квиз.
 * DELETE /quizzes/{id}
 */
export function deleteQuiz(id: number | string): Promise<void> {
  return del<void>(`/quizzes/${id}`);
}
