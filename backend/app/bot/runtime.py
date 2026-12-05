"""Создание бота и диспетчера, запуск в одном из режимов: эмулятор, long polling или вебхук."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault

from ..config import settings
from .emulator import EmulatorClient, EmulatorSession

log = logging.getLogger("shopbot.bot")

bot: Bot | None = None
dp: Dispatcher | None = None
emu: EmulatorClient | None = None
_polling: asyncio.Task | None = None
status = {"mode": "", "running": False, "error": "", "username": settings.bot_username}


def _storage() -> BaseStorage:
    if settings.redis_url:
        try:
            from aiogram.fsm.storage.redis import RedisStorage

            return RedisStorage.from_url(settings.redis_url)
        except Exception as e:  # noqa: BLE001
            log.warning("Redis недоступен (%s), состояния диалогов будут в памяти", e)
    return MemoryStorage()


def build() -> tuple[Bot, Dispatcher]:
    global bot, dp, emu
    from .handlers import setup_routers
    from .middlewares import setup_middlewares

    session = EmulatorSession() if settings.emulator else None
    bot = Bot(settings.token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML,
                                                                             link_preview_is_disabled=True))
    dp = Dispatcher(storage=_storage())
    setup_middlewares(dp)
    setup_routers(dp)
    emu = EmulatorClient(bot, dp) if settings.emulator else None
    return bot, dp


def get_bot() -> Bot:
    if bot is None:
        build()
    return bot  # type: ignore[return-value]


COMMANDS = [BotCommand(command="start", description="Главное меню"),
            BotCommand(command="catalog", description="Каталог"),
            BotCommand(command="cart", description="Корзина"),
            BotCommand(command="orders", description="Мои заказы"),
            BotCommand(command="help", description="Связаться с нами")]
OWNER_COMMANDS = COMMANDS + [BotCommand(command="stats", description="Продажи сегодня и за неделю"),
                             BotCommand(command="active", description="Активные заказы"),
                             BotCommand(command="stock", description="Заканчивается на складе")]


async def start() -> None:
    global _polling
    b, d = (bot, dp) if bot and dp else build()
    if settings.emulator:
        status.update(mode="emulator", running=True)
        log.info("BOT_TOKEN не указан: бот работает в эмуляторе (раздел «Бот» в админке)")
        return
    try:
        me = await b.get_me()
        status["username"] = me.username or settings.bot_username
        await b.set_my_commands(COMMANDS, scope=BotCommandScopeDefault())
        if settings.owner_id:
            try:
                await b.set_my_commands(OWNER_COMMANDS, scope=BotCommandScopeChat(chat_id=settings.owner_id))
            except Exception:  # noqa: BLE001
                log.warning("Не удалось задать команды владельца: напишите боту /start с аккаунта владельца")
        if settings.webhook_url:
            url = settings.webhook_url.rstrip("/") + "/tg/webhook"
            await b.set_webhook(url, secret_token=settings.webhook_secret,
                                allowed_updates=d.resolve_used_update_types(), drop_pending_updates=False)
            status.update(mode="webhook", running=True)
            log.info("Вебхук Telegram: %s", url)
        else:
            await b.delete_webhook(drop_pending_updates=False)
            _polling = asyncio.create_task(d.start_polling(b, handle_signals=False, close_bot_session=False,
                                                           allowed_updates=d.resolve_used_update_types()))
            status.update(mode="polling", running=True)
            log.info("Бот @%s запущен (long polling)", status["username"])
    except Exception as e:  # noqa: BLE001
        status.update(running=False, error=str(e))
        log.exception("Не удалось запустить бота")


async def stop() -> None:
    global _polling
    if dp and _polling:
        try:
            await dp.stop_polling()
        except Exception:  # noqa: BLE001
            pass
        _polling.cancel()
        _polling = None
    if bot:
        await bot.session.close()
