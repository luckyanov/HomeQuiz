import { API_BASE_URL } from "../../api/clients";
import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { fetchQuizDetails } from "../../api/quizzes";
import { QuizDetails, QuizQuestion } from "../../types/quiz";

const QuizPreview: React.FC = () => {
  const { quizId } = useParams<{ quizId: string }>();

  const [quiz, setQuiz] = useState<QuizDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [showAnswers, setShowAnswers] = useState(false);

  useEffect(() => {
    if (!quizId) {
      setError("Не передан ID квиза");
      setLoading(false);
      return;
    }

    let cancelled = false;

    const load = async () => {
      try {
        setLoading(true);
        const data = await fetchQuizDetails(quizId);
        if (!cancelled) {
          setQuiz(data);
          setCurrentIndex(0);
        }
      } catch (e) {
        if (!cancelled) {
          setError(
            e instanceof Error ? e.message : "Не удалось загрузить квиз"
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    load();

    return () => {
      cancelled = true;
    };
  }, [quizId]);

  const handlePrev = () => {
    setShowAnswers(false);
    setCurrentIndex((idx) => Math.max(0, idx - 1));
  };

  const handleNext = () => {
    if (!quiz) return;
    setShowAnswers(false);
    setCurrentIndex((idx) =>
      Math.min(quiz.questions.length - 1, idx + 1)
    );
  };

  const handleToggleAnswers = () => {
    setShowAnswers((prev) => !prev);
  };

  if (loading) {
    return (
      <div style={{ padding: 16 }}>
        <div>Загружаем квиз…</div>
      </div>
    );
  }

  if (error || !quiz) {
    return (
      <div style={{ padding: 16 }}>
        <div style={{ color: "#b91c1c", marginBottom: 8 }}>
          Ошибка: {error ?? "Квиз не найден"}
        </div>
        <Link to="/quizzes">← Список квизов</Link>
      </div>
    );
  }

  const questions = quiz.questions ?? [];
  const question: QuizQuestion | null =
    questions.length > 0 ? questions[currentIndex] : null;

  return (
    <div style={{ padding: 16, maxWidth: 960, margin: "0 auto" }}>
      <header style={{ marginBottom: 16 }}>
        <h1 style={{ marginBottom: 4 }}>
          Предпросмотр квиза: {quiz.name}
        </h1>
        {quiz.description && (
          <div
            style={{
              fontSize: 14,
              opacity: 0.85,
              marginBottom: 8,
            }}
          >
            {quiz.description}
          </div>
        )}
        <Link to="/quizzes">← Список квизов</Link>
      </header>

      {question ? (
        <section
          style={{
            borderRadius: 12,
            border: "1px solid #e5e7eb",
            padding: 16,
            background: "#ffffff",
            boxShadow: "0 4px 12px rgba(15,23,42,0.08)",
          }}
        >
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              marginBottom: 8,
              fontSize: 13,
              color: "#6b7280",
            }}
          >
            <div>
              Раунд {question.round_index}
              {question.round_name
                ? ` • ${question.round_name}`
                : ""}
            </div>
            <div>
              Вопрос {currentIndex + 1} / {questions.length}
            </div>
          </div>

          <h2 style={{ marginBottom: 12 }}>{question.text}</h2>
          {question.audio_url && <audio controls src={new URL(question.audio_url, API_BASE_URL).href} />}

          <div
            style={{
              display: "flex",
              gap: 16,
              alignItems: "flex-start",
              marginBottom: 12,
            }}
          >
            {question.image_url && (
              <div style={{ maxWidth: 320 }}>
                <img
                  src={new URL(question.image_url, API_BASE_URL).href}
                  alt="Картинка вопроса"
                  style={{
                    width: "100%",
                    borderRadius: 8,
                    objectFit: "cover",
                  }}
                />
              </div>
            )}

            <div style={{ fontSize: 13, color: "#4b5563" }}>
              <div>Тип: {question.question_type}</div>
              {question.time_limit_sec && (
                <div>
                  Лимит времени: {question.time_limit_sec} сек
                </div>
              )}
              <div>Очки: {question.points ?? 1}</div>
            </div>
          </div>

          {question.question_type === "text" ? (
            <div>
              <div style={{ marginBottom: 4, fontSize: 14 }}>
                Ответ игрок вводит текстом.
              </div>
              {showAnswers ? (
                question.correct_answer_pattern ? (
                  <div
                    style={{
                      padding: 8,
                      borderRadius: 8,
                      background: "#eff6ff",
                      fontSize: 13,
                    }}
                  >
                    Регулярное выражение для проверки:{" "}
                    <code>{question.correct_answer_pattern}</code>
                  </div>
                ) : (
                  <div
                    style={{
                      padding: 8,
                      borderRadius: 8,
                      background: "#fee2e2",
                      fontSize: 13,
                    }}
                  >
                    Регулярное выражение для проверки не задано.
                  </div>
                )
              ) : (
                <div style={{ fontSize: 13, opacity: 0.8 }}>
                  Нажми «Показать ответы», чтобы увидеть шаблон
                  проверки (если он задан).
                </div>
              )}
            </div>
          ) : (
            <div>
              <div style={{ marginBottom: 4, fontSize: 14 }}>
                Варианты ответа:
              </div>
              <ul style={{ listStyle: "none", paddingLeft: 0 }}>
                {(question.options ?? []).map((opt, i) => {
                  const isCorrect = !!opt.is_correct;
                  const showAsCorrect = showAnswers && isCorrect;

                  return (
                    <li
                      key={i}
                      style={{
                        marginBottom: 4,
                        padding: "6px 8px",
                        borderRadius: 6,
                        border: "1px solid #e5e7eb",
                        background: showAsCorrect
                          ? "rgba(22,163,74,0.08)"
                          : "transparent",
                      }}
                    >
                      <span style={{ marginRight: 6 }}>
                        {String.fromCharCode(65 + i)}.
                      </span>
                      <span>{opt.text}</span>
                      {showAsCorrect && (
                        <span
                          style={{
                            marginLeft: 8,
                            fontSize: 12,
                            color: "#16a34a",
                          }}
                        >
                          (правильный)
                        </span>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              marginTop: 12,
              gap: 8,
            }}
          >
            <div style={{ display: "flex", gap: 8 }}>
              <button
                onClick={handlePrev}
                disabled={currentIndex === 0}
              >
                ← Назад
              </button>
              <button
                onClick={handleNext}
                disabled={currentIndex >= questions.length - 1}
              >
                Вперёд →
              </button>
            </div>

            <button onClick={handleToggleAnswers}>
              {showAnswers ? "Скрыть ответы" : "Показать ответы"}
            </button>
          </div>
        </section>
      ) : (
        <section>
          <div>В этом квизе пока нет вопросов.</div>
        </section>
      )}
    </div>
  );
};

export default QuizPreview;
