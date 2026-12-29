// src/types/quiz.ts

export type QuestionType = "single_choice" | "multiple_choice" | "text";

export interface QuizChoiceOption {
  id?: number;
  text: string;
  // с бэка может прийти null → разрешаем
  is_correct: boolean| null;
}

export interface QuizQuestion {
  id?: number;

  // Порядковый номер вопроса в квизе
  index?: number;

  // Туры
  round_index: number;
  round_name?: string | null;
  round_color?: string | null;

  // Контент
  text: string;
  question_type: QuestionType;

  time_limit_sec?: number | null;
  image_url?: string | null;

  /**
   * Путь к аудиофайлу, если вопрос сопровождается звуком.
   * Может быть null, если у вопроса нет аудио.
   */
  audio_url?: string | null;

  // Варианты ответа (для single/multiple)
  options?: QuizChoiceOption[];

  // Очки за вопрос
  points?: number;

  // Паттерн ответа для текстовых вопросов
  correct_answer_pattern?: string | null;

  // Скрыт ли вопрос (если такое поле есть на бэке)
  is_hidden?: boolean;
}

export interface QuizDetails {
  id?: number;
  name: string;
  description?: string | null;

  // Полный список вопросов
  questions: QuizQuestion[];

  // Сколько вопросов всего
  questions_count?: number;

  // Оформление квиза (если бэк вернёт style: null / {...})
  style?: any | null;
}

export interface QuizSummary {
  id: number;
  name: string;
  description?: string | null;
  questions_count: number;
}

export type QuizOptionUpsertPayload = Pick<QuizChoiceOption, "id" | "text"> & { is_correct: boolean };
export type QuizQuestionUpsertPayload = Omit<QuizQuestion, "options"> & {
  index: number;
  options: QuizOptionUpsertPayload[];
};
export type QuizUpsertPayload = Pick<QuizDetails, "name" | "description" | "style"> & {
  questions: QuizQuestionUpsertPayload[];
};
