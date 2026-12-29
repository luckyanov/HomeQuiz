import { API_BASE_URL } from "../../api/clients";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";

/**
 * PresentationView — экран ведущего/презентации.
 *
 * ВАЖНО:
 * - Сервер WS должен понимать, к какой сессии привязать соединение.
 * - NaN в номере вопроса/раунда: индексы часто прилетают как string/null → нормализуем.
 * - Очки: points может быть string/null → нормализуем.
 * - Таймер: раньше показывал статическое значение → теперь считает remainingSec и убывает после question_started.
 * - Раньше тут отправлялся "hello" без session_id и не обрабатывался "session_state",
 *   из-за чего UI висел на "Подключаемся к сессии…".
 */

/* =========================
 * Типы WS сообщений
 * ========================= */
type WsMessage =
  | { type: "HELLO"; payload: HelloPayload }
  | { type: "hello"; payload: HelloPayload }
  | { type: "welcome"; payload?: any }
  | { type: "session_state"; payload?: StateUpdatePayload }
  | { type: "state_update"; payload: StateUpdatePayload }
  | { type: "question"; payload: QuestionPayload }
  | { type: "question_started"; payload: QuestionStartedPayload }
  | { type: "question_result"; payload: { question_id: number; correct_answer: { text?: string; option_id?: number } } }
  | { type: "final_result"; payload: { players: { place: number; display_name: string; total_score: number }[] } }
  | { type: "question_finished"; payload: QuestionFinishedPayload }
  | { type: "round_started"; payload: RoundStartedPayload }
  | { type: "round_finished"; payload: RoundFinishedPayload }
  | { type: "paused" }
  | { type: "resumed" }
  | { type: "error"; payload: { message: string } };

type HelloPayload = {
  player_name: string;
  role: "host" | "player" | "admin" | "presentation";
  session_id?: number;
  session_code?: string;
};

type SessionStatus = "draft" | "active" | "paused" | "finished";

type PlayerInfo = {
  player_id: number;
  display_name: string;
  score: number;
  is_online: boolean;
  joined_at?: string; // на бэке это теперь есть — но пусть будет optional на всякий случай
};

type StateUpdatePayload = {
  session_id: number;
  quiz_id: number;
  status: SessionStatus;

  current_round_index: number | null;
  current_question_index: number | null;

  players?: PlayerInfo[];
};

type QuestionOption = { id?: number; text?: string; title?: string; label?: string };
type QuestionPayload = {
  question_id: number;
  number?: number;
  image_url?: string;
  audio_url?: string;
  session_id: number;
  quiz_id: number;

  round_index: number | string | null;
  question_index: number | string | null;

  round_name?: string | null;
  round_color?: string | null;

  text: string;
  image_path?: string | null;
  audio_path?: string | null;

  question_type?: string | null;

  time_limit_sec?: number | string | null;
  points?: number | string | null;

  options?: QuestionOption[] | null;
  choice_options?: QuestionOption[] | null;
  choices?: QuestionOption[] | null;
  variants?: QuestionOption[] | null;
};

type QuestionStartedPayload = {
  session_id: number;
  question_index: number;
  server_ts: number; // unix ms  (может отличаться от клиента)
  time_limit_sec: number;
};

type QuestionFinishedPayload = {
  session_id: number;
  question_index: number;
  correct_answer_text?: string | null;
};

type RoundStartedPayload = {
  session_id: number;
  round_index: number;
};

type RoundFinishedPayload = {
  session_id: number;
  round_index: number;
};

/* =========================
 * Утилиты нормализации
 * ========================= */
function toInt(v: any, fallback: number | null = null): number | null {
  if (v === null || v === undefined) return fallback;
  if (typeof v === "number" && Number.isFinite(v)) return Math.trunc(v);
  const n = parseInt(String(v), 10);
  return Number.isFinite(n) ? n : fallback;
}

function toNum(v: any, fallback: number | null = null): number | null {
  if (v === null || v === undefined) return fallback;
  if (typeof v === "number" && Number.isFinite(v)) return v;
  const n = Number(String(v));
  return Number.isFinite(n) ? n : fallback;
}

/* =========================
 * Reconnecting WebSocket hook
 * ========================= */
type WsStatus = "idle" | "connecting" | "open" | "closed" | "error";

