import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { fetchQuizzes, deleteQuiz } from "../../api/quizzes";
import { createSessionFromQuiz } from "../../api/sessions";
import { useList } from "../../hooks/useList";

export default function QuizzesList() {
  const { items, setItems, loading, error, reload } = useList(fetchQuizzes);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [failure, setFailure] = useState("");
  const navigate = useNavigate();
  const visible = items.filter(q =>
    [q.name, q.description, "#" + q.id].some(value =>
      value?.toLowerCase().includes(query.trim().toLowerCase())
    )
  );

  async function perform(id: number, remove = false) {
    if (busy !== null) return;
    if (remove && !window.confirm(`Удалить квиз «${items.find(q => q.id === id)?.name}»? Это действие нельзя отменить.`)) return;
    setBusy(id);
    setFailure("");
    try {
      if (remove) {
        await deleteQuiz(id);
        setItems(prev => prev.filter(q => q.id !== id));
      } else {
        const session = await createSessionFromQuiz(id);
        window.open(`/presentation/${session.id}`, `quiz-${session.id}`);
        navigate(`/sessions/${session.id}`);
      }
    } catch (e) {
      setFailure(e instanceof Error ? e.message : "Не удалось выполнить действие");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="page catalog">
      <div className="page-header">
        <h1>Квизы</h1>
        <Link className="btn btn-primary" to="/quizzes/new">Создать квиз</Link>
      </div>
      {failure && <div role="alert">{failure}</div>}
      {loading ? <p role="status">Загружаем квизы…</p> :
       error ? <div role="alert">Не удалось загрузить квизы. <button className="btn" onClick={reload}>Повторить</button></div> :
       !items.length ? <div className="catalog-empty">Создайте первый квиз и добавьте вопросы, чтобы провести игру.</div> : <>
        <div className="catalog-tools">
          <input type="search" aria-label="Поиск квизов" placeholder="Название или описание" value={query} onChange={e => setQuery(e.target.value)} />
        </div>
        {!visible.length && <div className="catalog-empty">Квизы не найдены. <button className="btn" onClick={() => setQuery("")}>Сбросить поиск</button></div>}
        <ul className="catalog-list">
          {visible.map(q => <li key={q.id} aria-busy={busy === q.id}>
            <div className="catalog-copy">
              <strong>{q.name}</strong>
              <small>{q.questions_count === 0 ? "Для игры добавьте вопросы" : "Вопросов — " + (q.questions_count ?? "—")}</small>
              {q.description && <small>{q.description}</small>}
            </div>
            <div className="catalog-actions">
              <button className="btn btn-primary" disabled={busy !== null || q.questions_count === 0} onClick={() => perform(q.id)}>Создать сессию</button>
              <Link className="btn" to={`/quizzes/${q.id}/preview`}>Превью</Link>
              <Link className="btn" to={`/quizzes/${q.id}`}>Редактировать</Link>
              <button className="btn remove" disabled={busy !== null} onClick={() => perform(q.id, true)}>Удалить</button>
            </div>
          </li>)}
        </ul>
      </>}
    </div>
  );
}
