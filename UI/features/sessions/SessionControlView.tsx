import React, {
  useEffect,
  useState,
  useCallback,
  useRef,
} from "react";
import { useParams, Link } from "react-router-dom";

import PlayerBadge from "../../components/PlayerBadge";
import { uploadPlayerAvatar } from "../../api/players";

import {
  fetchSessionDetails,
  fetchSessionClients,
  startSession,
  finishSession,
  startRound,
  finishRound,
  startQuestion,
  finishCurrentQuestion,
  pauseSession,
  resumeSession,
} from "../../api/sessions";
import { fetchQuizDetails } from "../../api/quizzes";
import { SessionDetails, SessionClient } from "../../types/session";

const SessionControlView: React.FC = () => {
  const { sessionId } = useParams<{ sessionId: string }>();

  const [session, setSession] = useState<SessionDetails | null>(null);
  const [clients, setClients] = useState<SessionClient[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Флаг "что-то делает ведущий" (старт/финиш сессии, тура, вопроса)
  const [busyAction, setBusyAction] = useState<string | null>(null);

  // Состояние для загрузки аватаров
  const [avatarTargetPlayerId, setAvatarTargetPlayerId] =
    useState<number | null>(null);
  const [avatarUploadingPlayerId, setAvatarUploadingPlayerId] =
    useState<number | null>(null);
  const avatarInputRef = useRef<HTMLInputElement | null>(null);

  const numericSessionId = sessionId ?? "";

  // Данные квиза (вопросы), чтобы рассчитывать индексы при навигации
  const [quizQuestions, setQuizQuestions] = useState<any[] | null>(null);

  // Список слайдов для навигатора: каждый элемент содержит тип и индекс вопроса
  const slides = React.useMemo(() => {
    if (!quizQuestions) return [] as { type: string; label: string; qIndex?: number; roundIndex?: number }[];
    const items: { type: string; label: string; qIndex?: number; roundIndex?: number }[] = [];
    let currentRound = -1;
    let questionCounterInRound = 0;
    quizQuestions.forEach((q: any) => {
      if (q.round_index !== currentRound) {
        // добавляем заголовок тура
        currentRound = q.round_index;
        questionCounterInRound = 0;
        const roundLabel = q.round_name || `Тур ${currentRound}`;
        items.push({ type: "round", label: roundLabel, roundIndex: currentRound });
      }
      questionCounterInRound += 1;
      const truncated = q.text.length > 30 ? q.text.slice(0, 27) + "…" : q.text;
      const label = `Вопрос ${questionCounterInRound}: ${truncated}`;
      items.push({ type: "question", label, qIndex: q.index, roundIndex: q.round_index });
    });
    // Добавляем финальный слайд
    items.push({ type: "final", label: "Финал" });
    return items;
  }, [quizQuestions]);

  const loadSessionAndClients = useCallback(async () => {
    if (!numericSessionId) return;

    setLoading(true);
    setErrorMessage(null);

    try {
      const [details, clientsList] = await Promise.all([
        fetchSessionDetails(numericSessionId),
        fetchSessionClients(numericSessionId),
      ]);

      // Если ещё не загружены вопросы квиза — загружаем
      if (!quizQuestions) {
        try {
          const quizId = details.quiz_id;
          if (quizId) {
            const q = await fetchQuizDetails(quizId);
            setQuizQuestions([...q.questions].sort((a, b) => (a.index ?? 0) - (b.index ?? 0)));
          }
        } catch (err) {
          console.error("Failed to load quiz questions", err);
        }
      }

      setSession(details);
      setClients(clientsList);
    } catch (e: any) {
      console.error("Failed to load session/clients", e);
      setErrorMessage(
        e?.message ?? "Не удалось загрузить данные сессии. Проверь сервер."
      );
    } finally {
      setLoading(false);
    }
  }, [numericSessionId]);

  useEffect(() => {
    loadSessionAndClients();
  }, [loadSessionAndClients]);

  const handleRefreshClients = async () => {
    if (!numericSessionId) return;
    try {
      const list = await fetchSessionClients(numericSessionId);
      setClients(list);
    } catch (e: any) {
      console.error("Failed to refresh clients", e);
      setErrorMessage(
        e?.message ?? "Не удалось обновить список игроков. Проверь сервер."
      );
    }
  };

  const runAction = async (label: string, action: () => Promise<unknown>) => {
    if (busyAction || loading || !session) return;
    setBusyAction(label);
    setErrorMessage(null);
    try {
      await action();
      await loadSessionAndClients();
    } catch (error) {
      // A multi-step action may have succeeded only in part.
      await loadSessionAndClients();
      setErrorMessage(error instanceof Error ? error.message : "Ошибка выполнения действия.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleStartSession = () => runAction("start", async () => {
    if (session?.status !== "waiting") return;
    await startSession(numericSessionId);
    window.open(`/presentation/${numericSessionId}`, `quiz-${numericSessionId}`);
  });

  const handleFinishSession = () => {
    if (window.confirm("Завершить игру для всех участников?")) {
      return runAction("finish", () => finishSession(numericSessionId));
    }
  };

  const handlePauseResume = () => runAction("pause", () =>
    session?.status === "paused" ? resumeSession(numericSessionId) : pauseSession(numericSessionId)
  );

  const jumpToQuestion = async (question: { index: number; round_index: number }) => {
    if (question.round_index !== session?.current_round_index) {
      await startRound(numericSessionId, question.round_index);
    }
    await startQuestion(numericSessionId, question.index);
  };

  const handleForward = () => {
    if (session?.status === "waiting") return handleStartSession();
    if (session?.status !== "running" || !quizQuestions?.length) return;
    return runAction("forward", async () => {
      // A result deserves its own slide. Only HTTP 204 means we can advance.
      const result = await finishCurrentQuestion(numericSessionId);
      if (result !== undefined) return;
      const current = await fetchSessionDetails(numericSessionId);
      if (current.status !== "running") return;
      const next = quizQuestions.find(q => q.index > current.current_question_index &&
        (current.current_question_index !== 0 || q.round_index >= current.current_round_index));
      if (!next || next.round_index !== current.current_round_index) {
        await finishRound(numericSessionId, current.current_round_index);
        if (!next) {
          await finishSession(numericSessionId);
          return;
        }
        await startRound(numericSessionId, next.round_index);
      }
      await startQuestion(numericSessionId, next.index);
    });
  };

  const previous = quizQuestions?.filter(q => q.index < (session?.current_question_index ?? 0)).at(-1);
  const handleBack = () => {
    if (!previous || session?.status !== "running") return;
    return runAction("back", async () => {
      await finishCurrentQuestion(numericSessionId);
      await jumpToQuestion(previous);
    });
  };

  const handleStartTimer = () => {
    if (session?.status !== "running" || !session.current_question_index) return;
    return runAction("timer", () => startQuestion(numericSessionId, session.current_question_index));
  };

  const handleSlideSelect = (slide: { type: string; qIndex?: number; roundIndex?: number }) => {
    if (session?.status !== "running") return;
    if (slide.type === "final") return handleFinishSession();
    return runAction("slide", async () => {
      await finishCurrentQuestion(numericSessionId);
      if (slide.type === "question" && slide.qIndex != null && slide.roundIndex != null) {
        await jumpToQuestion({ index: slide.qIndex, round_index: slide.roundIndex });
      } else if (slide.type === "round" && slide.roundIndex != null) {
        await startRound(numericSessionId, slide.roundIndex);
      }
    });
  };

  // Нажатие на кнопку "Загрузить аватар"
  const handleUploadAvatarClick = (playerId: number) => {
    setAvatarTargetPlayerId(playerId);
    if (avatarInputRef.current) {
      avatarInputRef.current.value = "";
      avatarInputRef.current.click();
    }
  };

  // Выбран файл для аватарки
  const handleAvatarFileChange = async (
    event: React.ChangeEvent<HTMLInputElement>
  ) => {
    const files = event.target.files;
    if (!files || files.length === 0) {
      return;
    }
    const file = files[0];

    if (!avatarTargetPlayerId) {
      return;
    }

    // Минимальная валидация на клиенте
    if (!/^image\/(jpeg|png)$/.test(file.type)) {
      setErrorMessage("Допустимы только изображения JPEG или PNG.");
      return;
    }
    const maxSizeBytes = 512 * 1024;
    if (file.size > maxSizeBytes) {
      setErrorMessage("Файл слишком большой. Максимум 512 KB.");
      return;
    }

    setAvatarUploadingPlayerId(avatarTargetPlayerId);
    setErrorMessage(null);

    try {
      await uploadPlayerAvatar(avatarTargetPlayerId, file);
      // Перечитать клиентов, чтобы обновить avatar_url
      await handleRefreshClients();
    } catch (e: any) {
      console.error("Avatar upload failed", e);
      setErrorMessage(e?.message ?? "Не удалось загрузить аватар.");
    } finally {
      setAvatarUploadingPlayerId(null);
      setAvatarTargetPlayerId(null);
      if (avatarInputRef.current) {
        avatarInputRef.current.value = "";
      }
    }
  };

  const onlineClients = clients.filter((c) => c.is_online);
  const offlineClients = clients.filter((c) => !c.is_online);

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>Управление сессией #{numericSessionId}</h1>
          <Link to="/sessions" className="link-back">
            ← Назад к списку игр
          </Link>
        </div>

        <div className="page-header-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleRefreshClients}
            disabled={loading}
          >
            Обновить игроков
          </button>
          {/* Кнопка для открытия презентации в новой вкладке */}
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              if (typeof window !== "undefined" && numericSessionId) {
                // открываем презентацию для текущей сессии в новой вкладке
                window.open(`/presentation/${numericSessionId}`, `quiz-${numericSessionId}`);
              }
            }}
            disabled={!numericSessionId || loading}
            style={{ marginLeft: 8 }}
          >
            Открыть презентацию
          </button>
        </div>
      </div>

      {loading && <p>Загрузка данных сессии…</p>}

      {errorMessage && (
        <div className="alert alert-error" style={{ marginBottom: 16 }}>
          {errorMessage}
        </div>
      )}

      {session && (
        <div className="session-meta">
          <div>
            Статус: <strong>{{waiting: "Ожидание", running: "Идёт игра", paused: "Пауза", finished: "Завершена"}[session.status] ?? session.status}</strong>
          </div>
          <div>
            Текущий тур:{" "}
            <strong>
              {session.current_round_index != null
                ? session.current_round_index
                : "—"}
            </strong>
          </div>
          <div>
            Текущий вопрос:{" "}
            <strong>
              {session.current_question_index > 0
                ? session.current_question_index
                : "—"}
            </strong>
          </div>
        </div>
      )}

      <div className="session-actions">
        <button
          type="button"
          className="btn btn-primary"
          onClick={handleStartSession}
          disabled={loading || busyAction !== null || session?.status !== "waiting"}
        >
          Начать игру
        </button>
        <button
          type="button"
          className="btn"
          onClick={handleFinishSession}
          disabled={loading || busyAction !== null || !session || session.status === "finished"}
        >
          Завершить игру
        </button>
        <button
          type="button"
          className="btn"
          onClick={handlePauseResume}
          disabled={busyAction !== null || !session || session.status === "waiting" || session.status === "finished"}
        >
          {session && session.status === "paused" ? "Продолжить" : "Пауза"}
        </button>
        <button
          type="button"
          className="btn"
          onClick={handleBack}
          disabled={!previous || busyAction !== null || !session || session.status !== "running"}
        >
          Назад
        </button>
        <button
          type="button"
          className="btn"
          onClick={handleStartTimer}
          disabled={
            busyAction !== null ||
            !session ||
            session.status !== "running" ||
            session.current_question_index == null ||
            session.current_question_index <= 0
          }
        >
          Запустить таймер
        </button>
        <button
          type="button"
          className="btn"
          onClick={handleForward}
          disabled={loading || busyAction !== null || !quizQuestions?.length || !session || session.status === "paused" || session.status === "finished"}
        >
          Вперёд
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => {
            if (!session) return;
            if (!busyAction) {
              runAction("finishRound", () => finishRound(numericSessionId, session.current_round_index));
            }
          }}
          disabled={busyAction !== null || !session || session.status !== "running"}
        >
          Завершить тур
        </button>

      </div>

      <div className="session-clients">
        <h2>Игроки онлайн</h2>
        {onlineClients.length === 0 && <p>Пока нет подключённых игроков.</p>}

        {onlineClients.length > 0 && (
          <ul className="players-list">
            {onlineClients.map((c) => (
              <li key={c.player_id} className="players-list-item">
                <PlayerBadge
                  name={c.display_name}
                  color={c.color}
                  avatarUrl={c.avatar_url}
                  size="md"
                />
                <div className="player-info">
                  <div>Очки: {c.score}</div>
                  {c.device_id && (
                    <div className="player-device">
                      Устройство: {c.device_id}
                    </div>
                  )}
                </div>
                <div className="player-actions">
                  <button
                    type="button"
                    className="btn btn-xs"
                    onClick={() => handleUploadAvatarClick(c.player_id)}
                    disabled={avatarUploadingPlayerId === c.player_id}
                  >
                    {avatarUploadingPlayerId === c.player_id
                      ? "Загрузка…"
                      : "Загрузить аватар"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}

        <h2 style={{ marginTop: 32 }}>Офлайн</h2>
        {offlineClients.length === 0 && <p>Офлайн-игроков нет.</p>}
        {offlineClients.length > 0 && (
          <ul className="players-list players-list-offline">
            {offlineClients.map((c) => (
              <li key={c.player_id} className="players-list-item">
                <PlayerBadge
                  name={c.display_name}
                  color={c.color}
                  avatarUrl={c.avatar_url}
                  size="sm"
                />
                <div className="player-info">
                  <div>Очки: {c.score}</div>
                  {c.device_id && (
                    <div className="player-device">
                      Устройство: {c.device_id}
                    </div>
                  )}
                  {!c.is_online && (
                    <div className="player-offline-label">Офлайн</div>
                  )}
                </div>
                <div className="player-actions">
                  <button
                    type="button"
                    className="btn btn-xs"
                    onClick={() => handleUploadAvatarClick(c.player_id)}
                    disabled={avatarUploadingPlayerId === c.player_id}
                  >
                    {avatarUploadingPlayerId === c.player_id
                      ? "Загрузка…"
                      : "Загрузить аватар"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Навигатор по слайдам квиза */}
      {slides.length > 0 && (
        <div className="slides-nav">
          {slides.map((sl, idx) => {
            // Определяем, является ли этот слайд текущим
            let active = false;
            if (session) {
              if (sl.type === "question" && sl.qIndex === session.current_question_index) {
                active = true;
              } else if (sl.type === "round" && sl.roundIndex === session.current_round_index && session.current_question_index === 0) {
                active = true;
              } else if (sl.type === "final" && session.status === "finished") {
                active = true;
              }
            }
            return (
              <button
                disabled={loading || !!busyAction || session?.status !== "running"}
                key={idx}
                className={"slide-item" + (active ? " active" : "")}
                onClick={() => handleSlideSelect(sl)}
              >
                <div className="slide-thumb">
                  {sl.label}
                </div>
              </button>
            );
          })}
        </div>
      )}

      {/* Скрытый input для загрузки аватара */}
      <input
        type="file"
        accept="image/jpeg,image/png"
        style={{ display: "none" }}
        ref={avatarInputRef}
        onChange={handleAvatarFileChange}
      />
    </div>
  );
};

export default SessionControlView;
