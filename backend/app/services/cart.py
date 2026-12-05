"""Покупатели и корзина."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models import CartItem, Customer, Event, Product, Variant, utcnow
from . import pricing, shop_settings


async def track(session: AsyncSession, tg_id: int, kind: str, ref: str = "") -> None:
    session.add(Event(tg_id=tg_id, kind=kind, ref=str(ref)[:64]))


async def get_or_create_customer(session: AsyncSession, user, source: str = "") -> tuple[Customer, bool]:
    """user: aiogram User (или объект с id, username, first_name, last_name)."""
    c = (await session.execute(select(Customer).where(Customer.tg_id == user.id))).scalar_one_or_none()
    created = False
    if c is None:
        c = Customer(tg_id=user.id, source=source[:64])
        session.add(c)
        created = True
    c.username = (getattr(user, "username", None) or "")[:64]
    c.first_name = (getattr(user, "first_name", None) or "")[:128]
    c.last_name = (getattr(user, "last_name", None) or "")[:128]
    c.last_seen = utcnow()
    c.blocked = False
    if source and not c.source:
        c.source = source[:64]
    await session.flush()
    return c, created


@dataclass
class CartLine:
    item: CartItem
    variant: Variant
    product: Product

    @property
    def title(self) -> str:
        v = self.variant.title
        return f"{self.product.title}, {v}" if v else self.product.title

    @property
    def sum(self) -> int:
        return self.variant.price * self.item.qty


async def lines(session: AsyncSession, customer: Customer) -> list[CartLine]:
    rows = (await session.execute(
        select(CartItem, Variant, Product)
        .join(Variant, CartItem.variant_id == Variant.id)
        .join(Product, Variant.product_id == Product.id)
        .where(CartItem.customer_id == customer.id)
        .order_by(CartItem.id)
    )).all()
    return [CartLine(i, v, p) for i, v, p in rows]


async def add(session: AsyncSession, customer: Customer, variant_id: int, qty: int = 1) -> tuple[bool, str]:
    v = await session.get(Variant, variant_id, options=[selectinload(Variant.product)])
    if not v or not v.product.is_active:
        return False, "Этого товара больше нет в продаже"
    item = (await session.execute(
        select(CartItem).where(CartItem.customer_id == customer.id, CartItem.variant_id == variant_id)
    )).scalar_one_or_none()
    want = (item.qty if item else 0) + qty
    if v.stock is not None and want > v.free:
        if v.free <= 0:
            return False, "Этот вариант закончился 😔"
        return False, f"В наличии только {v.free} шт."
    if item:
        item.qty = want
    else:
        session.add(CartItem(customer_id=customer.id, variant_id=variant_id, qty=qty))
    customer.cart_updated_at = utcnow()
    await track(session, customer.tg_id, "cart", variant_id)
    await session.flush()
    return True, "Добавили в корзину ✅"


async def change(session: AsyncSession, customer: Customer, item_id: int, delta: int) -> str:
    item = await session.get(CartItem, item_id)
    if not item or item.customer_id != customer.id:
        return "Позиция уже удалена"
    v = await session.get(Variant, item.variant_id)
    new = item.qty + delta
    if new <= 0:
        await session.delete(item)
        await session.flush()
        return "Удалили из корзины"
    if v and v.stock is not None and new > v.free:
        return f"В наличии только {v.free} шт."
    item.qty = new
    customer.cart_updated_at = utcnow()
    await session.flush()
    return ""


async def clear(session: AsyncSession, customer: Customer) -> None:
    for it in list((await session.execute(select(CartItem).where(CartItem.customer_id == customer.id))).scalars()):
        await session.delete(it)
    customer.cart_updated_at = None
    await session.flush()


async def totals(
    session: AsyncSession, customer: Customer, promo_code: str = "", delivery_type: str | None = None
) -> tuple[list[CartLine], pricing.Totals]:
    ls = await lines(session, customer)
    dset = await shop_settings.get(session, "delivery")
    items_total = sum(ln.sum for ln in ls)
    promo, err = await pricing.check_promo(session, promo_code, customer, items_total) if promo_code else (None, "")
    t = pricing.calc([(ln.variant.price, ln.item.qty) for ln in ls], dset, delivery_type, promo, err)
    return ls, t
