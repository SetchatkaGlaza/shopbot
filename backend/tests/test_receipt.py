"""Чек 54-ФЗ: сумма позиций всегда равна сумме платежа."""
import pytest

from app.models import Order, OrderItem
from app.services import receipt
from app.services.receipt import Line


@pytest.mark.parametrize("amounts,total", [
    ([100, 200, 300], 100), ([1, 1, 1], 2), ([449000, 25000], 47400), ([333, 333, 334], 1000), ([5], 0),
])
def test_distribute_exact(amounts, total):
    parts = receipt.distribute(amounts, total)
    assert sum(parts) == min(total, sum(amounts))
    assert all(0 <= p <= a for p, a in zip(parts, amounts))


@pytest.mark.parametrize("lines,discount,delivery", [
    ([Line("Пионы", 449000, 1)], 0, 30000),
    ([Line("Пионы", 449000, 1), Line("Открытка", 25000, 3)], 47400, 30000),
    ([Line("Розы", 10000, 3)], 100, 0),           # 299 ₽ на 3 шт: позиция делится на две
    ([Line("A", 99999, 7), Line("B", 1, 1)], 12345, 60000),
])
def test_receipt_sum_matches_total(lines, discount, delivery):
    items = receipt.build_items(lines, discount, delivery, vat_code=1)
    total = sum(ln.price * ln.qty for ln in lines) - discount + delivery
    assert receipt.items_sum(items) == total
    assert all(i["vat_code"] == 1 for i in items)


def test_delivery_is_service():
    items = receipt.build_items([Line("Пионы", 449000, 1)], 0, 30000)
    assert items[-1]["payment_subject"] == "service"
    assert items[-1]["amount"]["value"] == "300.00"


def test_receipt_for_order_has_customer_phone():
    o = Order(id=1, total=479000, discount=0, delivery_price=30000, phone="+7 900 123-45-67", items_total=449000)
    o.items = [OrderItem(title="Пионы «Нежность», 15 шт", price=449000, qty=1)]
    r = receipt.receipt_for_order(o)
    assert r["customer"]["phone"] == "79001234567"
    assert receipt.items_sum(r["items"]) == o.total
