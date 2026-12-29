// src/components/Layout.tsx
import React, { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { subscribeToApiErrors, ApiErrorEvent } from "../api/errors";
import { fetchHealth, HealthResponse } from "../api/health";

interface LayoutProps {
  children: React.ReactNode;
}

type Status = "unknown" | "ok" | "error";

interface HealthState {
  server: Status;
  db: Status;
  message: string | null;
}

interface Notification {
  id: number;
  message: string;
  type: "error" | "info";
  details?: string | null;
}

const HEALTH_POLL_INTERVAL_MS = 15000;

const Layout: React.FC<LayoutProps> = ({ children }) => {
  const location = useLocation();

  const [health, setHealth] = useState<HealthState>({
    server: "unknown",
    db: "unknown",
    message: null,
  });

  const [notifications, setNotifications] = useState<Notification[]>([]);

  const isActive = (pathPrefix: string) =>
    location.pathname.startsWith(pathPrefix);

  // Универсальный helper для тостов (без details)
  const pushNotification = (
    message: string,
    type: "error" | "info" = "error"
  ) => {
    const id = Date.now() + Math.random();
    setNotifications((prev) => [
      ...prev,
      { id, message, type },
    ]);

    window.setTimeout(() => {
      setNotifications((prev) => prev.filter((n) => n.id !== id));
    }, 7000);
  };

  // === ГЛОБАЛЬНАЯ ОБРАБОТКА ОШИБОК API ===
  useEffect(() => {
    const unsubscribe = subscribeToApiErrors((evt: ApiErrorEvent) => {
      // Пытаемся достать details из события (если бэк их передаёт)
      const rawDetails =
        (evt as any).details ??
        (evt as any).detail ??
        (evt as any).rawError ??
        (evt as any).error?.detail ??
        null;

      // 1) Создаём уведомление с message + details
      const id = Date.now() + Math.random();
      setNotifications((prev) => [
        ...prev,
        {
          id,
          message: evt.message,
          type: "error",
          details: rawDetails ? String(rawDetails) : null,
        },
      ]);
      window.setTimeout(() => {
        setNotifications((prev) => prev.filter((n) => n.id !== id));
      }, 7000);

      // 2) Обновить health-индикатор
      setHealth((prev) => {
        let server = prev.server;
        let db = prev.db;
        let msg = prev.message;

        if (evt.isNetworkError) {
          server = "error";
          msg = evt.message;
        }

        if (evt.dbUnavailable) {
          db = "error";
          msg = evt.message;
        }

        return { server, db, message: msg };
      });
    });

    return () => {
      unsubscribe();
    };
  }, []);

  // === ПЕРИОДИЧЕСКИЙ /health ПОЛЛИНГ ===
  useEffect(() => {
    let cancelled = false;

    const load = async () => {
      try {
        const data: HealthResponse = await fetchHealth();
        if (cancelled) return;

        const serverOk =
          data.status === "ok" ||
          (data as any).ok === true ||
          data.status === undefined; // на всякий случай, если поле не вернули

        const dbOk =
          data.db_status === "ok" ||
          (data as any).db_ok === true ||
          data.db_status === undefined;

        const msg = data.message || (data as any).detail || null;

        setHealth({
          server: serverOk ? "ok" : "error",
          db: dbOk ? "ok" : "error",
          message: msg,
        });

        // Если сервер/БД в ошибке и есть человекочитаемое сообщение — покажем тост
        if ((!serverOk || !dbOk) && msg) {
          pushNotification(msg, "error");
        }
      } catch (e: any) {
        if (cancelled) return;
        const msg =
          e instanceof Error
            ? e.message
            : "Не удалось проверить состояние сервера / БД.";

        setHealth({
          server: "error",
          db: "unknown",
          message: msg,
        });

        pushNotification(msg, "error");
      }
    };

    load();
    const id = window.setInterval(load, HEALTH_POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, []);

  const healthClass =
    health.server === "ok" && health.db === "ok"
      ? "health-indicator health-ok"
      : "health-indicator health-error";

  // === Копирование текста ошибки БД/сервера по клику на индикатор ===
  const handleCopyHealthMessage = async () => {
    const msg = health.message;
    if (!msg) return;

    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(msg);
      } else {
        // Fallback для старых браузеров
        const textarea = document.createElement("textarea");
        textarea.value = msg;
        textarea.style.position = "fixed";
        textarea.style.left = "-9999px";
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand("copy");
        document.body.removeChild(textarea);
      }

      pushNotification(
        "Текст ошибки сервера/БД скопирован в буфер обмена",
        "info"
      );
    } catch {
      pushNotification(
        "Не удалось скопировать текст ошибки в буфер обмена",
        "error"
      );
    }
  };

  // === Копирование details по клику на виджет ошибки ===
  const handleCopyNotificationDetails = (n: Notification) => {
    const textToCopy =
      (n.details && n.details.trim().length > 0
        ? n.details
        : n.message) || "";

    if (!textToCopy) return;

    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(textToCopy);
      } else {
        const textarea = document.createElement("textarea");
        textarea.value = textToCopy;
        textarea.style.position = "fixed";
        textarea.style.left = "-9999px";
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand("copy");
        document.body.removeChild(textarea);
      }
      // без доп. тостов, чтобы не спамить
    } catch {
      // тихо падаем, максимум можно залогировать в консоль
      console.error("Не удалось скопировать текст уведомления");
    }
  };

  if (location.pathname.startsWith("/presentation/")) return <main className="app-root">{children}</main>;

  return (
    <div className="app-root">
      <header className="app-header">
        <div className="app-header-inner">
          <div className="app-logo">Quiz Admin</div>

          <nav className="app-nav">
            <Link
              to="/sessions"
              className={isActive("/sessions") ? "nav-link active" : "nav-link"}
            >
              Игры
            </Link>
            <Link
              to="/quizzes"
              className={isActive("/quizzes") ? "nav-link active" : "nav-link"}
            >
              Квизы
            </Link>
          </nav>

          <div className="app-status">
            <div
              className={healthClass}
              // полный текст ошибки — в title
              title={health.message || undefined}
              // клик по индикатору — копируем в буфер
              onClick={health.message ? handleCopyHealthMessage : undefined}
            >
              <span className="health-dot" />
              <span className="health-text">Сервер / БД</span>
              <span className="health-state">
                {health.server === "ok" && health.db === "ok"
                  ? "OK"
                  : "Проблемы"}
              </span>
              {health.message && (
                <span className="health-message">{health.message}</span>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* глобальные уведомления */}
      <div className="notifications-container">
        {notifications.map((n) => (
          <div
            key={n.id}
            className={`notification notification-${n.type}`}
            onClick={() => handleCopyNotificationDetails(n)}
            title="Нажмите, чтобы скопировать текст ошибки / details"
          >
            <div className="notification-main">{n.message}</div>
            {n.details && n.details !== n.message && (
              <pre className="notification-details">{n.details}</pre>
            )}
          </div>
        ))}
      </div>

      <main className="app-main">{children}</main>
    </div>
  );
};

export default Layout;
