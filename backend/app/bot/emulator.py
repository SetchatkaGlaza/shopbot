"""Эмулятор Telegram Bot API.

Бот (aiogram) работает как обычно, но вместо запросов к api.telegram.org методы
обрабатываются здесь, в памяти. Админка показывает чаты покупателя и владельца,
а действия в них (сообщения, кнопки, контакт, оплата) превращаются в настоящие
объекты Update и проходят через тот же Dispatcher, что и в боевом режиме.
"""
from __future__ import annotations

import asyncio
import itertools
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram import methods as M
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import (
    CallbackQuery, Chat, Contact, FSInputFile, InlineKeyboardMarkup, InlineQuery, InputFile, Message,
    PreCheckoutQuery, ReplyKeyboardMarkup, ReplyKeyboardRemove, SuccessfulPayment, Update, URLInputFile, User,
)

from ..config import EMU_BUYER_ID, EMU_OWNER_ID, settings

BOT_ID = 1234567890
# Демо-покупатели с такими id «заблокировали бота»: так видно, как рассылка их учитывает
def is_blocked_demo(chat_id: int) -> bool:
    return chat_id not in (EMU_BUYER_ID, EMU_OWNER_ID) and chat_id % 29 == 0


UI_CHATS = {
    "buyer": {"id": EMU_BUYER_ID, "first_name": "Анна", "last_name": "Козлова", "username": "anna_k"},
    "owner": {"id": EMU_OWNER_ID, "first_name": "Ольга", "last_name": "(владелец)", "username": "olga_pion"},
}


class EmuStore:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.messages: dict[int, list[dict]] = defaultdict(list)
        self.reply_kb: dict[int, list | None] = {}
        self.toasts: dict[int, dict] = {}
        self.inline_results: dict[int, list[dict]] = {}
        self.precheckout: dict[str, dict] = {}
        self.msg_seq: dict[int, itertools.count] = defaultdict(lambda: itertools.count(1))
        self.update_seq = itertools.count(1)
        self.version = 0
        self.other_sent = 0  # сообщений «обычным» покупателям (рассылки, напоминания)

    def bump(self) -> None:
        self.version += 1

    def find(self, chat_id: int, message_id: int) -> dict | None:
        for m in self.messages.get(chat_id, []):
            if m["id"] == message_id:
                return m
        return None

    def add(self, chat_id: int, msg: dict) -> dict:
        msg.setdefault("id", next(self.msg_seq[chat_id]))
        msg.setdefault("date", int(time.time()))
        msg["chat_id"] = chat_id
        lst = self.messages[chat_id]
        lst.append(msg)
        limit = 300 if chat_id in (EMU_BUYER_ID, EMU_OWNER_ID) else 10
        if len(lst) > limit:
            del lst[: len(lst) - limit]
        if chat_id not in (EMU_BUYER_ID, EMU_OWNER_ID) and msg["side"] == "bot":
            self.other_sent += 1
        self.bump()
        return msg


store = EmuStore()


# ---------- преобразование объектов aiogram <-> словари для админки ----------

def media_url(ref: Any) -> str:
    if isinstance(ref, FSInputFile):
        p = Path(ref.path).resolve()
        try:
            return "/media/" + p.relative_to(settings.media_dir.resolve()).as_posix()
        except ValueError:
            return ""
    if isinstance(ref, URLInputFile):
        return ref.url
    if isinstance(ref, str):
        if ref.startswith("emu:"):
            return ref[4:]
        if ref.startswith(("http://", "https://", "/media/")):
            return ref
    if isinstance(ref, InputFile):
        return ""
    return ""


def kb_to_dict(markup: Any) -> tuple[list | None, Any]:
    """Возвращает (inline_rows, reply_kb). reply_kb: list | None (без изменений) | False (убрать)."""
    if isinstance(markup, InlineKeyboardMarkup):
        rows = []
        for row in markup.inline_keyboard:
            rows.append([{
                "text": b.text,
                "data": b.callback_data,
                "url": b.url,
                "inline": b.switch_inline_query_current_chat,
                "pay": bool(b.pay),
            } for b in row])
        return rows, None
    if isinstance(markup, ReplyKeyboardMarkup):
        return None, [[{"text": b.text, "contact": bool(b.request_contact)} for b in row] for row in markup.keyboard]
    if isinstance(markup, ReplyKeyboardRemove):
        return None, False
    return None, None


def _bot_user() -> dict:
    return {"id": BOT_ID, "is_bot": True, "first_name": "Пион и Ко", "username": settings.bot_username}


def chat_dict(chat_id: int) -> dict:
    for c in UI_CHATS.values():
        if c["id"] == chat_id:
            return {"id": chat_id, "type": "private", "first_name": c["first_name"]}
    return {"id": chat_id, "type": "private", "first_name": f"user{chat_id}"}


def to_message(bot: Bot, m: dict) -> Message:
    """Сохранённое сообщение -> aiogram Message (для ответа методам и для callback_query.message)."""
    return Message.model_validate(msg_dict(m), context={"bot": bot})


