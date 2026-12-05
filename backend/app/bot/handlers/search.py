"""Поиск по названию, инлайн-режим «@бот пионы» и ответ на любой другой текст."""
from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardMarkup, InlineQuery, InlineQueryResultArticle, InputTextMessageContent, Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import settings
from ...models import Customer
from ...services import catalog
from ...utils import rub
from .. import ui, views
from .common import reset_flow

router = Router(name="search")
IB = ui.IB


class SearchState(StatesGroup):
    query = State()


@router.message(F.text == ui.MENU_SEARCH)
async def ask_query(message: Message, state: FSMContext) -> None:
    await reset_flow(state)
    await state.set_state(SearchState.query)
    kb = InlineKeyboardMarkup(inline_keyboard=[[IB(text="🔎 Подсказки по мере ввода",
                                                   switch_inline_query_current_chat="")]])
    await message.answer("Что ищем? Напишите название или повод: <i>пионы, белые розы, коробка, на свадьбу</i>",
                         reply_markup=kb)


async def run_search(message: Message, bot: Bot, session: AsyncSession, customer: Customer, state: FSMContext,
                     query: str) -> None:
    found = await catalog.search(session, query)
    await state.set_state(None)
    if not found:
        await message.answer(f"По запросу «{escape(query)}» ничего не нашлось 😔\nПосмотрите каталог или напишите нам: /help",
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                                 IB(text="💐 Каталог", callback_data="menu:catalog")]]))
        return
    await state.update_data(search_ids=[p.id for p in found])
    if len(found) == 1:
        await views.show_product(bot, session, customer, message.chat.id, found[0].id, "s", state=state)
        return
    kb = [[IB(text=f"{p.title} · от {rub(p.min_price)}", callback_data=ui.ProdCb(p=p.id, l="s").pack())]
          for p in found]
    await message.answer(f"🔍 Нашли {len(found)} по запросу «{escape(query)}»:",
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.message(SearchState.query, F.text)
async def got_query(message: Message, bot: Bot, session: AsyncSession, customer: Customer,
                    state: FSMContext) -> None:
    await run_search(message, bot, session, customer, state, message.text.strip())


@router.inline_query()
async def inline(q: InlineQuery, session: AsyncSession) -> None:
    text = (q.query or "").strip()
    items = await catalog.search(session, text, limit=20) if text else await catalog.products_for(session, "h")
    results = []
    base = settings.public_url.rstrip("/")
    for p in items[:20]:
        thumb = f"{base}/media/{p.photos[0]}" if p.photos else None
        results.append(InlineQueryResultArticle(
            id=str(p.id),
            title=p.title,
            description=f"от {rub(p.min_price)} · {p.description[:60]}",
            thumbnail_url=thumb if thumb and (thumb.startswith("https://") or settings.emulator) else None,
            input_message_content=InputTextMessageContent(
                message_text=f"<b>{escape(p.title)}</b>\nот {rub(p.min_price)}\n{escape(p.description)}"),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[IB(text="Открыть в боте",
                                                                   url=ui.deep_link(f"p_{p.id}"))]]),
        ))
    await q.answer(results, cache_time=30 if not settings.emulator else 0, is_personal=False)


@router.message(F.text, ~F.text.startswith("/"))
async def free_text(message: Message, bot: Bot, session: AsyncSession, customer: Customer, state: FSMContext) -> None:
    """Любой текст вне сценариев считаем поисковым запросом."""
    if await state.get_state() is not None:
        return
    await run_search(message, bot, session, customer, state, message.text.strip())


@router.message()
async def other(message: Message) -> None:
    if message.successful_payment:
        return
    await message.answer("Я понимаю текст и кнопки меню 🙂 Напишите, что ищете, или откройте каталог.",
                         reply_markup=ui.main_menu())
