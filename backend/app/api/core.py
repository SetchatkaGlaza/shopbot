"""Вход, сведения для бокового меню, дашборд."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..bot import runtime
from ..config import settings
from ..db import get_session
from ..models import Customer, Order
from ..services import shop_settings, stats
from .deps import Admin, check_password, make_token

router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    login: str
    password: str


@router.post("/auth/login")
async def login(body: LoginIn) -> dict:
    if not check_password(body.login.strip(), body.password):
        raise HTTPException(401, "Неверный логин или пароль")
    return {"token": make_token(body.login.strip()), "login": body.login.strip()}


@router.get("/health")
async def health() -> dict:
    return {"ok": True, "bot": runtime.status.get("mode")}


@router.get("/meta", dependencies=[Admin])
async def meta(session: AsyncSession = Depends(get_session)) -> dict:
    shop = await shop_settings.get(session, "shop")
    new_orders = await session.scalar(select(func.count(Order.id)).where(Order.status == "paid"))
    subs = await session.scalar(select(func.count(Customer.id)).where(Customer.blocked.is_(False)))
    last_id = await session.scalar(select(func.max(Order.id)))
    return {
        "shop": shop,
        "bot": {**runtime.status, "username": runtime.status.get("username") or settings.bot_username},
        "emulator": settings.emulator,
        "payments": {"telegram": bool(settings.payments_provider_token) or settings.emulator,
                     "yookassa": settings.yookassa_enabled,
                     "demo": not settings.yookassa_enabled and not settings.payments_provider_token},
        "badges": {"orders": int(new_orders or 0)},
        "subscribers": int(subs or 0),
        "last_order_id": int(last_id or 0),
        "default_password": settings.admin_password == "admin123",
    }


@router.get("/stats", dependencies=[Admin])
async def dashboard(days: int = 30, session: AsyncSession = Depends(get_session)) -> dict:
    days = max(7, min(days, 365))
    return await stats.summary(session, days)
