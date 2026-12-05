"""Жизненный цикл заказа: создание с резервом, оплата, смена статусов, снятие брони."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models import (
    ACTIVE_STATUSES, ORDER_STATUSES, CartItem, Customer, Order, OrderEvent, OrderItem, Promo, Variant, utcnow,
)
from . import cart as cart_svc
from . import shop_settings


class OrderError(Exception):
    pass


# Какие переходы разрешены (админка позволяет «перепрыгивать» вперёд и откатывать на шаг назад)
ALLOWED = {
    "new": {"paid", "cancelled"},
    "paid": {"assembling", "courier", "done", "cancelled"},
    "assembling": {"paid", "courier", "done", "cancelled"},
    "courier": {"assembling", "done", "cancelled"},
    "done": {"courier"},
    "cancelled": set(),
}


async def get_order(session: AsyncSession, order_id: int) -> Order | None:
    return await session.get(Order, order_id)


async def create_from_cart(session: AsyncSession, customer: Customer, data: dict) -> Order:
    """data: delivery_type, delivery_date, delivery_slot, address, recipient_name, phone, card_text, promo_code."""
    lines, t = await cart_svc.totals(session, customer, data.get("promo_code", ""), data.get("delivery_type"))
    if not lines:
        raise OrderError("Корзина пустая")
    dset = await shop_settings.get(session, "delivery")
    if dset.get("min_order") and t.items_total < int(dset["min_order"]):
        raise OrderError("Сумма заказа меньше минимальной")
    for ln in lines:
        v = ln.variant
        if v.stock is not None and ln.item.qty > v.free:
            raise OrderError(f"«{ln.title}»: в наличии только {v.free} шт.")
    order = Order(
        customer_id=customer.id,
        status="new",
        delivery_type=data.get("delivery_type") or "pickup",
        delivery_date=data.get("delivery_date") or "",
        delivery_slot=data.get("delivery_slot") or "",
        address=(data.get("address") or "")[:300],
        recipient_name=(data.get("recipient_name") or "")[:128],
        phone=data.get("phone") or customer.phone,
        card_text=(data.get("card_text") or "")[:500],
        items_total=t.items_total,
        discount=t.discount,
        delivery_price=t.delivery_price,
        total=t.total,
        promo_code=t.promo_code,
        source=customer.source,
        reserved_until=utcnow() + timedelta(minutes=settings.payment_timeout_min),
    )
    for ln in lines:
        order.items.append(OrderItem(
            product_id=ln.product.id, variant_id=ln.variant.id, title=ln.title,
            photo=(ln.product.photos or [""])[0], price=ln.variant.price, qty=ln.item.qty,
        ))
        if ln.variant.stock is not None:
            ln.variant.reserved += ln.item.qty
    order.events.append(OrderEvent(status="new", by="bot", note="Заказ оформлен в боте"))
    session.add(order)
    if data.get("phone"):
        customer.phone = data["phone"]
    await cart_svc.clear(session, customer)
    await cart_svc.track(session, customer.tg_id, "checkout", "")
    await session.flush()
    return order


async def _release(session: AsyncSession, order: Order) -> None:
    for it in order.items:
        if it.variant_id:
            v = await session.get(Variant, it.variant_id)
            if v and v.stock is not None:
                v.reserved = max(0, v.reserved - it.qty)


async def _return_stock(session: AsyncSession, order: Order) -> None:
    for it in order.items:
        if it.variant_id:
            v = await session.get(Variant, it.variant_id)
            if v and v.stock is not None:
                v.stock += it.qty


async def mark_paid(
    session: AsyncSession, order: Order, method: str, payment_id: str = "", by: str = "payment"
) -> bool:
    """Отмечает заказ оплаченным. Повторный вызов ничего не меняет (идемпотентно)."""
    if order.paid_at is not None:
        return False
    if order.status == "cancelled":
        # оплата пришла после снятия брони: восстанавливаем заказ, если товар ещё есть
        for it in order.items:
            v = await session.get(Variant, it.variant_id) if it.variant_id else None
            if v and v.stock is not None:
                v.reserved += it.qty
    order.paid_at = utcnow()
    order.payment_method = method
    if payment_id:
        order.payment_id = payment_id
    order.status = "paid"
    order.reserved_until = None
    for it in order.items:
        v = await session.get(Variant, it.variant_id) if it.variant_id else None
        if v and v.stock is not None:
            v.reserved = max(0, v.reserved - it.qty)
            v.stock = max(0, v.stock - it.qty)
    if order.promo_code:
        promo = (await session.execute(select(Promo).where(Promo.code == order.promo_code))).scalar_one_or_none()
        if promo:
            promo.used_count += 1
    c = await session.get(Customer, order.customer_id)
    if c:
        c.orders_count += 1
        c.total_spent += order.total
        c.last_order_at = order.paid_at
        await cart_svc.track(session, c.tg_id, "paid", str(order.id))
    titles = {"telegram": "Оплата в Telegram", "yookassa": "ЮKassa", "demo": "Демо-оплата", "sbp": "СБП"}
    order.events.append(OrderEvent(status="paid", by=by, note=titles.get(method, method)))
    await session.flush()
    return True


async def set_status(session: AsyncSession, order: Order, status: str, by: str = "admin", note: str = "") -> bool:
    if status not in ORDER_STATUSES:
        raise OrderError("Неизвестный статус")
    if status == order.status:
        return False
    if status == "paid" and order.paid_at is None:
        # ручная отметка об оплате (например, оплатили переводом)
        await mark_paid(session, order, "manual", by=by)
        return True
    if status not in ALLOWED.get(order.status, set()):
        raise OrderError("Такой переход статуса недоступен")
    if status == "cancelled":
        if order.paid_at is None:
            await _release(session, order)
        elif order.status != "done":
            await _return_stock(session, order)
        order.reserved_until = None
    order.status = status
    order.events.append(OrderEvent(status=status, by=by, note=note[:300]))
    await session.flush()
    return True


async def expire(session: AsyncSession, order: Order) -> bool:
    """Снимает бронь с неоплаченного заказа и возвращает товары в корзину покупателя."""
    if order.status != "new" or order.paid_at is not None:
        return False
    await _release(session, order)
    order.status = "cancelled"
    order.reserved_until = None
    order.events.append(OrderEvent(status="cancelled", by="system", note="Бронь снята: оплата не пришла"))
    existing = {
        ci.variant_id for ci in (await session.execute(
            select(CartItem).where(CartItem.customer_id == order.customer_id)
        )).scalars()
    }
    for it in order.items:
        if it.variant_id and it.variant_id not in existing:
            session.add(CartItem(customer_id=order.customer_id, variant_id=it.variant_id, qty=it.qty))
    await session.flush()
    return True


async def due_reminders(session: AsyncSession) -> list[Order]:
    edge = utcnow() - timedelta(minutes=settings.payment_reminder_min)
    return list((await session.execute(
        select(Order).where(Order.status == "new", Order.reminder_sent.is_(False), Order.created_at <= edge,
                            Order.reserved_until.is_not(None))
    )).scalars())


async def due_expired(session: AsyncSession) -> list[Order]:
    return list((await session.execute(
        select(Order).where(Order.status == "new", Order.reserved_until.is_not(None),
                            Order.reserved_until <= utcnow())
    )).scalars())


async def active_count(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count(Order.id)).where(Order.status.in_(ACTIVE_STATUSES))) or 0)
