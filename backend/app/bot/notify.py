"""Сообщения покупателю и владельцу о событиях заказа (вызываются из бота, админки и фоновых задач)."""
from __future__ import annotations

import logging
import time
from html import escape

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models import Customer, Order
from ..services import shop_settings
from ..services.shop_settings import fmt
from . import runtime, ui

log = logging.getLogger("shopbot.notify")


async def _send(chat_id: int, text: str, session: AsyncSession | None = None, customer: Customer | None = None,
                **kw):
    if not chat_id:
        return None
    try:
        return await runtime.get_bot().send_message(chat_id, text, **kw)
    except TelegramForbiddenError:
        if customer is not None:
            customer.blocked = True
        return None
    except Exception:  # noqa: BLE001
        log.exception("send_message failed")
        return None


async def owner_card(session: AsyncSession, order: Order) -> None:
    """Отправляет или обновляет карточку заказа у владельца."""
    if not settings.owner_id:
        return
    dset = await shop_settings.get(session, "delivery")
    text = ui.order_text(order, for_owner=True, pickup_address=dset.get("pickup_address", ""))
    kb = ui.owner_kb(order)
    bot = runtime.get_bot()
    if order.owner_message_id:
        try:
            await bot.edit_message_text(text=text, chat_id=settings.owner_id, message_id=order.owner_message_id,
                                        reply_markup=kb)
            return
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
        except Exception:  # noqa: BLE001
            log.exception("owner card edit failed")
    msg = await _send(settings.owner_id, text, reply_markup=kb)
    if msg:
        order.owner_message_id = msg.message_id


async def order_paid(session: AsyncSession, order: Order) -> None:
    texts = await shop_settings.get(session, "texts")
    c = order.customer
    if c:
        await _send(c.tg_id, fmt(texts["paid"], number=order.number), session, c,
                    reply_markup=ui.main_menu())
    await owner_card(session, order)


async def status_changed(session: AsyncSession, order: Order) -> None:
    texts = await shop_settings.get(session, "texts")
    dset = await shop_settings.get(session, "delivery")
    c = order.customer
    key = {"assembling": "status_assembling", "courier": "status_courier", "done": "status_done",
           "cancelled": "status_cancelled"}.get(order.status)
    if order.status == "courier" and order.delivery_type == "pickup":
        key = "status_pickup_ready"
    if c and key:
        text = fmt(texts[key], number=order.number, when=ui.when_text(order),
                   address=dset.get("pickup_address", ""))
        kb = ui.rating_kb(order.id) if order.status == "done" and order.rating is None else None
        await _send(c.tg_id, text, session, c, reply_markup=kb)
    await owner_card(session, order)


async def reminder(session: AsyncSession, order: Order, minutes_left: int) -> None:
    texts = await shop_settings.get(session, "texts")
    c = order.customer
    if c:
        kb = ui.InlineKeyboardMarkup(inline_keyboard=[[
            ui.IB(text=f"💳 Оплатить {ui.rub(order.total)}", callback_data=ui.OrderCb(id=order.id, a="pay").pack())
        ]])
        await _send(c.tg_id, fmt(texts["reminder"], number=order.number, minutes=minutes_left), session, c,
                    reply_markup=kb)


async def expired(session: AsyncSession, order: Order) -> None:
    texts = await shop_settings.get(session, "texts")
    c = order.customer
    if c:
        kb = ui.InlineKeyboardMarkup(inline_keyboard=[[ui.IB(text="🛒 Открыть корзину",
                                                             callback_data=ui.CartCb(a="show").pack())]])
        await _send(c.tg_id, fmt(texts["expired"], number=order.number), session, c, reply_markup=kb)


_last_error = {"at": 0.0}


async def error_to_owner(text: str) -> None:
    """Сообщает владельцу об ошибке не чаще раза в минуту."""
    if not settings.owner_id or time.monotonic() - _last_error["at"] < 60:
        return
    _last_error["at"] = time.monotonic()
    await _send(settings.owner_id, f"⚠️ Ошибка в боте:\n<code>{escape(text[:900])}</code>")
