// src/hooks/useReconnectingWebSocket.ts
import { useEffect, useRef, useState } from "react";

export type WebSocketStatus =
  | "connecting"
  | "open"
  | "closing"
  | "closed"
  | "reconnecting";

export interface UseReconnectingWebSocketOptions {
  protocols?: string | string[];
  autoReconnect?: boolean;
  reconnectInitialDelayMs?: number; // стартовая задержка
  reconnectMaxDelayMs?: number; // максимальная задержка
  onOpen?: (ev: Event) => void;
  onClose?: (ev: CloseEvent) => void;
  onError?: (ev: Event) => void;
  onMessage?: (ev: MessageEvent<any>) => void;
}

/**
 * Универсальный хук для WebSocket с автопереподключением.
 *
 * - следит за статусом соединения (connecting/open/reconnecting/closed)
 * - даёт send()
 * - хранит lastMessage
 * - сам переподключается с экспоненциальной задержкой при обрыве
 */
export function useReconnectingWebSocket(
  url: string | null,
  options: UseReconnectingWebSocketOptions = {}
) {
  const {
    protocols,
    autoReconnect = true,
    reconnectInitialDelayMs = 1000,
    reconnectMaxDelayMs = 15000,
    onOpen,
    onClose,
    onError,
    onMessage,
  } = options;

  const [status, setStatus] = useState<WebSocketStatus>("closed");
  const [lastMessage, setLastMessage] = useState<MessageEvent<any> | null>(
    null
  );

  const socketRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<number | null>(null);
  const reconnectAttemptsRef = useRef<number>(0);
  const manualCloseRef = useRef<boolean>(false);

  // Очистка сокета / таймаутов
  const cleanup = () => {
    if (reconnectTimeoutRef.current != null) {
      window.clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }
    if (socketRef.current) {
      socketRef.current.onopen = null;
      socketRef.current.onclose = null;
      socketRef.current.onmessage = null;
      socketRef.current.onerror = null;
      socketRef.current.close();
      socketRef.current = null;
    }
  };

  const connect = () => {
    if (!url) {
      setStatus("closed");
      return;
    }

    cleanup();
    manualCloseRef.current = false;
    setStatus("connecting");

    try {
      const ws = protocols
        ? new WebSocket(url, protocols)
        : new WebSocket(url);

      socketRef.current = ws;

      ws.onopen = (ev) => {
        reconnectAttemptsRef.current = 0;
        setStatus("open");
        onOpen?.(ev);
      };

      ws.onmessage = (ev) => {
        setLastMessage(ev);
        onMessage?.(ev);
      };

      ws.onerror = (ev) => {
        onError?.(ev);
      };

      ws.onclose = (ev) => {
        onClose?.(ev);

        const wasManual = manualCloseRef.current;
        socketRef.current = null;

        if (!autoReconnect || wasManual) {
          setStatus("closed");
          return;
        }

        // Автовосстановление соединения
        setStatus("reconnecting");

        const attempt = reconnectAttemptsRef.current + 1;
        reconnectAttemptsRef.current = attempt;

        const delay = Math.min(
          reconnectInitialDelayMs * Math.pow(2, attempt - 1),
          reconnectMaxDelayMs
        );

        reconnectTimeoutRef.current = window.setTimeout(() => {
          connect();
        }, delay);
      };
    } catch (e) {
      // Если сразу не удалось создать сокет
      setStatus("closed");
    }
  };

  useEffect(() => {
    if (!url) {
      setStatus("closed");
      return;
    }

    connect();

    return () => {
      // При размонтировании отключаем автопереподключение
      manualCloseRef.current = true;
      cleanup();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url]);

  const send = (data: string | object | ArrayBuffer | Blob) => {
    const ws = socketRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;

    if (typeof data === "string" || data instanceof Blob || data instanceof ArrayBuffer) {
      ws.send(data);
    } else {
      ws.send(JSON.stringify(data));
    }
  };

  const close = () => {
    manualCloseRef.current = true;
    cleanup();
    setStatus("closed");
  };

  return {
    status,
    lastMessage,
    send,
    close,
  };
}
