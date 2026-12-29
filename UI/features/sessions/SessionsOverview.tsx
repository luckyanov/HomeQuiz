import React, { useState } from "react";
import { Link } from "react-router-dom";
import { fetchSessions } from "../../api/sessions";
import { fetchQuizzes } from "../../api/quizzes";
import { useList } from "../../hooks/useList";

const labels: Record<string, string> = {
  waiting: "Ожидание",
  running: "Идёт игра",
  paused: "Пауза",
  finished: "Завершена",
};

export default function SessionsOverview() {
  const sessions = useList(fetchSessions);
  const quizzes = useList(fetchQuizzes);
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const names = new Map(quizzes.items.map(q => [q.id, q.name]));
  const visible = sessions.items.filter(s =>
    (!status || s.status === status) &&
    [names.get(s.quiz_id), "Квиз #" + s.quiz_id, "#" + s.id]
      .some(value => value?.toLowerCase().includes(query.trim().toLowerCase()))
  );

  return (
    <div className="page catalog">
      <div className="page-header">
        <h1>Игровые сессии</h1>
        <Link className="btn btn-primary" to="/quizzes">Выбрать квиз</Link>
      </div>
      {sessions.loading ? <p role="status">Загружаем сессии…</p> :
       sessions.error ? <div role="alert">Не удалось загрузить сессии. <button className="btn" onClick={sessions.reload}>Повторить</button></div> :
       !sessions.items.length ? <div className="catalog-empty">
         <h2>Пока нет игр</h2>
         <p>Выберите готовый квиз или создайте свой. Затем нажмите «Создать сессию».</p>
         <Link className="btn" to="/quizzes/new">Создать квиз</Link>
       </div> : <>
        {quizzes.error && <div role="status">Названия квизов недоступны. <button className="btn" onClick={quizzes.reload}>Повторить</button></div>}
        <div className="catalog-tools">
          <input type="search" aria-label="Поиск сессий" placeholder="Название квиза или номер сессии" value={query} onChange={e => setQuery(e.target.value)} />
          <select aria-label="Статус игры" value={status} onChange={e => setStatus(e.target.value)}>
            <option value="">Все статусы</option>
            {Object.entries(labels).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
          </select>
          <button className="btn" onClick={() => { sessions.reload(); quizzes.reload(); }}>Обновить</button>
        </div>
        {!visible.length && <div className="catalog-empty">Сессии не найдены. <button className="btn" onClick={() => { setStatus(""); setQuery(""); }}>Сбросить фильтры</button></div>}
        <ul className="catalog-list">
          {visible.map(s => <li key={s.id}>
            <div className="catalog-copy">
              <strong>{names.get(s.quiz_id) || "Квиз #" + s.quiz_id}</strong>
              <small>Сессия #{s.id}{s.created_at && " · " + new Date(s.created_at).toLocaleString("ru-RU", {dateStyle:"medium", timeStyle:"short"})}</small>
            </div>
            <span className="session-state" data-state={s.status}>{labels[s.status] ?? s.status}</span>
            <Link className="btn" to={"/sessions/" + s.id}>{s.status === "finished" ? "Открыть" : "Управлять"}</Link>
          </li>)}
        </ul>
      </>}
    </div>
  );
}
