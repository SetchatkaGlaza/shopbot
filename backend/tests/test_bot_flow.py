"""Сквозные сценарии через эмулятор Telegram: так же, как их видит покупатель и владелец."""
from sqlalchemy import select

from app.db import session_scope
from app.models import Customer, Order

from .conftest import Chat, checkout


async def test_start_greets_and_creates_customer(shop, buyer: Chat):
    await buyer.send("/start promo_PION10")
    assert buyer.has("Пион и Ко")
    async with session_scope() as s:
        c = (await s.execute(select(Customer).where(Customer.tg_id == buyer.id))).scalar_one()
        assert c.source == "promo_PION10"


async def test_catalog_navigation_and_variants(shop, buyer: Chat):
    await buyer.send("/start")
    await buyer.click("💐 Букеты")
    assert "Пионы" in buyer.last["text"] and buyer.last.get("keyboard")
    await buyer.click("15 шт")
    assert "4\u00a0490" in buyer.last["text"]
    await buyer.click("▶")
    assert "Белые розы" in buyer.last["text"]


async def test_add_to_cart_toast(shop, buyer: Chat):
    await buyer.send("/start")
    await buyer.click("💐 Букеты")
    toast = await buyer.click("🛒 В корзину")
    assert toast and "корзину" in toast["text"]
    _, b = buyer.button("🛒 Корзина · 1")


async def test_full_purchase_with_invoice(shop, buyer: Chat, owner: Chat):
    await buyer.send("/start")
    await buyer.click("💐 Букеты")
    await buyer.click("15 шт")
    await buyer.click("🛒 В корзину")
    await checkout(buyer, promo="PION10", card="С днём рождения!")
    inv = [m for m in buyer.messages if m.get("invoice")][-1]["invoice"]
    assert inv["total"] == 449000 - 44900 + 30000
    assert (await buyer.pay_last_invoice())["ok"]
    assert buyer.has("Оплата получена")
    assert owner.has("Заказ №") and owner.has("С днём рождения!")
    async with session_scope() as s:
        o = (await s.execute(select(Order))).scalar_one()
        assert o.status == "paid" and o.payment_method == "telegram" and o.promo_code == "PION10"


async def test_owner_buttons_notify_buyer_and_rating(shop, buyer: Chat, owner: Chat):
    await buyer.send("/start")
    await buyer.click("💐 Букеты")
    await buyer.click("🛒 В корзину")
    await checkout(buyer, delivery="🏠 Самовывоз")
    await buyer.pay_last_invoice()
    await owner.click("💐 Собирается")
    assert buyer.has("собирается")
    await owner.click("🎀 Готов к выдаче")
    assert buyer.has("можно забирать") or buyer.has("готов")
    await owner.click("✅ Выполнен")
    await buyer.click("5")
    async with session_scope() as s:
        o = (await s.execute(select(Order))).scalar_one()
        assert o.status == "done" and o.rating == 5


async def test_double_payment_is_rejected(shop, buyer: Chat):
    await buyer.send("/start")
    await buyer.click("💐 Букеты")
    await buyer.click("🛒 В корзину")
    await checkout(buyer)
    assert (await buyer.pay_last_invoice())["ok"]
    assert not (await buyer.pay_last_invoice())["ok"]


async def test_wrong_promo_message(shop, buyer: Chat):
    await buyer.send("/start")
    await buyer.click("💐 Букеты")
    await buyer.click("🛒 В корзину")
    await buyer.send("🛒 Корзина")
    await buyer.click("🎟")
    await buyer.send("NOPE")
    assert buyer.has("нет")


async def test_text_search_finds_product(shop, buyer: Chat):
    await buyer.send("/start")
    await buyer.send("пионы")
    assert "Пионы" in (buyer.last.get("text") or "")


async def test_inline_query(shop, buyer: Chat):
    from app.bot import runtime

    res = await runtime.emu.inline_query(buyer.id, "роз")
    assert res and "розы" in res[0]["title"].lower()


async def test_my_orders(shop, buyer: Chat):
    await buyer.send("/start")
    await buyer.click("💐 Букеты")
    await buyer.click("🛒 В корзину")
    await checkout(buyer)
    await buyer.send("/orders")
    assert "№10" in str(buyer.last.get("keyboard"))


async def test_owner_commands_only_for_owner(shop, buyer: Chat, owner: Chat):
    await owner.send("/stats")
    assert owner.has("Продажи")
    await buyer.send("/stats")
    assert not buyer.has("Продажи")
