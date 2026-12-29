import React from "react";
import { API_BASE_URL } from "../api/clients";

interface PlayerBadgeProps {
  name: string;
  color?: string | null;
  avatarUrl?: string | null;
  size?: "sm" | "md" | "lg";
}

/**
 * Преобразует относительный путь (avatars/1/avatar.png)
 * в абсолютный URL через API_BASE_URL.
 */
function resolveAvatarUrl(avatarUrl?: string | null): string | undefined {
  if (!avatarUrl) return undefined;

  if (/^https?:\/\//.test(avatarUrl)) {
    return avatarUrl;
  }

  // Обрезаем лишние слэши и склеиваем с базой
  const base = API_BASE_URL.replace(/\/+$/, "");
  const path = avatarUrl.replace(/^\/+/, "");
  return `${base}/${path.startsWith("avatars/") ? "static/" : ""}${path}`;
}

/**
 * Инициал для аватарки — первые буквы первых двух слов.
 */
function getInitials(name: string): string {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/);
  const first = parts[0]?.[0] ?? "";
  const second = parts[1]?.[0] ?? "";
  const initials = (first + second).toUpperCase();
  if (initials) return initials;
  if (first) return first.toUpperCase();
  return "?";
}

const PlayerBadge: React.FC<PlayerBadgeProps> = ({
  name,
  color,
  avatarUrl,
  size = "md",
}) => {
  const resolvedAvatar = resolveAvatarUrl(avatarUrl);
  const initials = getInitials(name);

  const rootClass = [
    "player-badge",
    `player-badge-${size}`,
    color ? "player-badge-colored" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={rootClass}>
      <div className="player-badge-avatar">
        {resolvedAvatar ? (
          <img
            src={resolvedAvatar}
            alt={name}
            className="player-badge-avatar-img"
          />
        ) : (
          <div className="player-badge-avatar-fallback">
            <span className="player-badge-initials">{initials}</span>
          </div>
        )}
      </div>

      <div className="player-badge-body">
        <div className="player-badge-name">{name}</div>
        {color && (
          <div className="player-badge-color">
            <span
              className="player-badge-color-dot"
              style={{ backgroundColor: color }}
            />
            <span className="player-badge-color-text">{color}</span>
          </div>
        )}
      </div>
    </div>
  );
};

export default PlayerBadge;
