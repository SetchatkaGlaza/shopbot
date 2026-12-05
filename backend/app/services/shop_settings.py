"""Настройки магазина, которые владелец меняет в админке: тексты бота, доставка, контакты."""
from __future__ import annotations

import copy
import time

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Setting

DEFAULTS: dict[str, dict] = {
    "shop": {
        "name": "Пион и Ко",
        "city": "Вологда",
        "phone": "+7 900 000-00-00",
        "manager_username": "pion_i_ko_manager",
        "work_hours": "ежедневно 9:00–21:00",
    },
    "texts": {
        "welcome": "Здравствуйте, {name}! 🌸 Это «Пион и Ко», цветочная мастерская в Вологде.\n\n"
                   "Соберём букет за 2 часа и привезём курьером. Каталог, корзина и ваши заказы в меню внизу 👇",
        "catalog": "Выберите раздел:",
        "cart_empty": "Корзина пока пустая. Загляните в каталог, там много красивого 🌷",
        "ask_address": "📍 Напишите адрес доставки: улица, дом, квартира, подъезд.",
        "ask_recipient": "👤 Кто получит букет? Напишите имя получателя или нажмите «Я получатель».",
        "ask_phone": "📱 Оставьте телефон для связи: нажмите кнопку ниже или напишите номер.",
        "ask_card": "💌 Добавим открытку? Напишите текст, и мы подпишем её от руки. Или нажмите «Без открытки».",
        "paid": "✅ Оплата получена!\nЗаказ №{number} уже собирается. Пришлём фото букета перед отправкой 📸",
        "status_assembling": "💐 Заказ №{number} собирается. Скоро пришлём фото.",
        "status_courier": "🚚 Заказ №{number} передан курьеру. Будет у вас {when}.",
        "status_pickup_ready": "🎀 Заказ №{number} готов! Ждём вас: {address}.",
        "status_done": "🎉 Заказ доставлен! Оцените, пожалуйста, букет:",
        "status_cancelled": "Заказ №{number} отменён. Если это ошибка, напишите нам.",
        "reminder": "⏰ Заказ №{number} ждёт оплаты. Бронь букета сохранится ещё {minutes} мин.",
        "expired": "Бронь заказа №{number} снята, потому что оплата не пришла. Букет можно оформить заново в корзине.",
        "contacts": "📞 {phone}\n🕘 {work_hours}\n📍 Самовывоз: {pickup_address}\n\nНапишите менеджеру: @{manager_username}",
        "thanks_rating": "Спасибо за оценку! Будем рады видеть вас снова 🌸",
    },
    "delivery": {
        "pickup_enabled": True,
        "pickup_address": "ул. Мира, 18 (вход со двора)",
        "pickup_hours": "9:00–21:00",
        "courier_enabled": True,
        "courier_price": 30000,
        "free_from": 500000,
        "express_enabled": True,
        "express_price": 60000,
        "express_until_hour": 19,
        "slots": ["10:00–12:00", "12:00–14:00", "14:00–16:00", "16:00–18:00", "18:00–20:00"],
        "days_ahead": 3,
        "min_order": 0,
    },
}

TEXT_TITLES = {
    "welcome": "Приветствие (/start)",
    "catalog": "Заголовок каталога",
    "cart_empty": "Пустая корзина",
    "ask_address": "Вопрос: адрес",
    "ask_recipient": "Вопрос: получатель",
    "ask_phone": "Вопрос: телефон",
    "ask_card": "Вопрос: открытка",
    "paid": "Оплата получена",
    "status_assembling": "Статус: собирается",
    "status_courier": "Статус: у курьера",
    "status_pickup_ready": "Статус: готов к самовывозу",
    "status_done": "Статус: выполнен (просьба оценить)",
    "status_cancelled": "Статус: отменён",
    "reminder": "Напоминание об оплате",
    "expired": "Бронь снята",
    "contacts": "Контакты",
    "thanks_rating": "Спасибо за оценку",
}

_cache: dict[str, tuple[float, dict]] = {}
_TTL = 5.0


async def get(session: AsyncSession, key: str) -> dict:
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < _TTL:
        return copy.deepcopy(hit[1])
    row = await session.get(Setting, key)
    val = copy.deepcopy(DEFAULTS.get(key, {}))
    if row and isinstance(row.value, dict):
        val.update(row.value)
    _cache[key] = (time.monotonic(), val)
    return copy.deepcopy(val)


async def put(session: AsyncSession, key: str, value: dict) -> dict:
    base = copy.deepcopy(DEFAULTS.get(key, {}))
    clean = {k: v for k, v in value.items() if k in base} if base else dict(value)
    row = await session.get(Setting, key)
    merged = {**(row.value if row and isinstance(row.value, dict) else {}), **clean}
    if row:
        row.value = merged
    else:
        session.add(Setting(key=key, value=merged))
    await session.flush()
    _cache.pop(key, None)
    base.update(merged)
    return base


def clear_cache() -> None:
    _cache.clear()


class SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def fmt(template: str, **kw) -> str:
    return template.format_map(SafeDict(**kw))
