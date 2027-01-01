# Backend

FastAPI API для портала 327 Star Corp.

## Структура

- `app/main.py` - сборка приложения: CORS, static uploads, подключение роутеров, startup sync.
- `app/routers/` - HTTP endpoints по зонам: auth, soldiers, forms, docs, admin.
- `app/services/` - бизнес-логика и внешние интеграции, например Google Sheets sync и сборка auth response.
- `app/repositories/` - работа с хранилищами: SQLite, JSON форм, JSON документации, пользователи.
- `app/schemas/` - Pydantic-схемы запросов и ответов.
- `app/utils/` - технические helpers, сейчас токены и auth guards.
- `app/config.py` - настройки из env.
- `data/` - локальные runtime-данные при запуске без Docker.

## Google Sheets

Backend читает таблицу через Google Sheets API от имени service account.

- `.creditials.json` - JSON-ключ service account рядом с `.env`; файл секретный и игнорируется git.
- `GOOGLE_SERVICE_ACCOUNT_FILE=.creditials.json` - путь к ключу.
- `GOOGLE_SHEET_ID` - ID таблицы из URL.
- `GOOGLE_SHEET_GID` - gid листа; используется, если `GOOGLE_SHEET_RANGE` пустой.
- `GOOGLE_SHEET_RANGE` - необязательный явный диапазон, например `'Личный состав'!A:Z`; если пустой, читается весь лист по `GOOGLE_SHEET_GID`.

Service account должен быть добавлен в таблицу как `Viewer`. После этого таблицу можно закрыть от общего доступа.

## Журнал синхронизации

В логах Uvicorn ищи `Google Sheets sync=`. У каждого запуска свой идентификатор и источник (`startup`, `schedule`, `admin` или `system`). Для каждого листа журнал показывает число сохранённых строк и длительность, тип ошибки или причину пропуска. Для состава считаются уникальные позывные, для остальных листов — все полученные строки, включая заголовки.

## Принудительная синхронизация

`POST /api/system/sync` обновляет все листы (состав, компетенции, онлайн, медали) без админ-сессии. Для доступа задай отдельный случайный ключ `SYNC_SECRET`. При пустом ключе или совпадении с `TOKEN_SECRET` маршрут отключён. Передай ключ в заголовке `X-Token-Secret`:

```bash
curl -X POST http://127.0.0.1:8000/api/system/sync \
  -H "X-Token-Secret: $SYNC_SECRET"
```

Ответ содержит количество прочитанных строк и ошибки:

```json
{"soldiers": 42, "competencies": 120, "online": 80, "medals": 15, "errors": {}, "synced_at": "2026-10-07T20:00:00+00:00"}
```

## Верификация через Discord

Код подтверждения отправляется напрямую через Discord API. Укажи токен бота в `DISCORD_BOT_TOKEN` в файле `backend/.env`.

## Безопасность и прод-настройки

- `COOKIE_SECURE=true` ставь на сервере с HTTPS. Для локального HTTP оставляй `false`, иначе браузер не сохранит auth-cookie.
- `COOKIE_SAMESITE=lax` подходит для обычного сценария, где frontend и API живут на одном сайте. Не ставь `none` без HTTPS.
- `MAX_UPLOAD_PIXELS=20000000` ограничивает разрешение загружаемых изображений и защищает обработчик от image-decompression bomb.
- `CORS_ORIGINS` должен содержать только реальные адреса frontend, например `https://example.com`.
- `TRUSTED_PROXY_IPS` заполняй только IP reverse proxy, которому можно доверять `X-Forwarded-For`. Если пусто, backend использует прямой IP клиента.
- `TOKEN_SECRET` должен быть длинной случайной строкой и не должен попадать в git.
