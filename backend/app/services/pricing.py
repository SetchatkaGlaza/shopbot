"""Расчёт корзины: сумма товаров, промокод, доставка, итог."""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Customer, Order, Promo, utcnow
from ..utils import rub


@dataclass
class Totals:
    items_total: int = 0
    discount: int = 0
    delivery_price: int = 0
    total: int = 0
    promo_code: str = ""
    promo_error: str = ""
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def promo_discount(promo: Promo | None, items_total: int) -> int:
    if not promo or items_total <= 0:
        return 0
    if promo.kind == "percent":
        d = items_total * min(max(promo.value, 0), 100) // 100
        d = d // 100 * 100  # скидку округляем до целых рублей в пользу магазина
    else:
        d = promo.value
    return max(0, min(d, items_total))


async def check_promo(
    session: AsyncSession, code: str, customer: Customer | None, items_total: int
) -> tuple[Promo | None, str]:
    """Возвращает (промокод, текст ошибки). Ошибка пустая, если промокод подходит."""
    code = (code or "").strip().upper()
    if not code:
        return None, ""
    promo = (await session.execute(select(Promo).where(func.upper(Promo.code) == code))).scalar_one_or_none()
    if not promo or not promo.is_active:
        return None, "Такого промокода нет или он выключен"
    if promo.valid_until and promo.valid_until < utcnow():
        return None, "Срок действия промокода закончился"
    if promo.max_uses is not None and promo.used_count >= promo.max_uses:
        return None, "Промокод уже использовали максимальное число раз"
    if promo.first_order_only and customer is not None:
        paid = await session.scalar(
            select(func.count(Order.id)).where(Order.customer_id == customer.id, Order.paid_at.is_not(None))
        )
        if paid:
            return None, "Промокод действует только на первый заказ"
    if items_total < promo.min_total:
        return promo, f"Промокод действует от {rub(promo.min_total)}"
    return promo, ""


def delivery_cost(dset: dict, delivery_type: str | None, items_after_discount: int) -> int:
    if delivery_type == "courier":
        free_from = int(dset.get("free_from") or 0)
        if free_from and items_after_discount >= free_from:
            return 0
        return int(dset.get("courier_price") or 0)
    if delivery_type == "express":
        return int(dset.get("express_price") or 0)
    return 0


def calc(
    lines: list[tuple[int, int]],
    dset: dict,
    delivery_type: str | None = None,
    promo: Promo | None = None,
    promo_error: str = "",
) -> Totals:
    """lines: [(цена в копейках, количество)]."""
    t = Totals()
    t.items_total = sum(p * q for p, q in lines)
    if promo and not promo_error:
        t.discount = promo_discount(promo, t.items_total)
        t.promo_code = promo.code
    elif promo_error:
        t.promo_error = promo_error
    after = t.items_total - t.discount
    t.delivery_price = delivery_cost(dset, delivery_type, after)
    t.total = after + t.delivery_price
    free_from = int(dset.get("free_from") or 0)
    if delivery_type in (None, "courier") and free_from and after < free_from and dset.get("courier_enabled", True):
        t.notes.append(f"До бесплатной доставки курьером: {rub(free_from - after)}")
    return t
