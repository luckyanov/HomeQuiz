// src/api/clients.ts

import { emitApiError, type ApiErrorEvent } from "./errors";

/**
 * Базовый URL API.
 * Можно переопределить через VITE_API_BASE_URL.
 */
export const API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";



/**
 * Общие опции для любого запроса.
 */
export interface RequestOptions {
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  /**
   * Путь относительно API_BASE_URL, например: "/quizzes/1"
   */
  path: string;
  /**
   * Тело запроса:
   * - обычный объект → будет отправлен как JSON
   * - FormData → будет отправлен как multipart/form-data
   */
  body?: unknown;
  /**
   * Query-параметры, будут добавлены к URL.
   */
  query?: Record<string, string | number | boolean | undefined>;
  /**
   * Дополнительные заголовки.
   */
  headers?: Record<string, string>;
}

/**
 * Утилита для сборки полного URL с query-параметрами.
 */
function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const url = new URL(path, API_BASE_URL);

  if (query) {
    Object.entries(query).forEach(([key, value]) => {
      if (value === undefined || value === null) return;
      url.searchParams.set(key, String(value));
    });
  }

  return url.toString();
}

/**
 * Попытка извлечь человекочитаемое сообщение об ошибке из ответа сервера.
 */
function extractErrorMessage(response: Response, data: any): string {
  const statusPart = `HTTP ${response.status}`;
  const detail = Array.isArray(data?.detail) ? data.detail[0]?.msg : data?.detail;
  const message = [data, detail, data?.message, data?.error].find(
    value => typeof value === "string" && value.trim()
  );
  return message ? `${statusPart}: ${message}` : statusPart;
}

/**
 * Определение, можно ли ошибку считать "проблемой с БД".
 * Подстрой под свои коды/формат, если на бэке есть спец-поле.
 */
function isDbUnavailable(response: Response, body?: any): boolean {
  if (response.status === 503) return true;

  if (!body) return false;

  if (
    typeof body === "object" &&
    (body.code === "db_unavailable" ||
      body.error === "db_unavailable" ||
      body.detail === "Database is not available")
  ) {
    return true;
  }

  return false;
}

/**
 * Универсальная функция запроса к API.
 * Используется через обёртки get/post/put.
 */
export async function request<T>(options: RequestOptions): Promise<T> {
  const { method, path, body, query, headers } = options;

  const url = buildUrl(path, query);

  const init: RequestInit = {
    method,
    headers: {
      ...headers,
    },
  };


  let responseJson: any = undefined;

  try {
    if (body instanceof FormData) {
      // Для FormData заголовок Content-Type выставит сам браузер
      init.body = body;
    } else if (body !== undefined && body !== null) {
      init.headers = {
        "Content-Type": "application/json",
        ...init.headers,
      };
      init.body = JSON.stringify(body);
    }

    const response = await fetch(url, init);

    // Пытаемся распарсить тело как JSON, если оно есть
    const contentType = response.headers.get("Content-Type") ?? "";
    if (contentType.includes("application/json")) {
      try {
        responseJson = await response.json();
      } catch {
        responseJson = undefined;
      }
    }

    if (!response.ok) {
      const message = extractErrorMessage(response, responseJson);
      const dbUnavailable = isDbUnavailable(response, responseJson);

      const event: ApiErrorEvent = {
        message,
        status: response.status,
        isNetworkError: false,
        dbUnavailable,
      };

      emitApiError(event);
      throw new Error(message);
    }

    // Если JSON уже распарсили — используем его
    if (responseJson !== undefined) {
      return responseJson as T;
    }


    // Если тела нет — как минимум не падаем
    return undefined as unknown as T;
  } catch (error: any) {
    // Network-level ошибка (нет соединения, CORS, таймаут и т.п.)
    if (error instanceof TypeError || error?.message === "Failed to fetch") {
      const event: ApiErrorEvent = {
        message: "Не удалось связаться с сервером. Проверь подключение.",
        isNetworkError: true,
      };
      emitApiError(event);
    }

    throw error;
  }
}

/**
 * Обёртка для GET-запроса.
 */
export function get<T>(
  path: string,
  options?: Omit<RequestOptions, "method" | "path">
): Promise<T> {
  return request<T>({
    method: "GET",
    path,
    ...options,
  });
}

/**
 * Обёртка для POST-запроса.
 */
export function post<T>(
  path: string,
  body?: RequestOptions["body"],
  options?: Omit<RequestOptions, "method" | "path" | "body">
): Promise<T> {
  return request<T>({
    method: "POST",
    path,
    body,
    ...options,
  });
}

/**
 * Обёртка для PUT-запроса.
 */
export function put<T>(
  path: string,
  body?: RequestOptions["body"],
  options?: Omit<RequestOptions, "method" | "path" | "body">
): Promise<T> {
  return request<T>({
    method: "PUT",
    path,
    body,
    ...options,
  });
}

/**
 * Обёртка для DELETE-запроса.
 */
export function del<T>(
  path: string,
  query?: RequestOptions["query"]
): Promise<T> {
  return request<T>({ method: "DELETE", path, query });
}
