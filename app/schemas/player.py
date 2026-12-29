# app/schemas/player.py
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class PlayerBase(BaseModel):
    display_name: str
    color: Optional[str] = None          # цвет команды (например, "#FFAA00")
    avatar_url: Optional[str] = None     # URL или относительный путь к аватарке


class PlayerCreateSchema(PlayerBase):
    """
    Запрос на создание игрока (или команды).
    device_id – опционально, для привязки к устройству.
    """
    device_id: Optional[str] = None


class PlayerSchema(PlayerBase):
    """
    Полная инфа об игроке, отдаётся наружу.
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
