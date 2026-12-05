# Публикация на GitHub

Репозиторий уже создан: **github.com/SetchatkaGlaza/shopbot** (пустой). Ниже всё, что нужно, чтобы залить проект и красиво оформить страницу.

## 1. Залить код (Git Bash)

1. Распакуйте архив `shopbot.zip`, например в `C:\Projects\shopbot`.
2. Откройте папку `shopbot`, кликните правой кнопкой по пустому месту → **Open Git Bash here**.
3. Вставьте команды по одной (вставка в Git Bash: `Shift + Insert`):

```bash
git init
git add .
git update-index --chmod=+x scripts/run.sh scripts/test.sh
git commit -m "ShopBot: Telegram-магазин с оплатой ЮKassa и веб-админкой"
git branch -M main
git remote add origin https://github.com/SetchatkaGlaza/shopbot.git
git push -u origin main
```

Строка с `--chmod=+x` нужна, чтобы на Linux и macOS скрипты запускались без лишних команд.

Если Git попросит войти, откроется окно браузера: нажмите **Sign in with your browser** и подтвердите.

Проверка: откройте страницу репозитория. Должен показаться README с картинками. Через 2–3 минуты во вкладке **Actions** появится зелёная галочка: это прошли автотесты.

Дальнейшие правки заливаются тремя командами:

```bash
git add .
git commit -m "что поменяли"
git push
```

## 2. Оформить страницу репозитория

**Описание и темы.** На странице репозитория справа, у блока **About**, нажмите шестерёнку ⚙ и заполните:

- **Description:**
  ```text
  Интернет-магазин в Telegram: каталог, корзина, промокоды, доставка, оплата ЮKassa с чеком 54-ФЗ, уведомления владельцу и веб-админка с канбаном. aiogram 3 + FastAPI + React.
  ```
- **Topics** (вводите по одной, после каждой Enter):
  ```text
  telegram-bot aiogram aiogram3 fastapi react typescript tailwindcss yookassa e-commerce telegram-shop sqlalchemy docker python
  ```
- Галочки **Releases** и **Packages** можно снять, **Deployments** тоже.
- **Save changes**.

**Картинка для ссылок.** Когда ссылку на репозиторий отправляют в Telegram или ВК, показывается превью. Чтобы там была красивая картинка:
**Settings** (вкладка вверху репозитория) → блок **Social preview** → **Edit** → **Upload an image** → выберите `docs/github/social-preview.jpg`.

**Закрепить в профиле.** Откройте свой профиль github.com/SetchatkaGlaza → **Customize your pins** → отметьте `shopbot` → **Save pins**.

## 3. Что не попадёт в репозиторий

Файл `.gitignore` уже настроен: не заливаются `.env` (там ваши ключи), `.venv`, `node_modules`, база `backend/data/` и архивы `*.zip`. Ключи бота и ЮKassa держите только в `.env`, в репозиторий кладётся лишь образец `.env.example`.

## 4. Автотесты на GitHub (CI)

Файл `.github/workflows/ci.yml` запускается сам при каждом `git push`:

- тесты бэкенда на SQLite и на PostgreSQL 17;
- проверка типов и сборка админки на Node 22.

Значок статуса для README (по желанию, вставьте строкой под заголовком):

```markdown
[![CI](https://github.com/SetchatkaGlaza/shopbot/actions/workflows/ci.yml/badge.svg)](https://github.com/SetchatkaGlaza/shopbot/actions/workflows/ci.yml)
```
