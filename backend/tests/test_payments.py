"""Оплата: вебхук ЮKassa (с повторной проверкой платежа по API), демо-страница, IP-фильтр."""
import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.db import session_scope
from app.models import Customer, Order
from app.services import cart as cart_svc
from app.services import orders as order_svc
from app.services import payments


async def _order(shop) -> Order:
    async with session_scope() as s:
        c = Customer(tg_id=7000001, first_name="Анна")
        s.add(c)
        await s.flush()
        await cart_svc.add(s, c, shop["roses_v"], 1)
        return await order_svc.create_from_cart(s, c, {"delivery_type": "pickup"})


@pytest.fixture
def yk(monkeypatch):
    """Подменяем API ЮKassa: GET /payments/{id} отдаёт заданный платёж."""
    state = {"payment": {}}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=state["payment"])

    monkeypatch.setattr(payments, "transport", httpx.MockTransport(handler))
    monkeypatch.setattr(settings, "yookassa_check_ip", False)
    return state


@pytest.mark.parametrize("ip,ok", [("185.71.76.10", True), ("77.75.156.11", True), ("8.8.8.8", False), ("", False)])
def test_ip_whitelist(ip, ok, monkeypatch):
    monkeypatch.setattr(settings, "yookassa_check_ip", True)
    assert payments.ip_allowed(ip) is ok


async def test_webhook_from_foreign_ip_is_forbidden(shop, api, monkeypatch):
    monkeypatch.setattr(settings, "yookassa_check_ip", True)
    r = await api.post("/payments/yookassa", json={"event": "payment.succeeded", "object": {"id": "x"}})
    assert r.status_code == 403


async def test_webhook_marks_paid_once(shop, api, yk):
    o = await _order(shop)
    yk["payment"] = {"id": "pay1", "status": "succeeded", "paid": True, "metadata": {"order_id": str(o.id)},
                     "amount": {"value": f"{o.total // 100}.00", "currency": "RUB"}}
    for _ in range(2):
        r = await api.post("/payments/yookassa", json={"event": "payment.succeeded", "object": {"id": "pay1"}})
        assert r.json()["ok"]
    async with session_scope() as s:
        o2 = await s.get(Order, o.id)
        assert o2.status == "paid" and o2.payment_id == "pay1" and o2.payment_method == "yookassa"
        assert len([e for e in o2.events if e.status == "paid"]) == 1


async def test_webhook_amount_mismatch_ignored(shop, api, yk):
    o = await _order(shop)
    yk["payment"] = {"id": "p2", "status": "succeeded", "metadata": {"order_id": str(o.id)},
                     "amount": {"value": "1.00", "currency": "RUB"}}
    r = await api.post("/payments/yookassa", json={"event": "payment.succeeded", "object": {"id": "p2"}})
    assert r.json() == {"ok": False, "reason": "amount_mismatch"}


async def test_webhook_fake_status_ignored(shop, api, yk):
    """Даже если в уведомлении написано succeeded, верим только ответу API ЮKassa."""
    o = await _order(shop)
    yk["payment"] = {"id": "p3", "status": "pending", "metadata": {"order_id": str(o.id)},
                     "amount": {"value": f"{o.total // 100}.00", "currency": "RUB"}}
    r = await api.post("/payments/yookassa", json={"event": "payment.succeeded", "object": {"id": "p3"}})
    assert r.json()["reason"] == "not_succeeded"


async def test_demo_page_signature(shop, api):
    o = await _order(shop)
    assert (await api.get(f"/pay/demo/{o.id}?sig=bad")).status_code == 403
    r = await api.get(f"/pay/demo/{o.id}?sig={payments.demo_sig(o.id)}")
    assert r.status_code == 200 and "Оплатить" in r.text


async def test_demo_payment_marks_paid_and_notifies(shop, api, owner):
    o = await _order(shop)
    r = await api.post(f"/pay/demo/{o.id}", data={"sig": payments.demo_sig(o.id)})
    assert "Оплата прошла" in r.text
    async with session_scope() as s:
        assert (await s.get(Order, o.id)).status == "paid"
    assert owner.has(f"№{o.number}")


async def test_create_payment_sends_receipt(shop, monkeypatch):
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"id": "new", "confirmation": {"confirmation_url": "https://yoomoney.ru/x"}})

    monkeypatch.setattr(payments, "transport", httpx.MockTransport(handler))
    o = await _order(shop)
    async with session_scope() as s:
        o = (await s.execute(select(Order).where(Order.id == o.id))).scalar_one()
        pid, url = await payments.create_yookassa_payment(o, "https://t.me/bot")
    assert url.startswith("https://yoomoney.ru")
    assert sent["receipt"]["items"] and sent["metadata"]["order_id"] == str(o.id)
    assert sent["amount"]["value"] == f"{o.total // 100}.00"
