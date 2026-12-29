import { post } from "./clients";

export interface UploadAvatarResponse {
  avatar_url: string;
}

export function uploadPlayerAvatar(
  playerId: number,
  file: File
): Promise<UploadAvatarResponse> {
  const formData = new FormData();
  formData.append("file", file);

  // POST /players/{player_id}/avatar (multipart/form-data)
  return post<UploadAvatarResponse>(
    `/players/${playerId}/avatar`,
    formData
  );
}
