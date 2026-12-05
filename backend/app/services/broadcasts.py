"""Рассылки: отправка с учётом лимитов Telegram и тех, кто заблокировал бота."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import session_scope
from ..models import Broadcast, Customer, Order, utcnow
from . import segments

log = logging.getLogger("shopbot.broadcast")
_running: set[int] = set()
ATTRIBUTION = timedelta(days=3)  # заказ считается «после рассылки», если оплачен в течение 3 дней


def keyboard(b: Broadcast) -> InlineKeyboardMarkup | None:
    if b.button_text and b.button_url:
        return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=b.button_text, url=b.button_url)]])
    return None


async def send_one(bot: Bot, chat_id: int, b: Broadcast, photo_ref: list) -> None:
    """photo_ref: [file_id | None] — после первой отправки используем file_id, чтобы не грузить фото заново."""
    kb = keyboard(b)
    if b.photo:
        photo = photo_ref[0] or FSInputFile(settings.media_dir / b.photo)
        msg = await bot.send_photo(chat_id, photo, caption=b.text, reply_markup=kb)
        if not photo_ref[0] and msg.photo:
            photo_ref[0] = msg.photo[-1].file_id
    else:
        await bot.send_message(chat_id, b.text, reply_markup=kb)


async def run(bot: Bot, broadcast_id: int, rate: float | None = None) -> None:
    if broadcast_id in _running:
        return
    _running.add(broadcast_id)
    try:
        async with session_scope() as s:
            b = await s.get(Broadcast, broadcast_id)
            if not b or b.status == "done":
                return
            ids = [c.tg_id for c in (await s.execute(segments.query(b.segment))).scalars()]
            b.status, b.total, b.started_at = "sending", len(ids), utcnow()
            b.sent = b.failed = b.blocked = 0
            snapshot = Broadcast(text=b.text, photo=b.photo, button_text=b.button_text, button_url=b.button_url)
        delay = 1.0 / float(rate or settings.broadcast_rate or 25)
        sent = failed = blocked = 0
        photo_ref: list = [None]
        blocked_ids: list[int] = []
        delivered: list[int] = []
        for n, chat_id in enumerate(ids, 1):
            for _attempt in range(3):
                try:
                    await send_one(bot, chat_id, snapshot, photo_ref)
                    sent += 1
                    delivered.append(chat_id)
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after + 0.5)
                except TelegramForbiddenError:
                    blocked += 1
                    blocked_ids.append(chat_id)
                    break
                except TelegramBadRequest as e:
                    log.info("broadcast %s: %s -> %s", broadcast_id, chat_id, e)
                    failed += 1
                    break
                except Exception:  # noqa: BLE001
                    log.exception("broadcast send failed")
                    failed += 1
                    break
            if n % 25 == 0 or n == len(ids):
                async with session_scope() as s:
                    await s.execute(update(Broadcast).where(Broadcast.id == broadcast_id)
                                    .values(sent=sent, failed=failed, blocked=blocked))
                    if blocked_ids:
                        await s.execute(update(Customer).where(Customer.tg_id.in_(blocked_ids)).values(blocked=True))
                        blocked_ids.clear()
            await asyncio.sleep(delay)
        async with session_scope() as s:
            await s.execute(update(Broadcast).where(Broadcast.id == broadcast_id).values(
                sent=sent, failed=failed, blocked=blocked, status="done", finished_at=utcnow(), recipients=delivered))
    finally:
        _running.discard(broadcast_id)



async def refresh_orders_after(session: AsyncSession, b: Broadcast) -> None:
    """Пересчитывает «заказов после рассылки», пока не закончилось окно атрибуции (+ запас в сутки)."""
    if b.status != "done" or not b.started_at or not b.recipients:
        return
    if utcnow() - b.started_at > ATTRIBUTION + timedelta(days=1):
        return
    end = b.started_at + ATTRIBUTION
    total = 0
    ids = list(b.recipients)
    for i in range(0, len(ids), 5000):  # ограничение числа параметров в SQLite
        total += int(await session.scalar(
            select(func.count(Order.id)).join(Customer, Order.customer_id == Customer.id).where(
                Customer.tg_id.in_(ids[i:i + 5000]), Order.paid_at.is_not(None),
                Order.paid_at >= b.started_at, Order.paid_at <= end)
        ) or 0)
    b.orders_after = total
