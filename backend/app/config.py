"""Настройки из переменных окружения и файла .env (см. .env.example в корне проекта)."""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
APP_DIR = BACKEND_DIR / "app"

EMULATOR_TOKEN = "1234567890:AAEmulatorTokenLocalDemoOnly_ShopBot"
EMU_BUYER_ID = 7000001
EMU_OWNER_ID = 7000000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Telegram
    bot_token: str = ""
    bot_username: str = "pion_i_ko_bot"
    owner_chat_id: int | None = None
    webhook_url: str = ""
    webhook_secret: str = "change-me-long-random-string"

    # Оплата
    payments_provider_token: str = ""
    yookassa_shop_id: str = ""
    yookassa_secret_key: str = ""
    yookassa_check_ip: bool = True
    yookassa_api: str = "https://api.yookassa.ru/v3"
    receipt_vat_code: int = 1
    receipt_tax_system: int = 2
    public_url: str = "http://localhost:8020"

    # Админка
    admin_login: str = "admin"
    admin_password: str = "admin123"
    jwt_secret: str = ""
    jwt_ttl_hours: int = 72

    # База
    database_url: str = ""
    redis_url: str = ""
    data_dir: Path = BACKEND_DIR / "data"

    # Логика
    shop_timezone: str = "Europe/Moscow"
    payment_reminder_min: int = 15
    payment_timeout_min: int = 30
    throttle_per_sec: float = 4
    broadcast_rate: float = 25
    seed_demo: bool = True
    port: int = 8020
    # Для тестов: не запускать фоновые задачи и опрос Telegram
    background_tasks: bool = True

    @field_validator("owner_chat_id", mode="before")
    @classmethod
    def _empty_none(cls, v):
        return None if v in ("", None) else v

    @field_validator("data_dir", mode="before")
    @classmethod
    def _data_dir(cls, v):
        p = Path(v) if v else BACKEND_DIR / "data"
        if not p.is_absolute():
            # относительные пути считаем от корня проекта (как в .env.example)
            p = (ROOT_DIR / p).resolve()
        return p

    # --- производные значения ---
    @property
    def emulator(self) -> bool:
        return not self.bot_token

    @property
    def token(self) -> str:
        return self.bot_token or EMULATOR_TOKEN

    @property
    def owner_id(self) -> int:
        if self.emulator:
            return EMU_OWNER_ID
        return int(self.owner_chat_id or 0)

    @property
    def yookassa_enabled(self) -> bool:
        return bool(self.yookassa_shop_id and self.yookassa_secret_key)

    @property
    def db_url(self) -> str:
        url = self.database_url.strip()
        if not url:
            return f"sqlite+aiosqlite:///{self.data_dir / 'shop.db'}"
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]
        if url.startswith("sqlite:///"):
            url = "sqlite+aiosqlite:///" + url[len("sqlite:///"):]
        return url

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    def get_jwt_secret(self) -> str:
        if self.jwt_secret:
            return self.jwt_secret
        self.data_dir.mkdir(parents=True, exist_ok=True)
        f = self.data_dir / ".jwt_secret"
        if not f.exists():
            f.write_text(secrets.token_urlsafe(48))
        return f.read_text().strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
