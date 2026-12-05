"""Загрузка картинок: уменьшаем до 1280 px и сохраняем в JPEG (Telegram принимает до 10 МБ)."""
from __future__ import annotations

import io
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError

from ..config import settings

MAX_SIDE = 1280
MAX_UPLOAD = 15 * 1024 * 1024


class MediaError(Exception):
    pass


def save_image(data: bytes, prefix: str = "img") -> str:
    if len(data) > MAX_UPLOAD:
        raise MediaError("Файл больше 15 МБ")
    try:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im)
    except (UnidentifiedImageError, OSError):
        raise MediaError("Это не похоже на картинку (подходят JPG, PNG, WEBP)") from None
    if im.mode not in ("RGB", "L"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    name = f"{prefix}_{uuid.uuid4().hex[:12]}.jpg"
    im.convert("RGB").save(settings.media_dir / name, "JPEG", quality=85, optimize=True, progressive=True)
    return name
