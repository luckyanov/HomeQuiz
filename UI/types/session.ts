export type SessionStatus = "waiting" | "running" | "paused" | "finished";

export interface SessionInfo {
  id: number;
  quiz_id: number;
  created_at: string;
  status: SessionStatus | string;
  current_round_index: number;
  current_question_index: number;
}

export type SessionSummary = SessionInfo;
export type SessionDetails = SessionInfo;

export interface SessionClient {
  player_id: number;
  display_name: string;
  score: number;
  is_online: boolean;
  color?: string | null;
  avatar_url?: string | null;
  device_id?: string | null;
}
