"""Расчёт корзины: скидки, промокоды, доставка."""
from datetime import timedelta

import pytest

from app.db import session_scope
from app.models import Customer, Order, Promo, utcnow
from app.services import pricing

DSET = {"courier_price": 30000, "free_from": 500000, "express_price": 60000, "courier_enabled": True}


@pytest.mark.parametrize("kind,value,total,expected", [
    ("percent", 10, 449000, 44900),
    ("percent", 15, 898000, 134700),     # 1 347 ₽: копейки округляются вниз до рубля
    ("percent", 7, 12345, 800),          # 864.15 ₽ -> 8 ₽ ... проверяем округление до рубля
    ("percent", 150, 100000, 100000),    # больше 100% не бывает
    ("fixed", 30000, 449000, 30000),
    ("fixed", 30000, 20000, 20000),      # скидка не больше суммы товаров
])
def test_promo_discount(kind, value, total, expected):
    assert pricing.promo_discount(Promo(code="X", kind=kind, value=value), total) == expected


@pytest.mark.parametrize("dtype,after,expected", [
    ("courier", 449000, 30000),
    ("courier", 500000, 0),
    ("courier", 900000, 0),
    ("express", 900000, 60000),
    ("pickup", 100000, 0),
    (None, 100000, 0),
])
def test_delivery_cost(dtype, after, expected):
    assert pricing.delivery_cost(DSET, dtype, after) == expected


def test_calc_full():
    t = pricing.calc([(449000, 1), (25000, 2)], DSET, "courier", Promo(code="PION10", kind="percent", value=10))
    assert t.items_total == 499000
    assert t.discount == 49900
    assert t.delivery_price == 30000
    assert t.total == 499000 - 49900 + 30000
    assert any("бесплатной доставки" in n for n in t.notes)


def test_calc_free_delivery_counts_after_discount():
    # 5 100 ₽ товаров, скидка 10% -> 4 590 ₽: бесплатная доставка уже не положена
    t = pricing.calc([(510000, 1)], DSET, "courier", Promo(code="P", kind="percent", value=10))
    assert t.delivery_price == 30000


def test_calc_promo_error_gives_no_discount():
    t = pricing.calc([(200000, 1)], DSET, "pickup", Promo(code="M", kind="fixed", value=30000), "мало")
    assert t.discount == 0 and t.promo_error == "мало"


async def test_check_promo_rules(shop):
    async with session_scope() as s:
        s.add_all([
            Promo(code="OFF", kind="percent", value=5, is_active=False),
            Promo(code="OLD", kind="percent", value=5, valid_until=utcnow() - timedelta(days=1)),
            Promo(code="LIMIT", kind="percent", value=5, max_uses=3, used_count=3),
        ])
        c = Customer(tg_id=1, first_name="Аня")
        s.add(c)
        await s.flush()
        assert (await pricing.check_promo(s, "pion10", c, 100000))[1] == ""  # регистр не важен
        assert "нет" in (await pricing.check_promo(s, "NOPE", c, 100000))[1]
        assert "нет" in (await pricing.check_promo(s, "OFF", c, 100000))[1]
        assert "Срок" in (await pricing.check_promo(s, "OLD", c, 100000))[1]
        assert "максимальное" in (await pricing.check_promo(s, "LIMIT", c, 100000))[1]
        assert "от 3" in (await pricing.check_promo(s, "MINUS300", c, 100000))[1]
        assert (await pricing.check_promo(s, "FIRST15", c, 100000))[1] == ""
        s.add(Order(customer_id=c.id, status="done", paid_at=utcnow(), total=100000, items_total=100000))
        await s.flush()
        assert "первый" in (await pricing.check_promo(s, "FIRST15", c, 100000))[1]