function useReconnectingWebSocket(url: string | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const [wsStatus, setWsStatus] = useState<WsStatus>("idle");
  const [lastMessage, setLastMessage] = useState<MessageEvent | null>(null);

  const reconnectTimer = useRef<number | null>(null);
  const reconnectAttempts = useRef(0);

  const closeWs = useCallback(() => {
    if (wsRef.current) {
      try {
        wsRef.current.onopen = null;
        wsRef.current.onclose = null;
        wsRef.current.onerror = null;
        wsRef.current.onmessage = null;
        wsRef.current.close();
      } catch {}
      wsRef.current = null;
    }
  }, []);

  const connect = useCallback(() => {
    if (!url) return;

    closeWs();
    setWsStatus("connecting");

    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      reconnectAttempts.current = 0;
      setWsStatus("open");
    };

    ws.onmessage = (ev) => {
      setLastMessage(ev);
    };

    ws.onerror = () => {
      setWsStatus("error");
    };

    ws.onclose = () => {
      setWsStatus("closed");
      // автопереподключение
      if (reconnectTimer.current) window.clearTimeout(reconnectTimer.current);
      const delay = Math.min(3000 + reconnectAttempts.current * 500, 8000);
      reconnectAttempts.current += 1;
      reconnectTimer.current = window.setTimeout(() => connect(), delay) as any;
    };
  }, [url, closeWs]);

  useEffect(() => {
    if (!url) {
      closeWs();
      setWsStatus("idle");
      return;
    }
    connect();
    return () => {
      if (reconnectTimer.current) window.clearTimeout(reconnectTimer.current);
      closeWs();
    };
  }, [url, connect, closeWs]);

  const send = useCallback((msg: any) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify(msg));
  }, []);

  return { wsStatus, lastMessage, send };
}

/* =========================
 * UI state
 * ========================= */
type ScreenState =
  | { kind: "connecting" }
  | { kind: "waiting"; state?: StateUpdatePayload }
  | { kind: "question"; question: QuestionPayload; started?: QuestionStartedPayload; finished?: QuestionFinishedPayload }
  | { kind: "timeup"; question: QuestionPayload }
  | { kind: "round"; roundIndex: number }
  | { kind: "finished"; players?: { place: number; display_name: string; total_score: number }[] }
  | { kind: "error"; message: string };


/**
 * WS URL:
 * 1) VITE_WS_URL (идеально)
 * 2) Если нет — пробуем догадаться: берём origin и ставим порт 8000 (dev)
 */
function resolveWsBaseUrl(): string {
  const fromEnv = import.meta.env.VITE_WS_URL;
  if (fromEnv) return String(fromEnv);

  // Dev fallback: UI обычно на :5173, бэк на :8000
  try {
    const u = new URL(API_BASE_URL);
    u.protocol = u.protocol === "https:" ? "wss:" : "ws:";

    u.pathname = "/ws";
    u.search = "";
    return u.toString();
  } catch {
    return (window.location.protocol === "https:" ? "wss://" : "ws://") + "localhost:8000/ws";
  }
}

