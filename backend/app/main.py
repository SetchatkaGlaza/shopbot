"""Точка входа: API админки, бот, фоновые задачи и собранный фронтенд в одном процессе."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from .api import clients, core, emulator_api, marketing, orders, products, settings_api, webhooks
from .bot import runtime
from .config import APP_DIR, settings
from .db import init_db, session_scope
from .models import Product
from .services import scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("shopbot")
WEB_DIR = APP_DIR / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    await init_db()
    if settings.seed_demo:
        async with session_scope() as s:
            empty = not await s.scalar(select(func.count(Product.id)))
        if empty:
            from .seed import seed

            log.info("Пустая база: загружаю демо-магазин «Пион и Ко»…")
            await seed()
    if settings.admin_password == "admin123" and not settings.emulator:
        log.warning("Стандартный пароль админки! Смените ADMIN_PASSWORD в .env")
    runtime.build()
    tasks: list[asyncio.Task] = []
    if settings.background_tasks or settings.emulator:
        await runtime.start()
        tasks.append(asyncio.create_task(scheduler.loop()))
    log.info("Админка: http://localhost:%s (логин %s)", settings.port, settings.admin_login)
    yield
    for t in tasks:
        t.cancel()
    await runtime.stop()


app = FastAPI(title="ShopBot API", version="1.0.0", lifespan=lifespan,
              description="API веб-админки ShopBot. Авторизация: POST /api/auth/login → Bearer-токен.")

for r in (core.router, products.router, orders.router, clients.router, marketing.router, settings_api.router,
          emulator_api.router, webhooks.router):
    app.include_router(r)

settings.media_dir.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
if (WEB_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str, request: Request):
    if path.startswith(("api/", "media/", "pay/", "tg/", "payments/")):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    f = WEB_DIR / path
    if path and f.is_file() and WEB_DIR in f.resolve().parents:
        return FileResponse(f)
    index = WEB_DIR / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Админка не собрана: запустите scripts/run.sh --build"}, status_code=503)
