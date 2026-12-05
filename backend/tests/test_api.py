"""API веб-админки."""
import io

from openpyxl import load_workbook
from PIL import Image
from sqlalchemy import select

from app.config import settings
from app.db import session_scope
from app.models import Customer, Order, Product
from app.services import cart as cart_svc
from app.services import orders as order_svc

from .conftest import Chat


async def _paid_order(shop, tg=7000001, name="Анна") -> Order:
    async with session_scope() as s:
        c = (await s.execute(select(Customer).where(Customer.tg_id == tg))).scalar_one_or_none()
        if not c:
            c = Customer(tg_id=tg, first_name=name, phone="+7 900 123-45-67")
            s.add(c)
            await s.flush()
        await cart_svc.add(s, c, shop["peony11"], 1)
        o = await order_svc.create_from_cart(s, c, {"delivery_type": "courier", "address": "ул. Мира, 1",
                                                    "recipient_name": "Мария Иванова"})
        await order_svc.mark_paid(s, o, "demo")
        return o


async def test_auth(shop, api):
    import httpx
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as anon:
        assert (await anon.get("/api/health")).status_code == 200
        assert (await anon.get("/api/stats")).status_code == 401
        bad = await anon.post("/api/auth/login", json={"login": "admin", "password": "wrong"})
        assert bad.status_code == 401
        good = await anon.post("/api/auth/login",
                               json={"login": settings.admin_login, "password": settings.admin_password})
        token = good.json()["token"]
        # ссылки на Excel открываются в новой вкладке: токен можно передать параметром
        assert (await anon.get(f"/api/orders/export?token={token}")).status_code == 200
        assert (await anon.get("/api/orders/export?token=bad")).status_code == 401


async def test_meta_and_stats(shop, api):
    await _paid_order(shop)
    meta = (await api.get("/api/meta")).json()
    assert meta["bot"]["mode"] == "emulator"
    st = (await api.get("/api/stats?days=30")).json()
    assert st["orders_paid"] == 1 and st["revenue"] > 0
    assert [f["key"] for f in st["funnel"]] == ["start", "view", "cart", "checkout", "paid"]


async def test_products_crud(shop, api):
    body = {"title": "Ромашки", "category_id": shop["cat"], "description": "Летние",
            "variants": [{"title": "15 шт", "price": 199000, "stock": 4}, {"title": "25 шт", "price": 299000}]}
    p = (await api.post("/api/products", json=body)).json()
    assert len(p["variants"]) == 2
    body["variants"] = [{"id": p["variants"][0]["id"], "title": "15 шт", "price": 209000, "stock": 4}]
    p2 = (await api.put(f"/api/products/{p['id']}", json=body)).json()
    assert [v["price"] for v in p2["variants"]] == [209000]
    assert (await api.patch(f"/api/products/{p['id']}", json={"is_hit": True})).json()["is_hit"]
    assert (await api.delete(f"/api/products/{p['id']}")).json() == {"ok": True, "hidden": False}
    assert (await api.get(f"/api/products/{p['id']}")).status_code == 404


async def test_sold_product_is_hidden_not_deleted(shop, api):
    await _paid_order(shop)
    r = (await api.delete(f"/api/products/{shop['peony']}")).json()
    assert r["hidden"] is True
    async with session_scope() as s:
        assert (await s.get(Product, shop["peony"])).is_active is False


async def test_validation_errors(shop, api):
    r = await api.post("/api/products", json={"title": "", "category_id": shop["cat"], "variants": []})
    assert r.status_code == 422
    r = await api.put("/api/settings/delivery", json={"slots": []})
    assert r.status_code == 400
    r = await api.put("/api/settings/delivery", json={"courier_price": -5})
    assert r.json()["courier_price"] == 0


async def test_categories(shop, api):
    c = (await api.post("/api/categories", json={"title": "Сухоцветы", "emoji": "🌾"})).json()
    cats = (await api.get("/api/categories")).json()
    ids = [x["id"] for x in cats][::-1]
    await api.post("/api/categories/reorder", json=ids)
    assert [x["id"] for x in (await api.get("/api/categories")).json()] == ids
    assert (await api.delete(f"/api/categories/{c['id']}")).status_code == 200


async def test_orders_list_search_and_kanban(shop, api):
    o = await _paid_order(shop)
    assert (await api.get("/api/orders?q=МАРИЯ")).json()["total"] == 1   # кириллица без учёта регистра
    assert (await api.get(f"/api/orders?q={o.number}")).json()["total"] == 1
    assert (await api.get("/api/orders?q=нет-такого")).json()["total"] == 0
    kb = (await api.get("/api/orders/kanban")).json()
    assert [x["id"] for x in kb["columns"]["paid"]] == [o.id]


async def test_status_change_from_admin_notifies_buyer(shop, api, buyer: Chat):
    o = await _paid_order(shop)
    r = await api.post(f"/api/orders/{o.id}/status", json={"status": "assembling"})
    assert r.json()["status"] == "assembling"
    assert buyer.has("собирается")
    bad = await api.post(f"/api/orders/{o.id}/status", json={"status": "new"})
    assert bad.status_code == 400


async def test_order_note(shop, api):
    o = await _paid_order(shop)
    r = await api.patch(f"/api/orders/{o.id}", json={"manager_note": "Позвонить за час"})
    assert r.json()["manager_note"] == "Позвонить за час"