const WS_BASE_URL = resolveWsBaseUrl();
export default function PresentationView() {
  const params = useParams();
  const sessionId = (params as any).sessionId ?? (params as any).id ?? (params as any).session_id;

  const wsUrl = useMemo(() => {
    if (!sessionId) return null;
    // Даже если сервер не читает query — это НЕ мешает.
    // Но если читает — сразу понимает, куда привязать клиента.
    return `${WS_BASE_URL}?session_id=${encodeURIComponent(String(sessionId))}&role=host&client=presentation`;
  }, [sessionId]);

  const { wsStatus, lastMessage, send } = useReconnectingWebSocket(wsUrl);

  const [screen, setScreen] = useState<ScreenState>({ kind: "connecting" });
  const [isPaused, setIsPaused] = useState(false);

  const [remainingSec, setRemainingSec] = useState<number | null>(null);
  const timerRunRef = useRef<{
    running: boolean;
    timeLimitSec: number | null;
    startClientTsMs: number | null;
    frozenRemainingSec: number | null;
  }>({ running: false, timeLimitSec: null, startClientTsMs: null, frozenRemainingSec: null });

  // Отправляем HELLO после открытия WS
  useEffect(() => {
    if (wsStatus !== "open") return;
    if (!sessionId) return;

    const helloLower: WsMessage = {
      type: "hello",
      payload: {
        player_name: "Presentation",
        role: "host",

        session_code: String(sessionId),
      } as any,
    };

    send(helloLower);
  }, [wsStatus, send, sessionId]);


  // Тик таймера (рендерный)
  useEffect(() => {
    const id = window.setInterval(() => {
      const t = timerRunRef.current;
      if (!t.running) return;
      if (t.timeLimitSec == null || t.startClientTsMs == null) return;

      const elapsedSec = (Date.now() - t.startClientTsMs) / 1000;
      const next = Math.max(0, t.timeLimitSec - elapsedSec);
      setRemainingSec(next);
      if (next <= 0) {
        t.running = false;
		// показать "Время вышло" и скрыть вопрос/ответы
        setScreen((prev) => (prev.kind === "question" ? { kind: "timeup", question: prev.question } : prev));
      }
    }, 200);

    return () => window.clearInterval(id);
  }, []);

  // Разбор входящих WS сообщений
  useEffect(() => {
    if (!lastMessage) return;

    let msg: WsMessage | null = null;
    try {
      msg = JSON.parse(lastMessage.data);
    } catch {
      setScreen({ kind: "error", message: "Некорректное WS сообщение (не JSON)" });
      return;
    }

    if (!msg || typeof (msg as any).type !== "string") return;

    try {
      switch (msg.type) {
        case "welcome":
        case "hello":
        case "HELLO":
          return;

        case "session_state": {
          const payload = ((msg as any).payload ?? (msg as any)) as StateUpdatePayload;
          setIsPaused(payload.status === "paused");
          setScreen({ kind: "waiting", state: payload });
          return;
        }

        case "state_update": {
          const payload = msg.payload;
          setIsPaused(payload.status === "paused");

          if (payload.status === "finished") {
            // стоп таймера
            timerRunRef.current.running = false;
            setRemainingSec(null);
            setScreen({ kind: "finished" });
            return;
          }

          // Если уже есть question-экран — не сбрасываем его на waiting без нужды
          setScreen((prev) => {
            if (prev.kind === "question" || prev.kind === "timeup") return prev;
            return { kind: "waiting", state: payload };
          });
          return;
        }

		case "paused": {
          setIsPaused(true);
          // заморозить таймер
          const t = timerRunRef.current;
          if (t.running && remainingSec != null) {
            t.running = false;
            t.frozenRemainingSec = remainingSec;
          }
          return;
        }
        case "resumed":{
          setIsPaused(false);
          // продолжить таймер
          const t = timerRunRef.current;
          if (t.timeLimitSec != null && t.frozenRemainingSec != null) {
            const alreadySpent = t.timeLimitSec - t.frozenRemainingSec;
            t.startClientTsMs = Date.now() - alreadySpent * 1000;
            t.running = true;
            t.frozenRemainingSec = null;
          }
          return;
        }

		case "round_started":
        case "round_finished":
          setScreen({ kind: "round", roundIndex: (msg as any).payload.round_index });
          return;

        case "question": {
          const raw = msg.payload;
          const q = {
            ...raw,
            question_index: raw.number ?? raw.question_index,
            image_path: raw.image_url ? new URL(raw.image_url, API_BASE_URL).href : raw.image_path,
            audio_path: raw.audio_url ? new URL(raw.audio_url, API_BASE_URL).href : raw.audio_path,
          };

          // ВАЖНО: если пришёл повторно тот же самый вопрос — считаем, что таймер запустили кнопкой


          const newQIndex = toInt(q.question_index, null);

          setScreen((prev) => {
            const prevQIndex = prev.kind === "question" ? toInt(prev.question.question_index, null) : null;
            const timeLimit = toNum(q.time_limit_sec, null);

            const shouldStartTimer =
              (prev.kind === "question" || prev.kind === "timeup") &&
              prevQIndex != null &&
              newQIndex != null &&
              prevQIndex === newQIndex;

            if (shouldStartTimer && timeLimit != null) {
              timerRunRef.current.timeLimitSec = timeLimit;
              timerRunRef.current.startClientTsMs = Date.now();
              timerRunRef.current.running = true;
              timerRunRef.current.frozenRemainingSec = null;
              setRemainingSec(timeLimit);
            } else {
              // обычная загрузка вопроса — готовим таймер, но не запускаем
              timerRunRef.current.running = false;
              timerRunRef.current.timeLimitSec = timeLimit;
              timerRunRef.current.startClientTsMs = null;
              timerRunRef.current.frozenRemainingSec = null;
              setRemainingSec(timeLimit);
            }

            // если ранее было timeup — возвращаемся на вопрос при любом новом question
            const keepStarted = shouldStartTimer && prev.kind === "question" ? prev.started : undefined;
            return { kind: "question", question: q, started: keepStarted };
          });
          return;
        }

        case "question_started": {
          const started = (msg as any).payload as QuestionStartedPayload;

          // запуск таймера на клиенте
          const timeLimit = toNum(started.time_limit_sec, null);
          timerRunRef.current.timeLimitSec = timeLimit;
          timerRunRef.current.startClientTsMs = Date.now();
          timerRunRef.current.running = timeLimit != null;
          timerRunRef.current.frozenRemainingSec = null;

          if (timeLimit != null) setRemainingSec(timeLimit);

          setScreen((prev) => (prev.kind === "question" ? { ...prev, started } : prev));
          return;
        }

        case "final_result":
          timerRunRef.current.running = false;
          setIsPaused(false);
          setScreen({ kind: "finished", players: msg.payload.players });
          return;

        case "question_result": {
          const { question_id, correct_answer } = msg.payload;
          timerRunRef.current.running = false;
          setScreen(prev => {
            if ((prev.kind !== "question" && prev.kind !== "timeup") || prev.question.question_id !== question_id) return prev;
            const question = prev.question;
            const answer = correct_answer.text || question.options?.find(o => o.id === correct_answer.option_id)?.text;
            return { kind: "question", question, finished: {
              session_id: question.session_id, question_index: Number(question.question_index),
              correct_answer_text: answer,
            }};
          });
          return;
        }
        case "question_finished": {
          const finished = (msg as any).payload as QuestionFinishedPayload;
          // стоп таймера
          timerRunRef.current.running = false;
          setScreen((prev) => (prev.kind === "question" ? { ...prev, finished } : prev));
          return;
        }

        case "error": {
          setScreen({ kind: "error", message: msg.payload?.message || "WS error" });
          return;
        }

        default: {
          // неизвестные типы не валим — просто игнорируем
          return;
        }
      }
    } catch (e: any) {
      setScreen({ kind: "error", message: e?.message || "Ошибка обработки WS сообщения" });
    }
  }, [lastMessage]);

  /* =========================
   * Рендер
   * ========================= */
  const renderHeader = () => (
    <div style={{ marginBottom: 24, color: "#93c5fd", fontWeight: 700 }}>
      Игра #{sessionId} {isPaused && " · Пауза"}
    </div>
  );

  const renderConnecting = () => <h2>Подключаемся к игре…</h2>;
  const renderWaiting = (state?: StateUpdatePayload) => (
    <h1>{state?.status === "paused" ? "Пауза" : "Ждём начала игры"}</h1>
  );

  const renderRound = (roundIndex: number) => (
    <div>
      <div style={{ fontSize: 22, fontWeight: 700, marginBottom: 8 }}>Раунд {roundIndex}</div>
      <div style={{ opacity: 0.85 }}>Подготовка…</div>
    </div>
  );

  const renderTimeUp = () => (
    <div style={{ textAlign: "center", padding: "40px 0" }}>
      <div style={{ fontSize: 42, fontWeight: 900, marginBottom: 10 }}>Время вышло</div>
      <div style={{ opacity: 0.75, fontSize: 16 }}>Ожидаем действие ведущего…</div>
    </div>
  );

  const renderQuestion = (q: QuestionPayload, started?: QuestionStartedPayload, finished?: QuestionFinishedPayload) => {
    const roundIndex = toInt(q.round_index, null);
    const questionIndex = toInt(q.question_index, null);
    const points = toNum(q.points, null);

    const timeLimitFromQuestion = toNum(q.time_limit_sec, null);
    const timeLimitFromStarted = toNum(started?.time_limit_sec, null);
    const timeLimit = timeLimitFromStarted ?? timeLimitFromQuestion;

    const showTimer = timeLimit != null;
    const showRemaining = remainingSec != null && Number.isFinite(remainingSec) ? Math.ceil(remainingSec) : null;

    const opts: any[] | null =
      (Array.isArray((q as any).options) && (q as any).options) ||
      (Array.isArray((q as any).choice_options) && (q as any).choice_options) ||
      (Array.isArray((q as any).choices) && (q as any).choices) ||
      (Array.isArray((q as any).variants) && (q as any).variants) ||
      null;
    return (
      <div>
        <div style={{ fontSize: 14, opacity: 0.75, marginBottom: 8 }}>
          Раунд {roundIndex != null ? roundIndex : "—"} • Вопрос {questionIndex != null ? questionIndex : "—"}
        </div>

        <div style={{ fontSize: "clamp(28px, 4vw, 56px)", fontWeight: 800, marginBottom: 12 }}>{q.text}</div>

        {q.image_path ? (
          <div style={{ marginBottom: 12 }}>
            <img src={q.image_path} alt="" style={{ maxWidth: "100%", maxHeight: "42vh", borderRadius: 10 }} />
          </div>
        ) : null}

        {q.audio_path ? (
          <div style={{ marginBottom: 12 }}>
            <audio controls src={q.audio_path} />
          </div>
        ) : null}

        {Array.isArray(opts) && opts.length > 0 ? (
          <div style={{ marginBottom: 14 }}>
            <div style={{ fontSize: 12, opacity: 0.7, marginBottom: 6 }}>Варианты:</div>
            <ol style={{ margin: 0, paddingLeft: 22, fontSize: "clamp(22px, 3vw, 38px)", lineHeight: 1.4 }}>
              {opts.map((o: any, i: number) => (
                <li key={o.id ?? i} style={{ marginBottom: 6 }}>
                  {String(o.text ?? o.title ?? o.label ?? "")}
                </li>
              ))}
            </ol>
          </div>
        ) : null}
        <div style={{ display: "flex", gap: 20, fontSize: 20 }}>
          {showTimer && !finished && <span>Время — {showRemaining ?? timeLimit} с</span>}
          {points != null && <span>Баллы — {points}</span>}
          {finished && <span>Ответы приняты</span>}
        </div>

        {finished?.correct_answer_text ? (
          <div style={{ marginTop: 16, padding: 12, borderRadius: 10, background: "rgba(0,0,0,0.08)" }}>
            <div style={{ fontWeight: 700, marginBottom: 6 }}>Правильный ответ:</div>
            <div style={{ fontSize: 36, color: "#6ee7b7" }}>{finished.correct_answer_text}</div>
          </div>
        ) : null}
      </div>
    );
  };

  const renderFinished = () => (
    <div>
      <div style={{ fontSize: 22, fontWeight: 700, marginBottom: 8 }}>Игра завершена</div>
      {screen.kind === "finished" && screen.players?.map(player =>
        <p key={player.place} style={{ fontSize: 28 }}>{player.place}. {player.display_name} — {player.total_score}</p>
      )}
    </div>
  );

  const renderError = (message: string) => (
    <div>
      <div style={{ fontSize: 22, fontWeight: 700, marginBottom: 8 }}>Ошибка презентации</div>
      <div style={{ whiteSpace: "pre-wrap", opacity: 0.9 }}>{message}</div>
    </div>
  );

  const body = (() => {
    if (wsStatus === "connecting" || wsStatus === "idle") return renderConnecting();
    if (wsStatus === "closed" || wsStatus === "error") return renderConnecting();

    switch (screen.kind) {
      case "connecting":
        return renderConnecting();
      case "waiting":
        return renderWaiting(screen.state);
      case "round":
        return renderRound(screen.roundIndex);
      case "question":
        return renderQuestion(screen.question, screen.started, screen.finished);
      case "timeup":
        return renderTimeUp();
      case "finished":
        return renderFinished();
      case "error":
        return renderError(screen.message);
      default:
        return renderConnecting();
    }
  })();

  return (
    <div style={{ padding: 18, maxWidth: 1000, margin: "0 auto" }}>
      {renderHeader()}
      <div style={{ padding: 18, borderRadius: 12, background: "rgba(0,0,0,0.04)" }}>{body}</div>
    </div>
  );
}