def msg_dict(m: dict) -> dict:
    data: dict = {
        "message_id": m["id"],
        "date": m["date"],
        "chat": chat_dict(m["chat_id"]),
        "from": _bot_user() if m["side"] == "bot" else UI_user(m["chat_id"]),
    }
    if m.get("photo"):
        data["photo"] = [{"file_id": "emu:" + m["photo"], "file_unique_id": m["photo"][-32:] or "x",
                          "width": 800, "height": 800}]
        if m.get("text"):
            data["caption"] = m["text"]
    elif m.get("invoice"):
        inv = m["invoice"]
        data["invoice"] = {"title": inv["title"], "description": inv["description"],
                           "start_parameter": "", "currency": inv["currency"], "total_amount": inv["total"]}
    else:
        data["text"] = m.get("text") or ""
    if m.get("keyboard"):
        data["reply_markup"] = {"inline_keyboard": [[{k: v for k, v in (
            ("text", b["text"]), ("callback_data", b.get("data")), ("url", b.get("url")),
            ("switch_inline_query_current_chat", b.get("inline")), ("pay", b.get("pay") or None),
        ) if v is not None} for b in row] for row in m["keyboard"]]}
    return data


def UI_user(chat_id: int) -> dict:  # noqa: N802
    for c in UI_CHATS.values():
        if c["id"] == chat_id:
            return {"id": chat_id, "is_bot": False, "first_name": c["first_name"], "last_name": c["last_name"],
                    "username": c["username"], "language_code": "ru"}
    return {"id": chat_id, "is_bot": False, "first_name": f"user{chat_id}"}


# ---------- сессия aiogram, которая обрабатывает методы в памяти ----------

class EmulatorSession(BaseSession):
    async def close(self) -> None:
        return None

    async def stream_content(self, url, headers=None, timeout=30, chunk_size=65536, raise_for_status=True):
        if False:  # pragma: no cover
            yield b""

    async def make_request(self, bot: Bot, method: M.TelegramMethod, timeout: int | None = None):  # noqa: C901
        chat_id = getattr(method, "chat_id", None)
        if isinstance(chat_id, int) and is_blocked_demo(chat_id) and isinstance(
                method, (M.SendMessage, M.SendPhoto, M.SendInvoice)):
            raise TelegramForbiddenError(method=method, message="Forbidden: bot was blocked by the user")

        if isinstance(method, M.GetMe):
            return User.model_validate(_bot_user())

        if isinstance(method, (M.SendMessage, M.SendPhoto)):
            rows, reply = kb_to_dict(method.reply_markup)
            msg = {"side": "bot", "text": method.text if isinstance(method, M.SendMessage) else (method.caption or ""),
                   "keyboard": rows}
            if isinstance(method, M.SendPhoto):
                msg["photo"] = media_url(method.photo)
            if reply is not None:
                store.reply_kb[chat_id] = reply or None
            return to_message(bot, store.add(int(chat_id), msg))

        if isinstance(method, M.SendInvoice):
            rows, _ = kb_to_dict(method.reply_markup)
            total = sum(p.amount for p in method.prices)
            msg = {"side": "bot", "text": "", "keyboard": rows or [[{"text": f"Оплатить {total // 100:,} ₽".replace(",", " "), "pay": True}]],
                   "invoice": {"title": method.title, "description": method.description, "payload": method.payload,
                               "currency": method.currency, "total": total, "paid": False,
                               "prices": [{"label": p.label, "amount": p.amount} for p in method.prices],
                               "photo": method.photo_url or ""}}
            return to_message(bot, store.add(int(chat_id), msg))

        if isinstance(method, (M.EditMessageText, M.EditMessageCaption, M.EditMessageMedia, M.EditMessageReplyMarkup)):
            m = store.find(int(method.chat_id), int(method.message_id)) if method.chat_id else None
            if m is None:
                raise TelegramBadRequest(method=method, message="Bad Request: message to edit not found")
            if isinstance(method, M.EditMessageText):
                if m.get("photo"):
                    raise TelegramBadRequest(method=method, message="Bad Request: there is no text in the message to edit")
                m["text"] = method.text
            elif isinstance(method, M.EditMessageCaption):
                m["text"] = method.caption or ""
            elif isinstance(method, M.EditMessageMedia):
                if not m.get("photo"):
                    raise TelegramBadRequest(method=method, message="Bad Request: message can't be edited")
                m["photo"] = media_url(method.media.media)
                m["text"] = method.media.caption or ""
            # как в Telegram: правка без reply_markup убирает инлайн-кнопки
            rows, _ = kb_to_dict(method.reply_markup)
            m["keyboard"] = rows
            m["edited"] = True
            store.bump()
            return to_message(bot, m)

        if isinstance(method, M.DeleteMessage):
            lst = store.messages.get(int(method.chat_id), [])
            store.messages[int(method.chat_id)] = [x for x in lst if x["id"] != method.message_id]
            store.bump()
            return True

        if isinstance(method, M.AnswerCallbackQuery):
            if method.text:
                uid = int(method.callback_query_id.split(":")[0])
                store.toasts[uid] = {"text": method.text, "alert": bool(method.show_alert), "at": time.time()}
                store.bump()
            return True

        if isinstance(method, M.AnswerPreCheckoutQuery):
            store.precheckout[method.pre_checkout_query_id] = {"ok": method.ok, "error": method.error_message}
            return True

        if isinstance(method, M.AnswerInlineQuery):
            uid = int(method.inline_query_id.split(":")[0])
            res = []
            for r in method.results:
                imc = getattr(r, "input_message_content", None)
                rows, _ = kb_to_dict(getattr(r, "reply_markup", None))
                res.append({"id": r.id, "title": getattr(r, "title", ""), "description": getattr(r, "description", ""),
                            "thumb": getattr(r, "thumbnail_url", "") or "",
                            "text": getattr(imc, "message_text", "") if imc else "", "keyboard": rows})
            store.inline_results[uid] = res
            store.bump()
            return True

        if isinstance(method, M.SendMediaGroup):
            return [to_message(bot, store.add(int(method.chat_id), {"side": "bot", "photo": media_url(x.media),
                                                                  "text": x.caption or ""})) for x in method.media]

        # setMyCommands, deleteWebhook, sendChatAction и прочее: просто «успешно»
        return True


