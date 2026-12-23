# Backend API

Начальный каркас API на FastAPI.

## Локальный запуск без Docker

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Откройте:
- Проверка API: http://127.0.0.1:8000/health
- Документация API: http://127.0.0.1:8000/docs

## Запуск всей инфраструктуры на VPS

1. Установите Docker Engine и Docker Compose plugin.
2. В корне проекта скопируйте `.env.example` в `.env`.
3. Установите в `.env` длинный случайный пароль для PostgreSQL.
4. Запустите: `docker compose up -d --build`.
5. Проверьте локально на сервере: `curl http://127.0.0.1:8000/health`.

Порт API привязан к 127.0.0.1 и не выставлен напрямую в интернет. Для публичного HTTPS-доступа позже настроим reverse proxy (например, Caddy или Nginx) и домен.

Важно: это только технический каркас. CRM, авторизация, хранение заявок, платежи и обработка персональных данных ещё не реализованы. Не подключайте к нему реальные данные клиентов до настройки защиты, резервного копирования и проверки требований законодательства.
