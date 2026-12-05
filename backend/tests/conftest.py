"""Общие фикстуры: временная база, эмулятор Telegram, клиент API, маленький каталог."""
from __future__ import annotations

import os
import shutil
import tempfile

_TMP = tempfile.mkdtemp(prefix="shopbot-test-")
os.environ.setdefault("DATA_DIR", _TMP)
# Тесты НИКОГДА не берут DATABASE_URL из .env (там может быть рабочая база): только TEST_DATABASE_URL.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")
os.environ["REDIS_URL"] = ""
os.environ["SEED_DEMO"] = "0"
os.environ["BACKGROUND_TASKS"] = "0"
os.environ["BOT_TOKEN"] = ""
os.environ["THROTTLE_PER_SEC"] = "1000"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["PUBLIC_URL"] = "http://test"

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.bot import runtime  # noqa: E402
from app.bot.emulator import UI_CHATS, store  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import session_scope  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Category, Product, Promo, Variant  # noqa: E402
from app.seed import reset_db  # noqa: E402

BUYER = UI_CHATS["buyer"]["id"]
OWNER = UI_CHATS["owner"]["id"]


@pytest.fixture(scope="session", autouse=True)
async def application():
    async with app.router.lifespan_context(app):
        yield app
    shutil.rmtree(_TMP, ignore_errors=True)


async def make_catalog() -> dict:
    async with session_scope() as s:
        c1 = Category(title="Букеты", emoji="💐", sort=0)
        c2 = Category(title="К букету", emoji="🎀", sort=1)
        s.add_all([c1, c2])
        await s.flush()
        peony = Product(category_id=c1.id, title="Пионы «Нежность»", description="Розовые пионы", is_hit=True,
                        sort=0, photos=[], tg_file_ids={})
        peony.variants += [Variant(title="11 шт", price=329000, stock=5, sort=0),
                           Variant(title="15 шт", price=449000, stock=2, sort=1)]
        roses = Product(category_id=c1.id, title="Белые розы с эвкалиптом", description="Белые розы", sort=1,
                        photos=[], tg_file_ids={})
        roses.variants += [Variant(title="Стандарт", price=369000, stock=None, sort=0)]
        card = Product(category_id=c2.id, title="Открытка", description="Подпишем от руки", sort=2,
                       photos=[], tg_file_ids={})
        card.variants += [Variant(title="Стандарт", price=25000, stock=None, sort=0)]
        s.add_all([peony, roses, card])
        s.add_all([Promo(code="PION10", kind="percent", value=10),
                   Promo(code="MINUS300", kind="fixed", value=30000, min_total=300000),
                   Promo(code="FIRST15", kind="percent", value=15, first_order_only=True)])
        await s.flush()
        return {"peony": peony.id, "peony11": peony.variants[0].id, "peony15": peony.variants[1].id,
                "roses": roses.id, "roses_v": roses.variants[0].id, "card": card.id, "card_v": card.variants[0].id,
                "cat": c1.id}


@pytest.fixture
async def shop():
    """Чистая база + маленький каталог + пустой эмулятор."""
    await reset_db()
    store.reset()
    storage = runtime.dp.storage
    if hasattr(storage, "storage"):  # MemoryStorage: сбрасываем состояние диалогов между тестами
        storage.storage.clear()
    return await make_catalog()


@pytest.fixture
async def api(application):
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as cli:
        r = await cli.post("/api/auth/login", json={"login": settings.admin_login, "password": settings.admin_password})
        cli.headers["Authorization"] = f"Bearer {r.json()['token']}"
        yield cli


class Chat:
    """Удобная обёртка над эмулятором: пишем боту и жмём кнопки как пользователь."""

    def __init__(self, chat_id: int) -> None:
        self.id = chat_id

    @property
    def messages(self) -> list[dict]:
        return store.messages.get(self.id, [])

    def bot_texts(self) -> list[str]:
        return [m.get("text") or m.get("caption") or "" for m in self.messages if m["side"] == "bot"]

    @property
    def last(self) -> dict:
        return [m for m in self.messages if m["side"] == "bot"][-1]

    async def send(self, text: str) -> None:
        await runtime.emu.send_text(self.id, text)

    async def contact(self, phone: str = "+79001234567") -> None:
        await runtime.emu.send_contact(self.id, phone)

    def button(self, prefix: str) -> tuple[int, dict]:
        for m in reversed(self.messages):
            for row in m.get("keyboard") or []:
                for b in row:
                    if b["text"].startswith(prefix):
                        return m["id"], b
        raise AssertionError(f"Кнопка «{prefix}» не найдена. Последние сообщения: {self.bot_texts()[-3:]}")

    async def click(self, prefix: str) -> dict | None:
        mid, b = self.button(prefix)
        return await runtime.emu.click(self.id, mid, b["data"])

    async def pay_last_invoice(self) -> dict:
        inv = [m for m in self.messages if m.get("invoice")][-1]
        return await runtime.emu.pay(self.id, inv["id"])

    def has(self, fragment: str) -> bool:
        return any(fragment in t for t in self.bot_texts())


@pytest.fixture
def buyer() -> Chat:
    return Chat(BUYER)


@pytest.fixture
def owner() -> Chat:
    return Chat(OWNER)


async def checkout(buyer: Chat, *, promo: str = "", delivery: str = "🚚 Курьер", card: str | None = None) -> None:
    """Проходит оформление от корзины до счёта."""
    await buyer.send("🛒 Корзина")
    if promo:
        await buyer.click("🎟")
        await buyer.send(promo)
    await buyer.click("✅ Оформить")
    await buyer.click(delivery)
    mid, _ = buyer.button("Завтра")
    await buyer.click("Завтра")
    await buyer.click("10:00")
    if delivery.startswith("🚚"):
        await buyer.send("ул. Ленина, 12, кв. 5")
    await buyer.click("🙋 Я получатель")
    await buyer.contact()
    if card:
        await buyer.send(card)
    else:
        await buyer.click("Без открытки")
    await buyer.click("✅ Подтвердить")
