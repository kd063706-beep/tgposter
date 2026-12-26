# TG Poster — сервис автопостинга в Telegram

Сервис для создания, пересылки, редактирования и периодического автопостинга в чаты и каналы Telegram.

## Возможности
- **Гибридная отправка:** поддержка нескольких личных Telegram-аккаунтов (Userbot / MTProto через Telethon) и нескольких ботов (Bot API).
- **Telegram-бот + Mini App:** пересылайте готовые посты (включая альбомы и форматирование) прямо в бота, а редактируйте текст/медиа, управляйте чатами, папками и кампаниями в Mini App.
- **Копирование или репост (Forward):** выбор режима публикации для каждого пересланного поста.
- **Гибкий автопостинг:** периодический интервал с случайным разбросом (jitter), ротация нескольких постов (`по очереди`, `случайный`, `все подряд`), настраиваемая пауза между чатами.
- **Умный пропуск ошибок:** при временных ограничениях (`SlowModeWait`, `FloodWait`, временный мут) чат пропускается до истечения таймера; при постоянных (бан, кик, нет прав) — помечается проблемным с уведомлением в Telegram-бота.

---

## Запуск на VPS (Docker Compose + автоматический HTTPS)

1. Скопируйте `.env.example` в `.env` и заполните параметры:
   ```bash
   cp .env.example .env
   ```
   - `PANEL_BOT_TOKEN` — токен главного бота от `@BotFather`.
   - `ALLOWED_USER_IDS` — ваш Telegram ID (узнать у `@userinfobot`), можно несколько через запятую.
   - `TELEGRAM_API_ID` и `TELEGRAM_API_HASH` — с https://my.telegram.org/apps (нужны для Userbot).
   - `ENCRYPTION_KEY` — сгенерируйте ключ шифрования:
     ```bash
     python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
     ```
   - `DOMAIN` и `WEBAPP_URL` — ваш домен, направленный A-записью на IP сервера (например `DOMAIN=poster.example.com`, `WEBAPP_URL=https://poster.example.com`).

2. Соберите и запустите контейнеры:
   ```bash
   docker compose up -d --build
   ```

3. Откройте вашего бота в Telegram, нажмите `/start` и перейдите в Mini App.

---

## Локальный запуск для разработки

### Backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Создайте .env в корне или в backend/ (для локального браузера поставьте DEV_MODE=true)
uvicorn app.main:app --reload --port 8000
```

### Frontend (Telegram Mini App)
```bash
cd frontend
npm install
npm run dev
```
Для тестирования Mini App прямо внутри Telegram с локального ПК можно пробросить порт через Cloudflare Tunnel (`cloudflared tunnel --url http://localhost:8000`) и указать полученный HTTPS-адрес в `WEBAPP_URL`.

### Тесты
```bash
cd backend
pytest
```
