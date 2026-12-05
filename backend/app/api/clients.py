"""Клиенты и сегменты."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..models import CartItem, Customer, Order
from ..services import cart as cart_svc
from ..services import segments
from . import serializers as S
from .deps import Admin

router = APIRouter(prefix="/api/clients", dependencies=[Admin])

SORTS = {"spent": Customer.total_spent.desc(), "orders": Customer.orders_count.desc(),
         "recent": Customer.created_at.desc(), "last_order": Customer.last_order_at.desc()}


@router.get("")
async def list_clients(segment: str = "all", q: str = "", sort: str = "spent", page: int = 1, per_page: int = 50,
                       session: AsyncSession = Depends(get_session)) -> dict:
    query = segments.query(segment, include_blocked=(segment == "all"))
    if q.strip():
        conds = []
        for v in {q.strip(), q.strip().lower(), q.strip().capitalize()}:
            conds += [Customer.first_name.ilike(f"%{v}%"), Customer.last_name.ilike(f"%{v}%"),
                      Customer.username.ilike(f"%{v}%"), Customer.phone.ilike(f"%{v}%")]
        query = query.where(or_(*conds))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    per_page = max(1, min(per_page, 200))
    rows = (await session.execute(query.order_by(SORTS.get(sort, SORTS["spent"]), Customer.id.desc())
                                  .offset((page - 1) * per_page).limit(per_page))).scalars()
    return {"items": [S.customer(c) for c in rows], "total": int(total or 0),
            "segments": [{"key": k, "title": t} for k, t in segments.SEGMENTS.items()],
            "counts": await segments.counts(session)}


@router.get("/{cid}")
async def get_client(cid: int, session: AsyncSession = Depends(get_session)) -> dict:
    c = await session.get(Customer, cid)
    if not c:
        raise HTTPException(404, "Клиент не найден")
    orders = (await session.execute(select(Order).where(Order.customer_id == cid).order_by(Order.id.desc())
                                    .limit(50))).scalars()
    cart = await cart_svc.lines(session, c)
    return {**S.customer(c), "orders": [S.order(o) for o in orders],
            "cart": [{"title": ln.title, "qty": ln.item.qty, "price": ln.variant.price} for ln in cart]}


class NoteIn(BaseModel):
    note: str = Field("", max_length=2000)


@router.patch("/{cid}")
async def patch_client(cid: int, body: NoteIn, session: AsyncSession = Depends(get_session)) -> dict:
    c = await session.get(Customer, cid)
    if not c:
        raise HTTPException(404, "Клиент не найден")
    c.note = body.note
    return S.customer(c)


_ = CartItem
