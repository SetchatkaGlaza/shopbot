"""Промокоды и рассылки."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..bot import runtime, ui
from ..config import settings
from ..db import get_session
from ..models import Broadcast, Order, Promo
from ..services import broadcasts as bc_svc
from ..services import segments
from ..utils import local_to_utc_naive
from . import serializers as S
from .deps import Admin

router = APIRouter(prefix="/api", dependencies=[Admin])
_tasks: set[asyncio.Task] = set()


# ---------- промокоды ----------

class PromoIn(BaseModel):
    code: str = Field(min_length=3, max_length=32)
    kind: str = "percent"
    value: int = Field(gt=0)
    min_total: int = Field(0, ge=0)
    first_order_only: bool = False
    max_uses: int | None = Field(None, ge=1)
    valid_until: str | None = None  # YYYY-MM-DD, действует до конца дня
    is_active: bool = True
    description: str = Field("", max_length=200)

    @field_validator("code")
    @classmethod
    def _code(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z0-9А-ЯЁ_-]{3,32}", v):
            raise ValueError("Код: буквы, цифры, _ и -, от 3 символов, без пробелов")
        return v

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        if v not in ("percent", "fixed"):
            raise ValueError("kind: percent или fixed")
        return v


def _apply_promo(p: Promo, body: PromoIn) -> None:
    if body.kind == "percent" and body.value > 90:
        raise HTTPException(400, "Скидка в процентах не может быть больше 90%")
    p.code, p.kind, p.value, p.min_total = body.code, body.kind, body.value, body.min_total
    p.first_order_only, p.max_uses, p.is_active, p.description = (body.first_order_only, body.max_uses,
                                                                  body.is_active, body.description.strip())
    p.valid_until = local_to_utc_naive(datetime.fromisoformat(body.valid_until + "T23:59:59")) \
        if body.valid_until else None


def _promo_out(p: Promo) -> dict:
    return {**S.promo(p), "link": ui.deep_link(f"promo_{p.code}")}


@router.get("/promos")
async def list_promos(session: AsyncSession = Depends(get_session)) -> list[dict]:
    promos = list((await session.execute(select(Promo).order_by(Promo.is_active.desc(), Promo.id.desc()))).scalars())
    out = []
    for p in promos:
        d = _promo_out(p)
        rev = await session.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(
            Order.promo_code == p.code, Order.paid_at.is_not(None)))
        d["revenue"] = int(rev or 0)
        out.append(d)
    return out


@router.post("/promos")
async def create_promo(body: PromoIn, session: AsyncSession = Depends(get_session)) -> dict:
    if await session.scalar(select(Promo.id).where(Promo.code == body.code)):
        raise HTTPException(409, "Такой промокод уже есть")
    p = Promo(code=body.code, value=body.value)
    _apply_promo(p, body)
    session.add(p)
    await session.flush()
    return _promo_out(p)


@router.put("/promos/{pid}")
async def update_promo(pid: int, body: PromoIn, session: AsyncSession = Depends(get_session)) -> dict:
    p = await session.get(Promo, pid)
    if not p:
        raise HTTPException(404, "Промокод не найден")
    other = await session.scalar(select(Promo.id).where(Promo.code == body.code, Promo.id != pid))
    if other:
        raise HTTPException(409, "Такой промокод уже есть")
    _apply_promo(p, body)
    return _promo_out(p)


@router.delete("/promos/{pid}")
async def delete_promo(pid: int, session: AsyncSession = Depends(get_session)) -> dict:
    p = await session.get(Promo, pid)
    if not p:
        raise HTTPException(404, "Промокод не найден")
    if p.used_count:
        p.is_active = False
        return {"ok": True, "disabled": True}
    await session.delete(p)
    return {"ok": True, "disabled": False}


# ---------- рассылки ----------

class BroadcastIn(BaseModel):
    title: str = Field("", max_length=120)
    text: str = Field(min_length=1, max_length=4096)  # с фото Telegram пропускает только 1024
    photo: str = ""
    button_text: str = Field("", max_length=64)
    button_url: str = Field("", max_length=300)
    segment: str = "all"

    @field_validator("segment")
    @classmethod
    def _segment(cls, v: str) -> str:
        if v not in segments.SEGMENTS:
            raise ValueError("Неизвестный сегмент")
        return v

    @field_validator("button_url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        if v and not v.startswith(("https://", "http://", "tg://")):
            raise ValueError("Ссылка кнопки должна начинаться с https://")
        return v


@router.get("/broadcasts")
async def list_broadcasts(session: AsyncSession = Depends(get_session)) -> dict:
    rows = list((await session.execute(select(Broadcast).order_by(Broadcast.id.desc()))).scalars())
    for b in rows:
        await bc_svc.refresh_orders_after(session, b)
    return {"items": [S.broadcast(b) for b in rows],
            "segments": [{"key": k, "title": t} for k, t in segments.SEGMENTS.items()],
            "counts": await segments.counts(session),
            "rate": settings.broadcast_rate}


def _apply_bc(b: Broadcast, body: BroadcastIn) -> None:
    if body.photo and len(body.text) > 1024:
        raise HTTPException(400, "Подпись к фото не длиннее 1024 символов")
    b.title, b.text, b.photo = body.title.strip(), body.text, body.photo
    b.button_text, b.button_url, b.segment = body.button_text.strip(), body.button_url, body.segment


@router.post("/broadcasts")
async def create_broadcast(body: BroadcastIn, session: AsyncSession = Depends(get_session)) -> dict:
    b = Broadcast(text=body.text)
    _apply_bc(b, body)
    session.add(b)
    await session.flush()
    return S.broadcast(b)


@router.put("/broadcasts/{bid}")
async def update_broadcast(bid: int, body: BroadcastIn, session: AsyncSession = Depends(get_session)) -> dict:
    b = await session.get(Broadcast, bid)
    if not b:
        raise HTTPException(404, "Рассылка не найдена")
    if b.status != "draft":
        raise HTTPException(400, "Отправленную рассылку менять нельзя")
    _apply_bc(b, body)
    return S.broadcast(b)


@router.delete("/broadcasts/{bid}")
async def delete_broadcast(bid: int, session: AsyncSession = Depends(get_session)) -> dict:
    b = await session.get(Broadcast, bid)
    if not b:
        raise HTTPException(404, "Рассылка не найдена")
    if b.status == "sending":
        raise HTTPException(400, "Рассылка ещё идёт")
    await session.delete(b)
    return {"ok": True}


@router.post("/broadcasts/{bid}/test")
async def test_broadcast(bid: int, session: AsyncSession = Depends(get_session)) -> dict:
    """Пробная отправка владельцу, чтобы посмотреть, как сообщение выглядит в Telegram."""
    b = await session.get(Broadcast, bid)
    if not b:
        raise HTTPException(404, "Рассылка не найдена")
    if not settings.owner_id:
        raise HTTPException(400, "Укажите OWNER_CHAT_ID в .env, чтобы получать пробные сообщения")
    try:
        await bc_svc.send_one(runtime.get_bot(), settings.owner_id, b, [None])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Telegram не принял сообщение: {e}") from None
    return {"ok": True}


@router.post("/broadcasts/{bid}/send")
async def send_broadcast(bid: int, session: AsyncSession = Depends(get_session)) -> dict:
    b = await session.get(Broadcast, bid)
    if not b:
        raise HTTPException(404, "Рассылка не найдена")
    if b.status != "draft":
        raise HTTPException(400, "Рассылка уже отправлена")
    b.status = "sending"
    await session.commit()
    t = asyncio.create_task(bc_svc.run(runtime.get_bot(), bid))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return S.broadcast(b)
