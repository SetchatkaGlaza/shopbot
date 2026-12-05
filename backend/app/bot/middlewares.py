"""Middleware бота: антиспам, сессия базы и покупатель в каждом обработчике."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Dispatcher
from aiogram.types import CallbackQuery, TelegramObject, Update, User

from ..config import settings
from ..db import session_scope
from ..services import cart as cart_svc


class ThrottleMiddleware(BaseMiddleware):
    """Не больше THROTTLE_PER_SEC событий в секунду от одного пользователя в среднем за 3 секунды.

    Окно в 3 секунды пропускает естественные «пачки» нажатий, но отсекает флуд.
    """

    WINDOW = 3.0

    def __init__(self, per_sec: float) -> None:
        self.per_sec = max(1.0, float(per_sec))
        self.hits: dict[int, deque] = defaultdict(deque)
        self.warned: dict[int, float] = {}

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
                       event: TelegramObject, data: dict[str, Any]) -> Any:
        user: User | None = data.get("event_from_user")
        upd: Update = event  # type: ignore[assignment]
        # оплату и служебные запросы не ограничиваем
        if user is None or upd.pre_checkout_query or (upd.message and upd.message.successful_payment):
            return await handler(event, data)
        now = time.monotonic()
        q = self.hits[user.id]
        while q and now - q[0] > self.WINDOW:
            q.popleft()
        if len(q) >= self.per_sec * self.WINDOW:
            if upd.callback_query and now - self.warned.get(user.id, 0) > 2:
                self.warned[user.id] = now
                try:
                    await upd.callback_query.answer("Не так быстро 🙂")
                except Exception:  # noqa: BLE001
                    pass
            return None
        q.append(now)
        if len(self.hits) > 50_000:
            self.hits.clear()
        return await handler(event, data)


class DbMiddleware(BaseMiddleware):
    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
                       event: TelegramObject, data: dict[str, Any]) -> Any:
        user: User | None = data.get("event_from_user")
        async with session_scope() as session:
            data["session"] = session
            if user is not None and not user.is_bot:
                customer, created = await cart_svc.get_or_create_customer(session, user)
                data["customer"] = customer
                data["is_new_customer"] = created
            data["is_owner"] = bool(user and settings.owner_id and user.id == settings.owner_id)
            return await handler(event, data)


def setup_middlewares(dp: Dispatcher) -> None:
    dp.update.outer_middleware(ThrottleMiddleware(settings.throttle_per_sec))
    dp.update.outer_middleware(DbMiddleware())


_ = CallbackQuery