async def test_clients_and_segments(shop, api):
    await _paid_order(shop)
    data = (await api.get("/api/clients")).json()
    assert data["total"] == 1 and data["counts"]["all"] == 1
    cid = data["items"][0]["id"]
    card = (await api.get(f"/api/clients/{cid}")).json()
    assert len(card["orders"]) == 1
    assert (await api.patch(f"/api/clients/{cid}", json={"note": "любит пионы"})).json()["note"] == "любит пионы"


async def test_promos_crud_and_link(shop, api):
    p = (await api.post("/api/promos", json={"code": "summer5", "kind": "percent", "value": 5})).json()
    assert p["code"] == "SUMMER5" and "start=promo_SUMMER5" in p["link"]
    assert (await api.post("/api/promos", json={"code": "SUMMER5", "kind": "percent", "value": 5})).status_code == 409
    assert (await api.put(f"/api/promos/{p['id']}", json={**p, "is_active": False})).json()["is_active"] is False
    assert (await api.delete(f"/api/promos/{p['id']}")).status_code == 200


async def test_broadcast_skips_blocked(shop, api, owner: Chat):
    async with session_scope() as s:
        s.add_all([Customer(tg_id=1000 + i, first_name=f"К{i}") for i in range(5)])
        s.add(Customer(tg_id=29 * 1000, first_name="Заблокировал"))  # эмулятор: id кратен 29 -> бот заблокирован
    b = (await api.post("/api/broadcasts", json={"title": "Т", "text": "Скидка 10%", "segment": "all",
                                                 "button_text": "Купить", "button_url": "https://t.me/x"})).json()
    assert (await api.post(f"/api/broadcasts/{b['id']}/test")).status_code == 200
    assert owner.has("Скидка 10%")  # пробная отправка приходит владельцу
    await api.post(f"/api/broadcasts/{b['id']}/send")
    import asyncio
    for _ in range(50):
        b2 = next(x for x in (await api.get("/api/broadcasts")).json()["items"] if x["id"] == b["id"])
        if b2["status"] == "done":
            break
        await asyncio.sleep(0.1)
    assert b2["status"] == "done" and b2["total"] == 6 and b2["sent"] == 5 and b2["blocked"] == 1
    async with session_scope() as s:
        c = (await s.execute(select(Customer).where(Customer.tg_id == 29000))).scalar_one()
        assert c.blocked


async def test_excel_roundtrip(shop, api):
    data = (await api.get("/api/products-export")).content
    wb = load_workbook(io.BytesIO(data))
    ws = wb.active
    head = [c.value for c in ws[1]]
    price_col = next(i for i, h in enumerate(head) if h and "Цена" in str(h))
    ws.cell(row=2, column=price_col + 1, value=3500)
    buf = io.BytesIO()
    wb.save(buf)
    files = {"file": ("p.xlsx", buf.getvalue())}
    preview = (await api.post("/api/products-import?apply=false", files=files)).json()
    assert preview["stat"]["update"] == 1 and not preview["applied"]
    done = (await api.post("/api/products-import?apply=true", files=files)).json()
    assert done["applied"]
    prod = (await api.get(f"/api/products/{shop['peony']}")).json()
    assert prod["variants"][0]["price"] == 350000


async def test_media_upload_resizes(shop, api):
    buf = io.BytesIO()
    Image.new("RGB", (3000, 2000), "pink").save(buf, "PNG")
    r = (await api.post("/api/media", files={"file": ("big.png", buf.getvalue(), "image/png")})).json()
    img = Image.open(settings.media_dir / r["name"])
    assert max(img.size) == 1280 and img.format == "JPEG"
    bad = await api.post("/api/media", files={"file": ("x.txt", b"not an image", "text/plain")})
    assert bad.status_code == 400


async def test_settings_texts_apply_in_bot(shop, api, buyer: Chat):
    s = (await api.get("/api/settings")).json()
    assert "welcome" in s["texts"]
    await api.put("/api/settings/texts", json={"welcome": "Привет, {name}! Новый текст."})
    await buyer.send("/start")
    assert buyer.has("Новый текст")


async def test_emulator_api(shop, api):
    await api.post("/api/emu/buyer/send", json={"text": "/start"})
    st = (await api.get("/api/emu/state")).json()
    msgs = st["chats"]["buyer"]["messages"]
    assert any("Пион и Ко" in (m.get("text") or "") for m in msgs)
    v = st["version"]
    assert (await api.get(f"/api/emu/state?since={v}")).json().get("changed") is False
    await api.post("/api/emu/reset")
    assert (await api.get("/api/emu/state")).json()["chats"]["buyer"]["messages"] == []


async def test_broadcast_counts_orders_after(shop, api):
    import asyncio

    async with session_scope() as s:
        s.add(Customer(tg_id=7000001, first_name="Анна"))
    b = (await api.post("/api/broadcasts", json={"title": "Т", "text": "Новинка!", "segment": "all"})).json()
    await api.post(f"/api/broadcasts/{b['id']}/send")
    for _ in range(50):
        items = (await api.get("/api/broadcasts")).json()["items"]
        if items[0]["status"] == "done":
            break
        await asyncio.sleep(0.1)
    assert items[0]["orders_after"] == 0
    await _paid_order(shop)  # покупатель из рассылки оплатил заказ
    assert (await api.get("/api/broadcasts")).json()["items"][0]["orders_after"] == 1
