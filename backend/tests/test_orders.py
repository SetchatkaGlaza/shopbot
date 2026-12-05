"""Заказы: бронь товара, оплата, статусы, снятие брони, напоминания."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import session_scope
from app.models import CartItem, Customer, Order, Promo, Variant, utcnow
from app.services import cart as cart_svc
from app.services import orders as order_svc
from app.services import scheduler

from .conftest import BUYER, Chat

DATA = {"delivery_type": "courier", "delivery_date": "2030-01-01", "delivery_slot": "10:00–12:00",
        "address": "ул. Мира, 1", "recipient_name": "Аня", "phone": "+7 900 123-45-67"}


async def _customer(s, tg=BUYER) -> Customer:
    c = (await s.execute(select(Customer).where(Customer.tg_id == tg))).scalar_one_or_none()
    if not c:
        c = Customer(tg_id=tg, first_name="Анна")
        s.add(c)
        await s.flush()
    return c


async def _order(shop, qty=1, promo="") -> int:
    async with session_scope() as s:
        c = await _customer(s)
        ok, _ = await cart_svc.add(s, c, shop["peony15"], qty)
        assert ok
        o = await order_svc.create_from_cart(s, c, {**DATA, "promo_code": promo})
        return o.id


async def test_order_reserves_stock_and_clears_cart(shop):
    oid = await _order(shop, 2)
    async with session_scope() as s:
        v = await s.get(Variant, shop["peony15"])
        assert (v.stock, v.reserved, v.free) == (2, 2, 0)
        o = await s.get(Order, oid)
        assert o.number == 1000 + oid and o.status == "new" and o.reserved_until is not None
        assert o.total == 2 * 449000  # 8 980 ₽: доставка бесплатная от 5 000 ₽
        assert not (await s.execute(select(CartItem))).scalars().all()


async def test_cannot_add_more_than_free_stock(shop):
    await _order(shop, 2)
    async with session_scope() as s:
        c = await _customer(s, 555)
        ok, msg = await cart_svc.add(s, c, shop["peony15"], 1)
        assert not ok and "закончил" in msg.lower() or "налич" in msg.lower()


async def test_empty_cart_error(shop):
    async with session_scope() as s:
        c = await _customer(s)
        with pytest.raises(order_svc.OrderError):
            await order_svc.create_from_cart(s, c, DATA)


async def test_mark_paid_is_idempotent(shop):
    oid = await _order(shop, 1, promo="PION10")
    async with session_scope() as s:
        o = await s.get(Order, oid)
        assert await order_svc.mark_paid(s, o, "telegram", "ch1")
        assert not await order_svc.mark_paid(s, o, "telegram", "ch1")
        v = await s.get(Variant, shop["peony15"])
        assert (v.stock, v.reserved) == (1, 0)
        c = await s.get(Customer, o.customer_id)
        assert c.orders_count == 1 and c.total_spent == o.total
        promo = (await s.execute(select(Promo).where(Promo.code == "PION10"))).scalar_one()
        assert promo.used_count == 1


@pytest.mark.parametrize("path,ok", [
    (["paid", "assembling", "courier", "done"], True),
    (["paid", "done"], True),
    (["assembling"], False),        # нельзя собирать неоплаченный заказ
    (["paid", "done", "new"], False),
])
async def test_status_transitions(shop, path, ok):
    oid = await _order(shop)
    async with session_scope() as s:
        o = await s.get(Order, oid)
        try:
            for st in path:
                await order_svc.set_status(s, o, st)
            assert ok
        except order_svc.OrderError:
            assert not ok


async def test_cancel_paid_order_returns_stock(shop):
    oid = await _order(shop)
    async with session_scope() as s:
        o = await s.get(Order, oid)
        await order_svc.mark_paid(s, o, "demo")
        await order_svc.set_status(s, o, "cancelled")
        v = await s.get(Variant, shop["peony15"])
        assert (v.stock, v.reserved) == (2, 0)


async def test_expire_releases_and_returns_to_cart(shop):
    oid = await _order(shop, 2)
    async with session_scope() as s:
        o = await s.get(Order, oid)
        assert await order_svc.expire(s, o)
        v = await s.get(Variant, shop["peony15"])
        assert v.reserved == 0 and o.status == "cancelled"
        cart = (await s.execute(select(CartItem))).scalars().all()
        assert [(ci.variant_id, ci.qty) for ci in cart] == [(shop["peony15"], 2)]


async def test_late_payment_restores_cancelled_order(shop):
    oid = await _order(shop)
    async with session_scope() as s:
        o = await s.get(Order, oid)
        await order_svc.expire(s, o)
        assert await order_svc.mark_paid(s, o, "yookassa", "p1")
        v = await s.get(Variant, shop["peony15"])
        assert o.status == "paid" and (v.stock, v.reserved) == (1, 0)


async def test_scheduler_reminds_then_expires(shop, buyer: Chat):
    oid = await _order(shop)
    async with session_scope() as s:
        o = await s.get(Order, oid)
        o.created_at = utcnow() - timedelta(minutes=settings.payment_reminder_min + 1)
    assert (await scheduler.tick()) == {"reminded": 1, "expired": 0}
    assert (await scheduler.tick())["reminded"] == 0  # второй раз не напоминаем
    assert buyer.has("Напоминаем") or buyer.has("оплат")
    async with session_scope() as s:
        o = await s.get(Order, oid)
        o.reserved_until = utcnow() - timedelta(seconds=1)
    assert (await scheduler.tick())["expired"] == 1
    assert len(buyer.bot_texts()) >= 2
