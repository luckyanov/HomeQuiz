from __future__ import annotations

from typing import List

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    Query,
    UploadFile,
    File,
)
from sqlalchemy.orm import Session

from pathlib import Path
import io

from PIL import Image

from app.models import Player
from app.config import get_settings
from app.db import get_db
from app.services import PlayerService, SessionService
from app.schemas import PlayerCreateSchema, PlayerSchema, SessionPlayerSchema

router = APIRouter(
    prefix="/players",
    tags=["players"],
)

settings = get_settings()


@router.post("/", response_model=PlayerSchema, status_code=status.HTTP_201_CREATED)
def create_player(
    payload: PlayerCreateSchema,
    db: Session = Depends(get_db),
):
    """
    Создать игрока.
    В будущем сюда можно будет добавить авторизацию, проверку device_id и т.д.
    """
    service = PlayerService(db)
    player = service.create_player(
        display_name=payload.display_name,
        device_id=payload.device_id, color=payload.color, avatar_url=payload.avatar_url,
    )
    return PlayerSchema.model_validate(player)


@router.get("/", response_model=List[PlayerSchema])
def list_players(db: Session = Depends(get_db)):
    """
    Список всех игроков (для админки/отладки).
    """
    service = PlayerService(db)
    players = service.list_players()
    return [PlayerSchema.model_validate(p) for p in players]


@router.get("/{player_id}", response_model=PlayerSchema)
def get_player(
    player_id: int,
    db: Session = Depends(get_db),
):
    """
    Получить игрока по id.
    """
    service = PlayerService(db)
    player = service.get_player(player_id)
    if not player:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not found",
        )
    return PlayerSchema.model_validate(player)


@router.post("/join-session", response_model=SessionPlayerSchema)
async def join_session(
    session_id: int = Query(..., description="ID игровой сессии"),
    player_id: int = Query(..., description="ID игрока"),
    db: Session = Depends(get_db),
):
    """
    Добавить игрока в сессию.

    В реальном приложении ты, скорее всего, будешь делать это
    через WebSocket (по HELLO), но REST тоже полезен:
    - для админки;
    - для отладки.
    """
    session_service = SessionService(db)

    # проверим, что сессия существует
    session = session_service.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # и что игрок существует
    player_service = PlayerService(db)
    player = player_service.get_player(player_id)
    if not player:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not found",
        )

    sp = session_service.join_session(session_id=session_id, player_id=player_id)
    from app.runtime import manager
    online = await manager.get_online_player_ids_for_session(session_id)
    return SessionPlayerSchema(
        player_id=sp.player_id,
        display_name=player.display_name,
        score=sp.score,
        joined_at=sp.joined_at, total_score=sp.score, is_online=player_id in online,
        color=player.color, avatar_url=player.avatar_url,
    )

@router.post(
    "/{player_id}/avatar",
    response_model=PlayerSchema,
    summary="Upload or update player's avatar",
)
async def upload_player_avatar(
    player_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    # 1. Проверяем тип файла
    allowed_types = {"image/jpeg", "image/png"}
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=415,
            detail="Unsupported media type. Only JPEG and PNG are allowed.",
        )

    # 2. Читаем байты и проверяем размер (например, до 512 КБ)
    max_size_bytes = 512 * 1024
    raw_bytes = await file.read(max_size_bytes + 1)
    if len(raw_bytes) > max_size_bytes:
        raise HTTPException(
            status_code=413,
            detail="File too large. Max size is 512 KB.",
        )

    # 3. Проверяем, что игрок существует
    player = db.query(Player).filter(Player.id == player_id).first()
    if player is None:
        raise HTTPException(
            status_code=404,
            detail="Player not found.",
        )

    # 4. Открываем картинку через Pillow
    try:
        image = Image.open(io.BytesIO(raw_bytes))
        if image.width * image.height > 32000000:
            raise ValueError()
        image.load()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid image file.",
        )

    # Приводим к RGB (защита от странных режимов)
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGBA" if "A" in image.mode else "RGB")

    # 5. Валидация / ресайз:
    # Если картинка больше 800×800 по большей стороне — ужимаем до 500 по большей стороне
    w, h = image.size
    max_side = max(w, h)
    if max_side > 800:
        scale = 500 / float(max_side)
        new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
        image = image.resize(new_size, Image.LANCZOS)
        w, h = image.size
        max_side = max(w, h)

    # (опционально) делаем квадрат, если очень хочется
    # центрируем и обрезаем по меньшей стороне
    if w != h:
        min_side = min(w, h)
        left = (w - min_side) // 2
        top = (h - min_side) // 2
        right = left + min_side
        bottom = top + min_side
        image = image.crop((left, top, right, bottom))

    # 6. Формируем путь: static/avatars/{player_id}/avatar.png
    avatars_dir = Path(settings.static_dir) / "avatars" / str(player_id)
    avatars_dir.mkdir(parents=True, exist_ok=True)
    avatar_path = avatars_dir / "avatar.png"

    # Сохраняем в PNG
    image.save(avatar_path, format="PNG")

    # 7. Обновляем avatar_url в базе
    # относительный путь, как ты и планировал: "avatars/{player_id}/avatar.png"
    relative_path = f"/static/avatars/{player_id}/avatar.png"
    player.avatar_url = relative_path

    db.add(player)
    db.commit()
    db.refresh(player)

    # 8. Возвращаем PlayerSchema
    return PlayerSchema.model_validate(player)
