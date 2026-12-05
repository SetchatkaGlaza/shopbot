"""Фоновые задачи: напоминание об оплате и снятие брони с неоплаченных заказов."""
from __future__ import annotations

import asyncio
import logging

from ..config import settings
from ..db import session_scope
from . import orders as order_svc

log = logging.getLogger("shopbot.scheduler")


async def tick() -> dict:
    from ..bot import notify

    done = {"reminded": 0, "expired": 0}
    async with session_scope() as s:
        for o in await order_svc.due_expired(s):
            if await order_svc.expire(s, o):
                await notify.expired(s, o)
                done["expired"] += 1
        left = max(1, settings.payment_timeout_min - settings.payment_reminder_min)
        for o in await order_svc.due_reminders(s):
            o.reminder_sent = True
            await notify.reminder(s, o, left)
            done["reminded"] += 1
    return done


async def loop(interval: float = 30) -> None:
    while True:
        try:
            await tick()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("scheduler tick failed")
        await asyncio.sleep(interval)
