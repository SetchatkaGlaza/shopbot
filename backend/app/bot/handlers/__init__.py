"""Роутеры бота. Порядок важен: сначала владелец и оплата, в конце поиск по свободному тексту."""
from aiogram import Dispatcher

from . import cart, catalog, checkout, common, orders, owner, payments, search


def setup_routers(dp: Dispatcher) -> None:
    dp.include_routers(
        owner.router,
        payments.router,
        common.router,
        checkout.router,
        cart.router,
        catalog.router,
        orders.router,
        search.router,
    )
