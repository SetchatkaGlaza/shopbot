"""Вебхук Telegram, уведомления ЮKassa и демо-страница оплаты."""
from __future__ import annotations

import hmac
import logging

from aiogram.types import Update
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from ..bot import notify, runtime
from ..config import settings
from ..db import session_scope
from ..models import Order
from ..services import orders as order_svc
from ..services import payments
from . import pay_page

router = APIRouter()
log = logging.getLogger("shopbot.webhooks")


@router.post("/tg/webhook")
async def telegram_webhook(request: Request) -> JSONResponse:
    secret = request.headers.get("x-telegram-bot-api-secret-token", "")
    if not hmac.compare_digest(secret, settings.webhook_secret):
        raise HTTPException(403, "bad secret")
    bot = runtime.get_bot()
    upd = Update.model_validate(await request.json(), context={"bot": bot})
    await runtime.dp.feed_update(bot, upd)
    return JSONResponse({"ok": True})


def client_ip(request: Request) -> str:
    # за nginx/Caddy адрес приходит в X-Forwarded-For (uvicorn запущен с --proxy-headers)
    return request.client.host if request.client else ""


@router.post("/payments/yookassa")
async def yookassa_webhook(request: Request) -> JSONResponse:
    if not payments.ip_allowed(client_ip(request)):
        log.warning("ЮKassa: уведомление с чужого IP %s", client_ip(request))
        raise HTTPException(403, "forbidden")
    try:
        payload = await request.json()
    except ValueError:
        raise HTTPException(400, "bad json") from None
    async with session_scope() as s:
        async def lookup(oid: int):
            return await s.get(Order, oid)

        order, reason = await payments.verify_notification(payload, lookup)
        if order is None:
            if reason not in ("ignored",):
                log.warning("ЮKassa: уведомление отклонено (%s)", reason)
            # 200, чтобы ЮKassa не повторяла заведомо неподходящие уведомления
            return JSONResponse({"ok": False, "reason": reason})
        if await order_svc.mark_paid(s, order, "yookassa", payload["object"]["id"]):
            await notify.order_paid(s, order)
    return JSONResponse({"ok": True})


@router.get("/pay/demo/{oid}", response_class=HTMLResponse)
async def demo_page(oid: int, sig: str = "") -> HTMLResponse:
    if not hmac.compare_digest(sig, payments.demo_sig(oid)):
        raise HTTPException(403, "Неверная ссылка")
    async with session_scope() as s:
        order = await s.get(Order, oid)
        if not order:
            raise HTTPException(404, "Заказ не найден")
        if order.paid_at:
            return HTMLResponse(pay_page.render(order, "paid"))
        return HTMLResponse(pay_page.render(order, "form", sig))


@router.post("/pay/demo/{oid}", response_class=HTMLResponse)
async def demo_pay(oid: int, sig: str = Form("")) -> HTMLResponse:
    if not hmac.compare_digest(sig, payments.demo_sig(oid)):
        raise HTTPException(403, "Неверная ссылка")
    async with session_scope() as s:
        order = await s.get(Order, oid)
        if not order:
            raise HTTPException(404, "Заказ не найден")
        from ..bot.handlers.payments import can_pay

        err = await can_pay(s, order, order.total)
        if err and not order.paid_at:
            return HTMLResponse(pay_page.render(order, "form", sig, err))
        if await order_svc.mark_paid(s, order, "demo", f"demo-{oid}"):
            await notify.order_paid(s, order)
        return HTMLResponse(pay_page.render(order, "just_paid"))
