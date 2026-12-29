import { get } from "./clients";

export interface HealthResponse {
  status?: "ok" | "error";
  db_status?: "ok" | "error";
  ok?: boolean;
  db_ok?: boolean;
  message?: string;
  detail?: string;
  [key: string]: any;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return await get<HealthResponse>("/health");
}
