"""Заказы в админке: канбан, список, карточка, смена статуса, заметка, Excel."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..bot import notify
from ..db import get_session
from ..models import ACTIVE_STATUSES, Customer, Order, utcnow
from ..services import excel
from ..services import orders as order_svc
from ..utils import now_local
from . import serializers as S
from .deps import Admin

router = APIRouter(prefix="/api/orders", dependencies=[Admin])


def _filtered(scope: str, status: str, q: str):
    query = select(Order).join(Customer, Order.customer_id == Customer.id)
    today = now_local().date()
    if scope == "today":
        query = query.where(Order.delivery_date == today.isoformat())
    elif scope == "tomorrow":
        query = query.where(Order.delivery_date == (today + timedelta(days=1)).isoformat())
    elif scope == "active":
        query = query.where(Order.status.in_(ACTIVE_STATUSES))
    if status:
        query = query.where(Order.status.in_(status.split(",")))
    q = q.strip()
    if q:
        digits = "".join(ch for ch in q if ch.isdigit())
        conds = []
        # SQLite сравнивает кириллицу без учёта регистра только для точного совпадения, поэтому пробуем варианты
        for v in {q, q.lower(), q.capitalize()}:
            conds += [Customer.first_name.ilike(f"%{v}%"), Customer.last_name.ilike(f"%{v}%"),
                      Customer.username.ilike(f"%{v}%"), Order.recipient_name.ilike(f"%{v}%"),
                      Order.address.ilike(f"%{v}%")]
        if digits:
            conds.append(Order.phone.ilike(f"%{digits[-4:]}%") if len(digits) >= 4 else Order.id == -1)
            if digits.isdigit() and int(digits) > 1000:
                conds.append(Order.id == int(digits) - 1000)
        query = query.where(or_(*conds))
    return query


@router.get("")
async def list_orders(scope: str = "active", status: str = "", q: str = "", page: int = 1, per_page: int = 50,
                      session: AsyncSession = Depends(get_session)) -> dict:
    query = _filtered(scope, status, q)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    per_page = max(1, min(per_page, 500))
    rows = (await session.execute(query.order_by(Order.id.desc()).offset((page - 1) * per_page).limit(per_page))
            ).scalars()
    today = now_local().date()
    counts = {}
    for key, d in (("today", today), ("tomorrow", today + timedelta(days=1))):
        counts[key] = int(await session.scalar(select(func.count(Order.id)).where(
            Order.delivery_date == d.isoformat(), Order.status != "cancelled")) or 0)
    counts["active"] = await order_svc.active_count(session)
    return {"items": [S.order(o) for o in rows], "total": int(total or 0), "counts": counts}


@router.get("/kanban")
async def kanban(scope: str = "active", q: str = "", session: AsyncSession = Depends(get_session)) -> dict:
    """Активные заказы + выполненные за последние 2 дня."""
    query = _filtered(scope, "", q)
    edge = utcnow() - timedelta(days=2)
    if scope == "active":
        query = select(Order).join(Customer, Order.customer_id == Customer.id).where(
            or_(Order.status.in_(ACTIVE_STATUSES), (Order.status == "done") & (Order.updated_at >= edge)))
        if q.strip():
            sub = _filtered("all", "", q).with_only_columns(Order.id)
            query = query.where(Order.id.in_(sub))
    rows = list((await session.execute(query.order_by(Order.delivery_date, Order.delivery_slot, Order.id))).scalars())
    cols = {s: [] for s in ("new", "paid", "assembling", "courier", "done")}
    for o in rows:
        if o.status in cols:
            cols[o.status].append(S.order(o))
    cols["done"] = sorted(cols["done"], key=lambda x: x["updated_at"] or "", reverse=True)[:30]
    return {"columns": cols}


@router.get("/updates")
async def updates(since_id: int = 0, session: AsyncSession = Depends(get_session)) -> dict:
    """Для обновления без перезагрузки: новые и изменённые заказы."""
    rows = list((await session.execute(select(Order).where(Order.id > since_id).order_by(Order.id))).scalars())
    return {"items": [S.order(o) for o in rows],
            "last_id": rows[-1].id if rows else since_id}


@router.get("/export")
async def export(scope: str = "all", status: str = "", q: str = "",
                 session: AsyncSession = Depends(get_session)) -> Response:
    rows = list((await session.execute(_filtered(scope, status, q).order_by(Order.id.desc()).limit(10000))).scalars())
    data = await excel.export_orders(session, rows)
    stamp = now_local().strftime("%Y-%m-%d")
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="orders-{stamp}.xlsx"'})


@router.get("/{oid}")
async def get_order(oid: int, session: AsyncSession = Depends(get_session)) -> dict:
    o = await session.get(Order, oid)
    if not o:
        raise HTTPException(404, "Заказ не найден")
    return S.order(o, full=True)


class StatusIn(BaseModel):
    status: str
    note: str = Field("", max_length=300)
    notify: bool = True


@router.post("/{oid}/status")
async def change_status(oid: int, body: StatusIn, session: AsyncSession = Depends(get_session)) -> dict:
    o = await session.get(Order, oid)
    if not o:
        raise HTTPException(404, "Заказ не найден")
    try:
        changed = await order_svc.set_status(session, o, body.status, by="admin", note=body.note)
    except order_svc.OrderError as e:
        raise HTTPException(400, str(e)) from None
    if changed:
        if o.status == "paid":
            await notify.order_paid(session, o)
        elif body.notify:
            await notify.status_changed(session, o)
        else:
            await notify.owner_card(session, o)
    await session.flush()
    await session.refresh(o)
    return S.order(o, full=True)


class NoteIn(BaseModel):
    manager_note: str = Field("", max_length=2000)


@router.patch("/{oid}")
async def patch_order(oid: int, body: NoteIn, session: AsyncSession = Depends(get_session)) -> dict:
    o = await session.get(Order, oid)
    if not o:
        raise HTTPException(404, "Заказ не найден")
    o.manager_note = body.manager_note
    return S.order(o, full=True)
