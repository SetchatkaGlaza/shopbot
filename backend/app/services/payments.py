"""Оплата: страница ЮKassa по ссылке, проверка уведомлений, демо-оплата и данные для Telegram Payments."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import uuid

import httpx

from ..config import settings
from ..models import Order
from ..utils import rub
from . import receipt as receipt_svc

# Адреса, с которых ЮKassa присылает HTTP-уведомления (документация ЮKassa, раздел «Входящие уведомления»)
YOOKASSA_NETWORKS = [ipaddress.ip_network(n) for n in (
    "185.71.76.0/27", "185.71.77.0/27", "77.75.153.0/25", "77.75.156.11/32", "77.75.156.35/32",
    "77.75.154.128/25", "2a02:5180::/32",
)]

# Можно подменить в тестах (httpx.MockTransport)
transport: httpx.AsyncBaseTransport | None = None


def ip_allowed(ip: str | None) -> bool:
    if not settings.yookassa_check_ip:
        return True
    try:
        addr = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return False
    return any(addr in net for net in YOOKASSA_NETWORKS)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=settings.yookassa_api,
        auth=(settings.yookassa_shop_id, settings.yookassa_secret_key),
        timeout=15,
        transport=transport,
    )


def _amount(kop: int) -> dict:
    return {"value": f"{kop // 100}.{kop % 100:02d}", "currency": "RUB"}


def amount_to_kop(amount: dict) -> int:
    r, _, k = str(amount.get("value", "0")).partition(".")
    return int(r) * 100 + int((k + "00")[:2])


async def create_yookassa_payment(order: Order, return_url: str) -> tuple[str, str]:
    """Создаёт платёж в ЮKassa. Возвращает (payment_id, confirmation_url)."""
    body = {
        "amount": _amount(order.total),
        "capture": True,
        "confirmation": {"type": "redirect", "return_url": return_url},
        "description": f"Заказ №{order.number}",
        "metadata": {"order_id": str(order.id)},
        "receipt": receipt_svc.receipt_for_order(order),
    }
    async with _client() as cli:
        r = await cli.post("/payments", json=body, headers={"Idempotence-Key": f"order-{order.id}-{uuid.uuid4().hex[:8]}"})
        r.raise_for_status()
        data = r.json()
    return data["id"], data["confirmation"]["confirmation_url"]


async def fetch_payment(payment_id: str) -> dict:
    async with _client() as cli:
        r = await cli.get(f"/payments/{payment_id}")
        r.raise_for_status()
        return r.json()


async def verify_notification(payload: dict, order_lookup) -> tuple[Order | None, str]:
    """Проверяет уведомление ЮKassa: повторно запрашивает платёж по API и сверяет сумму и заказ.

    order_lookup: async-функция order_id -> Order | None.
    Возвращает (заказ, причина отказа). Заказ возвращается только для успешной оплаты.
    """
    obj = payload.get("object") or {}
    if payload.get("event") != "payment.succeeded" or not obj.get("id"):
        return None, "ignored"
    try:
        payment = await fetch_payment(obj["id"])
    except httpx.HTTPError:
        return None, "api_error"
    if payment.get("status") != "succeeded" or not payment.get("paid", True):
        return None, "not_succeeded"
    order_id = (payment.get("metadata") or {}).get("order_id")
    if not order_id or not str(order_id).isdigit():
        return None, "no_order"
    order = await order_lookup(int(order_id))
    if order is None:
        return None, "no_order"
    if amount_to_kop(payment.get("amount") or {}) != order.total:
        return None, "amount_mismatch"
    return order, ""


# --- Демо-оплата (без ЮKassa): подписанная ссылка на локальную страницу ---

def demo_sig(order_id: int) -> str:
    key = settings.get_jwt_secret().encode()
    return hmac.new(key, f"demo-pay:{order_id}".encode(), hashlib.sha256).hexdigest()[:24]


def demo_url(order: Order) -> str:
    return f"{settings.public_url.rstrip('/')}/pay/demo/{order.id}?sig={demo_sig(order.id)}"


# --- Telegram Payments ---

def invoice_payload(order: Order) -> str:
    return f"order:{order.id}"


def provider_data(order: Order) -> str:
    """ЮKassa в Telegram принимает чек в provider_data."""
    return json.dumps({"receipt": receipt_svc.receipt_for_order(order)}, ensure_ascii=False)


def payment_title(order: Order) -> str:
    return f"Заказ №{order.number} · {rub(order.total)}"
