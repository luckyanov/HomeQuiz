// src/api/uploads.ts
import { request } from "./clients";

/**
 * Загрузить файл на сервер. Возвращает объект с полем url,
 * которое указывает на загруженную картинку (например, "/static/uploads/abc.png").
 *
 * @param file Файл изображения, выбранный пользователем
 */
export async function uploadFile(file: File): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("file", file);
  // эндпойнт /admin/upload возвращает { url: string }
  return await request<{ url: string }>({
    method: "POST",
    path: "/admin/upload",
    body: formData,
  });
}
