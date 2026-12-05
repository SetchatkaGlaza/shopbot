"""Чек по 54-ФЗ для ЮKassa (и для Telegram Payments через provider_data).

Скидка по промокоду распределяется по позициям пропорционально их стоимости
с точностью до копейки, поэтому сумма чека всегда совпадает с суммой платежа.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..config import settings


@dataclass
class Line:
    title: str
    price: int  # копейки за единицу
    qty: int


def distribute(amounts: list[int], total: int) -> list[int]:
    """Делит total пропорционально amounts (метод наибольшего остатка), сумма точная."""
    base = sum(amounts)
    if base <= 0 or total <= 0:
        return [0] * len(amounts)
    total = min(total, base)
    raw = [a * total for a in amounts]
    parts = [r // base for r in raw]
    rest = total - sum(parts)
    order = sorted(range(len(amounts)), key=lambda i: (raw[i] % base), reverse=True)
    for i in order[:rest]:
        parts[i] += 1
    return parts


def _money(kop: int) -> dict:
    return {"value": f"{kop // 100}.{kop % 100:02d}", "currency": "RUB"}


def build_items(lines: list[Line], discount: int, delivery_price: int, vat_code: int | None = None) -> list[dict]:
    vat = vat_code if vat_code is not None else settings.receipt_vat_code
    discounts = distribute([ln.price * ln.qty for ln in lines], discount)
    items: list[dict] = []
    for ln, d in zip(lines, discounts):
        line_total = ln.price * ln.qty - d
        unit, extra = divmod(line_total, ln.qty)
        # если сумма не делится на количество, делим позицию на две с разницей в 1 копейку
        chunks = [(unit + 1, extra), (unit, ln.qty - extra)] if extra else [(unit, ln.qty)]
        for price, qty in chunks:
            if qty <= 0:
                continue
            items.append({
                "description": ln.title[:128],
                "quantity": f"{qty}.00",
                "amount": _money(price),
                "vat_code": vat,
                "payment_mode": "full_payment",
                "payment_subject": "commodity",
            })
    if delivery_price > 0:
        items.append({
            "description": "Доставка",
            "quantity": "1.00",
            "amount": _money(delivery_price),
            "vat_code": vat,
            "payment_mode": "full_payment",
            "payment_subject": "service",
        })
    return items


def items_sum(items: list[dict]) -> int:
    total = 0
    for it in items:
        r, k = it["amount"]["value"].split(".")
        qty = int(it["quantity"].split(".")[0])
        total += (int(r) * 100 + int(k)) * qty
    return total


def receipt_for_order(order, phone_digits: str | None = None) -> dict:
    lines = [Line(i.title, i.price, i.qty) for i in order.items]
    items = build_items(lines, order.discount, order.delivery_price)
    receipt: dict = {"items": items, "tax_system_code": settings.receipt_tax_system}
    digits = phone_digits or "".join(ch for ch in (order.phone or "") if ch.isdigit())
    if digits:
        receipt["customer"] = {"phone": digits}
    return receipt
