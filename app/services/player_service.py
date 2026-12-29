from __future__ import annotations

from typing import Optional, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Player #, Team


class PlayerService:
    """
    Сервис для работы с игроками и командами.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # --------- Игроки ---------

    def create_player(
        self,
        display_name: str,
        device_id: str | None = None,
        team_id: int | None = None,
        color: str | None = None,
        avatar_url: str | None = None,
    ) -> Player:
        # NOTE: Player model does not currently support is_active or team_id fields.
        player = Player(
            display_name=display_name,
            device_id=device_id,
            color=color,
            avatar_url=avatar_url,
        )
        self.db.add(player)
        self.db.commit()
        self.db.refresh(player)
        return player

    def update_player_profile(
        self,
        player: Player,
        *,
        color: str | None = None,
        avatar_url: str | None = None,
    ) -> Player:
        changed = False
        if color is not None and color != player.color:
            player.color = color
            changed = True
        if avatar_url is not None and avatar_url != player.avatar_url:
            player.avatar_url = avatar_url
            changed = True

        if changed:
            self.db.add(player)
            self.db.commit()
            self.db.refresh(player)
        return player

    def get_player(self, player_id: int) -> Optional[Player]:
        stmt = select(Player).where(Player.id == player_id)
        result = self.db.execute(stmt)
        return result.scalars().first()

    def get_or_create_by_device(
        self,
        device_id: str,
        display_name: str,
    ) -> Player:
        """
        Поиск игрока по device_id, если нет — создание нового.
        Удобно для авто-логина с одного девайса.
        """
        stmt = select(Player).where(Player.device_id == device_id)
        result = self.db.execute(stmt)
        player = result.scalars().first()
        if player:
            return player
        return self.create_player(display_name=display_name, device_id=device_id)

    def list_players(self) -> List[Player]:
        stmt = select(Player).order_by(Player.id)
        result = self.db.execute(stmt)
        return list(result.scalars().all())

    # --------- Команды (на будущее) ---------
"""
    def create_team(
        self,
        name: str,
        color_hex: str | None = None,
        avatar_path: str | None = None,
    ) -> Team:
        team = Team(
            name=name,
            color_hex=color_hex,
            avatar_path=avatar_path,
        )
        self.db.add(team)
        self.db.commit()
        self.db.refresh(team)
        return team

    def get_team(self, team_id: int) -> Optional[Team]:
        stmt = select(Team).where(Team.id == team_id)
        result = self.db.execute(stmt)
        return result.scalars().first()
"""
