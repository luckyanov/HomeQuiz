import React, { useEffect, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { fetchQuizzes, fetchQuizDetails, createQuiz } from "../../api/quizzes";
import { QuizSummary } from "../../types/quiz";
import { createSessionFromQuiz } from "../../api/sessions";

const QuizzesList: React.FC = () => {
  const [quizzes, setQuizzes] = useState<QuizSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const navigate = useNavigate();

  useEffect(() => {
    let cancelled = false;

    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await fetchQuizzes();
        if (!cancelled) setQuizzes(data);
      } catch (e) {
        if (!cancelled) {
          setError(
            e instanceof Error
              ? e.message
              : "Неизвестная ошибка при загрузке квизов"
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    load();

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="page">
      <div className="page-header">
        <h1>Квизы</h1>
        <button
          className="btn btn-primary"
          onClick={() => navigate("/quizzes/new")}
        >
          Создать квиз
        </button>
      </div>

      {loading && <div className="info-box">Загружаем квизы…</div>}
      {error && <div className="error-box">Ошибка: {error}</div>}

      {!loading && !error && quizzes.length === 0 && (
        <div className="info-box">
          Квизов пока нет. Нажми «Создать квиз», чтобы добавить первый.
        </div>
      )}

      {!loading && !error && quizzes.length > 0 && (
        <table className="data-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>Название</th>
              <th>Описание</th>
              <th>Вопросов</th>
              <th>Действия</th>
            </tr>
          </thead>
          <tbody>
            {quizzes.map((q) => (
              <tr key={q.id}>
                <td>{q.id}</td>
                <td>{q.title}</td>
                <td>{q.description ?? "—"}</td>
                <td>{q.questions_count}</td>
                <td>
                  <Link className="btn" to={`/quizzes/${q.id}`}>
                    Редактировать
                  </Link>

                  <button
                    className="btn"
                    style={{ marginLeft: 8 }}
                    onClick={async () => {
                      try {
                        const details = await fetchQuizDetails(q.id);
                        const copyPayload = {
                          ...details,
                          id: undefined,
                          name: details.name + " (копия)",
                        };
                        const newQuiz = await createQuiz(copyPayload);
                        navigate(`/quizzes/${newQuiz.id}`);
                      } catch (e) {
                        console.error(e);
                        alert("Не удалось дублировать квиз");
                      }
                    }}
                  >
                    Дублировать
                  </button>

                  <button
                    className="btn"
                    style={{ marginLeft: 8 }}
                    onClick={async () => {
                      try {
                        const session = await createSessionFromQuiz(q.id);
                        navigate(`/sessions/${session.id}`);
                      } catch (e) {
                        console.error(e);
                        alert("Не удалось создать игру из квиза");
                      }
                    }}
                  >
                    Начать игру
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
};

export default QuizzesList;