# ---------- действия пользователя в админке -> Update -> Dispatcher ----------

class EmulatorClient:
    def __init__(self, bot: Bot, dp: Dispatcher) -> None:
        self.bot = bot
        self.dp = dp
        self.lock = asyncio.Lock()

    async def _feed(self, **kw) -> None:
        upd = Update.model_validate({"update_id": next(store.update_seq), **kw}, context={"bot": self.bot})
        async with self.lock:
            await self.dp.feed_update(self.bot, upd)

    def _user_msg(self, chat_id: int, **extra) -> dict:
        m = store.add(chat_id, {"side": "user", **{k: v for k, v in extra.items() if k in ("text", "contact")}})
        return m

    async def send_text(self, chat_id: int, text: str) -> None:
        m = self._user_msg(chat_id, text=text)
        await self._feed(message={"message_id": m["id"], "date": m["date"], "chat": chat_dict(chat_id),
                                  "from": UI_user(chat_id), "text": text})

    async def send_contact(self, chat_id: int, phone: str) -> None:
        u = UI_user(chat_id)
        m = self._user_msg(chat_id, text=f"📱 {phone}", contact=True)
        await self._feed(message={"message_id": m["id"], "date": m["date"], "chat": chat_dict(chat_id), "from": u,
                                  "contact": {"phone_number": phone, "first_name": u["first_name"], "user_id": chat_id}})

    async def click(self, chat_id: int, message_id: int, data: str) -> dict | None:
        m = store.find(chat_id, message_id)
        if m is None:
            return None
        store.toasts.pop(chat_id, None)
        await self._feed(callback_query={
            "id": f"{chat_id}:{next(store.update_seq)}", "from": UI_user(chat_id), "chat_instance": str(chat_id),
            "message": msg_dict(m), "data": data,
        })
        return store.toasts.get(chat_id)

    async def pay(self, chat_id: int, message_id: int) -> dict:
        m = store.find(chat_id, message_id)
        if not m or not m.get("invoice"):
            return {"ok": False, "error": "Счёт не найден"}
        inv = m["invoice"]
        if inv.get("paid"):
            return {"ok": False, "error": "Счёт уже оплачен"}
        qid = f"{chat_id}:pcq{next(store.update_seq)}"
        await self._feed(pre_checkout_query={"id": qid, "from": UI_user(chat_id), "currency": inv["currency"],
                                             "total_amount": inv["total"], "invoice_payload": inv["payload"]})
        ans = store.precheckout.pop(qid, {"ok": False, "error": "Бот не ответил на запрос оплаты"})
        if not ans["ok"]:
            return {"ok": False, "error": ans.get("error") or "Оплата отклонена"}
        inv["paid"] = True
        store.bump()
        # служебное сообщение об успешной оплате в чате не показываем, только передаём боту
        await self._feed(message={
            "message_id": next(store.msg_seq[chat_id]), "date": int(time.time()), "chat": chat_dict(chat_id), "from": UI_user(chat_id),
            "successful_payment": {"currency": inv["currency"], "total_amount": inv["total"],
                                   "invoice_payload": inv["payload"],
                                   "telegram_payment_charge_id": f"emu_{qid}",
                                   "provider_payment_charge_id": f"emu_yk_{qid}"},
        })
        return {"ok": True}

    async def inline_query(self, chat_id: int, query: str) -> list[dict]:
        store.inline_results.pop(chat_id, None)
        await self._feed(inline_query={"id": f"{chat_id}:iq{next(store.update_seq)}", "from": UI_user(chat_id),
                                       "query": query, "offset": "", "chat_type": "private"})
        return store.inline_results.get(chat_id, [])

    def pick_inline(self, chat_id: int, result: dict) -> None:
        store.add(chat_id, {"side": "user", "text": result.get("text") or result.get("title"),
                            "keyboard": result.get("keyboard"), "via_bot": settings.bot_username})


# Используются типы ниже только для подсказок IDE
_ = (CallbackQuery, Chat, Contact, InlineQuery, PreCheckoutQuery, SuccessfulPayment)
