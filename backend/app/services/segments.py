"""Сегменты клиентов для фильтров и рассылок."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import CartItem, Customer, utcnow

VIP_FROM = 15_000_00  # 15 000 ₽ за всё время

SEGMENTS = {
    "all": "Все подписчики",
    "vip": "VIP: от 15 000 ₽",
    "regular": "Постоянные: 2+ заказа",
    "sleeping": "Уснувшие: нет заказов 60 дней",
    "abandoned": "Брошенная корзина",
    "no_orders": "Без покупок",
    "new": "Новые за 7 дней",
}


def condition(segment: str):
    now = utcnow()
    if segment == "vip":
        return Customer.total_spent >= VIP_FROM
    if segment == "regular":
        return Customer.orders_count >= 2
    if segment == "sleeping":
        return (Customer.orders_count >= 1) & (Customer.last_order_at < now - timedelta(days=60))
    if segment == "abandoned":
        return (Customer.cart_updated_at.is_not(None)) & (Customer.cart_updated_at < now - timedelta(hours=2)) & (
            exists().where(CartItem.customer_id == Customer.id)
        )
    if segment == "no_orders":
        return Customer.orders_count == 0
    if segment == "new":
        return Customer.created_at >= now - timedelta(days=7)
    return None


def query(segment: str, include_blocked: bool = False):
    q = select(Customer)
    cond = condition(segment)
    if cond is not None:
        q = q.where(cond)
    if not include_blocked:
        q = q.where(Customer.blocked.is_(False))
    return q


async def counts(session: AsyncSession) -> dict[str, int]:
    out = {}
    for key in SEGMENTS:
        q = query(key).subquery()
        out[key] = int(await session.scalar(select(func.count()).select_from(q)) or 0)
    return out


def tags(c: Customer) -> list[str]:
    now = utcnow()
    t = []
    if c.total_spent >= VIP_FROM:
        t.append("vip")
    if c.orders_count >= 2:
        t.append("regular")
    if c.orders_count >= 1 and c.last_order_at and c.last_order_at < now - timedelta(days=60):
        t.append("sleeping")
    if c.orders_count == 0:
        t.append("no_orders")
    if c.created_at >= now - timedelta(days=7):
        t.append("new")
    if c.blocked:
        t.append("blocked")
    return t
