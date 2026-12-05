"""API эмулятора Telegram для раздела «Бот» в админке."""
from __future__ import annotations

import re
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..bot import runtime
from ..bot.emulator import UI_CHATS, store
from ..config import settings
from .deps import Admin

router = APIRouter(prefix="/api/emu", dependencies=[Admin])


def _client():
    if not settings.emulator or runtime.emu is None:
        raise HTTPException(400, "Эмулятор выключен: бот работает в настоящем Telegram")
    return runtime.emu


def _chat_id(chat: str) -> int:
    if chat not in UI_CHATS:
        raise HTTPException(404, "Нет такого чата")
    return UI_CHATS[chat]["id"]


@router.get("/state")
async def state(since: int = -1) -> dict:
    if not settings.emulator:
        return {"enabled": False}
    if since == store.version:
        return {"enabled": True, "version": store.version, "changed": False}
    chats = {}
    for key, c in UI_CHATS.items():
        toast = store.toasts.get(c["id"])
        if toast and time.time() - toast["at"] > 6:
            toast = None
        chats[key] = {
            "user": c,
            "messages": store.messages.get(c["id"], []),
            "reply_keyboard": store.reply_kb.get(c["id"]),
            "toast": toast,
        }
    return {"enabled": True, "version": store.version, "changed": True, "chats": chats,
            "bot_username": settings.bot_username, "other_sent": store.other_sent}


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=4096)


@router.post("/{chat}/send")
async def send(chat: str, body: TextIn) -> dict:
    emu = _client()
    cid = _chat_id(chat)
    await emu.send_text(cid, body.text.strip())
    return {"ok": True, "version": store.version}


class ClickIn(BaseModel):
    message_id: int
    data: str


@router.post("/{chat}/click")
async def click(chat: str, body: ClickIn) -> dict:
    emu = _client()
    toast = await emu.click(_chat_id(chat), body.message_id, body.data)
    return {"ok": True, "toast": toast, "version": store.version}


@router.post("/{chat}/contact")
async def contact(chat: str) -> dict:
    emu = _client()
    phones = {"buyer": "+79001234567", "owner": "+79007654321"}
    await emu.send_contact(_chat_id(chat), phones.get(chat, "+79000000000"))
    return {"ok": True}


class PayIn(BaseModel):
    message_id: int


@router.post("/{chat}/pay")
async def pay(chat: str, body: PayIn) -> dict:
    emu = _client()
    return await emu.pay(_chat_id(chat), body.message_id)


class InlineIn(BaseModel):
    query: str = ""


@router.post("/{chat}/inline")
async def inline(chat: str, body: InlineIn) -> dict:
    emu = _client()
    return {"results": await emu.inline_query(_chat_id(chat), body.query.strip())}


class PickIn(BaseModel):
    result: dict


@router.post("/{chat}/inline/pick")
async def inline_pick(chat: str, body: PickIn) -> dict:
    emu = _client()
    emu.pick_inline(_chat_id(chat), body.result)
    return {"ok": True}


class StartIn(BaseModel):
    url: str


@router.post("/{chat}/open-link")
async def open_link(chat: str, body: StartIn) -> dict:
    """Ссылка вида t.me/бот?start=... внутри эмулятора открывает бота с параметром."""
    emu = _client()
    m = re.match(r"https?://t\.me/([\w_]+)\?start=([\w-]+)", body.url)
    if not m:
        raise HTTPException(400, "Это не ссылка на бота")
    await emu.send_text(_chat_id(chat), f"/start {m.group(2)}")
    return {"ok": True}


@router.post("/reset")
async def reset() -> dict:
    _client()
    store.reset()
    if runtime.dp:
        storage = runtime.dp.storage
        if hasattr(storage, "storage"):
            storage.storage.clear()  # MemoryStorage: сбрасываем состояния диалогов
    store.bump()
    return {"ok": True}
