"""Тексты бота, доставка и контакты магазина."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..services import shop_settings
from .deps import Admin

router = APIRouter(prefix="/api/settings", dependencies=[Admin])
KEYS = ("shop", "texts", "delivery")


@router.get("")
async def get_all(session: AsyncSession = Depends(get_session)) -> dict:
    out = {k: await shop_settings.get(session, k) for k in KEYS}
    out["text_titles"] = shop_settings.TEXT_TITLES
    out["defaults"] = {"texts": shop_settings.DEFAULTS["texts"]}
    return out


def _validate_delivery(v: dict) -> dict:
    for key in ("courier_price", "free_from", "express_price", "min_order"):
        if key in v:
            try:
                v[key] = max(0, int(v[key] or 0))
            except (TypeError, ValueError):
                raise HTTPException(400, f"{key}: нужно число") from None
    if "slots" in v:
        slots = [str(s).strip() for s in v["slots"] if str(s).strip()]
        if not slots:
            raise HTTPException(400, "Нужен хотя бы один интервал доставки")
        v["slots"] = slots[:12]
    if "days_ahead" in v:
        v["days_ahead"] = max(1, min(int(v["days_ahead"] or 1), 14))
    if "express_until_hour" in v:
        v["express_until_hour"] = max(0, min(int(v["express_until_hour"] or 0), 24))
    return v


@router.put("/{key}")
async def put(key: str, value: dict, session: AsyncSession = Depends(get_session)) -> dict:
    if key not in KEYS:
        raise HTTPException(404, "Неизвестный раздел настроек")
    if key == "delivery":
        value = _validate_delivery(dict(value))
    if key == "texts":
        value = {k: str(v)[:2000] for k, v in value.items() if str(v).strip()}
    return await shop_settings.put(session, key, value)
