# 327 Star Corp Portal

Портал батальона для Arma 3: вход по никнейму из списка состава, просмотр профилей, вкладки с Google Forms и скрытая админка по адресу `/#/ghost-admin`.

## Структура

- `backend/` - FastAPI API, кэш состава из Google Sheets, учётки в SQLite, хранение форм в JSON.
- `frontend/` - React + Vite SPA с hash-router.

В production Docker собирает frontend в статические файлы и отдаёт их через Nginx. В финальный frontend-образ не попадают исходники, ESLint, Vite-конфигурация и документация. Backend-образ содержит только `app/`, зависимости и скрипт запуска.

## Быстрый запуск

Docker:

```bash
cp backend/.env.example backend/.env
docker compose up --build
```

Открой `http://localhost:5173`. Backend также доступен на `http://localhost:8000`.

Админка: `http://localhost:5173/#/ghost-admin`.

Backend:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Открой `http://localhost:5173`.

## Настройка

В `backend/.env`:

- `GOOGLE_SHEET_ID` - ID таблицы.
- `GOOGLE_SHEET_GID` - gid листа.
- `GOOGLE_ONLINE_SHEET_GID` - gid листа с онлайном и недельной статистикой.
- `GOOGLE_MEDALS_SHEET_GID` - gid листа с медалями.
- `GOOGLE_SHEET_CSV_URL` - оставь пустым. Синхронизация читает данные через Google Sheets API.
- `ADMIN_NICKNAME` - ник админа по умолчанию.
- `ADMIN_PASSWORD` - пароль админа по умолчанию.
- `TOKEN_SECRET` - секрет подписи токенов.
- `TOKEN_TTL_SECONDS` - срок жизни токена входа в секундах.
- `REFRESH_TOKEN_TTL_SECONDS` - срок жизни refresh-токена в секундах.
- `FORMS_STORE_PATH` - путь к JSON-хранилищу вкладок/форм.
- `DATABASE_URL` - база данных. По умолчанию SQLite: `sqlite:///data/app.db`.
- `CORS_ORIGINS` - адреса frontend, которым разрешено обращаться к API.
- `COOKIE_SECURE` - `true` для HTTPS-прода, `false` только для локального HTTP.
- `COOKIE_SAMESITE` - обычно `lax`.
- `TRUSTED_PROXY_IPS` - IP reverse proxy, от которого backend принимает `X-Forwarded-For`; локально можно оставить пустым.

Таблица читается через Google Sheets API от service account и кэшируется локально. Service account должен быть добавлен в таблицу с правами `Viewer`.

Пример минимального `backend/.env`:

```env
GOOGLE_SHEET_ID=1bfBjMkB9p8Wpnfi4NGWG6suege0tbUkylUtt6qKRkRA
GOOGLE_SHEET_GID=1363288683
GOOGLE_SHEET_CSV_URL=
ADMIN_NICKNAME=Fixx
ADMIN_PASSWORD=change-this-password
TOKEN_SECRET=change-this-token-secret
TOKEN_TTL_SECONDS=43200
REFRESH_TOKEN_TTL_SECONDS=2592000
FORMS_STORE_PATH=data/forms.json
DATABASE_URL=sqlite:///data/app.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
COOKIE_SECURE=false
COOKIE_SAMESITE=lax
TRUSTED_PROXY_IPS=
```

## Запуск на Windows

Самый простой вариант - через Docker Desktop.

1. Установи:
   - Docker Desktop: https://www.docker.com/products/docker-desktop/
   - Git for Windows: https://git-scm.com/download/win

2. Открой PowerShell в папке проекта.

3. Создай env-файл:

```powershell
copy backend\.env.example backend\.env
notepad backend\.env
```

4. Заполни в `backend\.env`:
   - `ADMIN_NICKNAME`
   - `ADMIN_PASSWORD`
   - `TOKEN_SECRET`
   - `GOOGLE_SHEET_ID`
   - `GOOGLE_SHEET_GID`

5. Запусти:

```powershell
docker compose up -d --build
```

6. Открой:

```text
http://localhost:5173
```

Админка:

```text
http://localhost:5173/#/ghost-admin
```

Остановка:

```powershell
docker compose down
```

Просмотр логов:

```powershell
docker compose logs -f
```

## Production: Linux + HTTPS + PostgreSQL

### 1. Сеть и HTTPS

В production внешний Caddy завершает HTTPS и направляет запросы через существующую сеть `proxy_net` на порт 80 Caddy проекта. Проект не публикует порты на хосте. Направляй домен на VPS, где запущен внешний Caddy. Проверь его IP в общей сети:

```bash
docker network inspect proxy_net --format '{{range .Containers}}{{println .Name .IPv4Address}}{{end}}'
```

По умолчанию внутренний Caddy доверяет заголовкам только от `172.19.0.2`. Если у внешнего Caddy другой адрес, задай `SITE327_EDGE_IP` в файле `.env` рядом с Compose без маски подсети. Пример для другого адреса — `SITE327_EDGE_IP=172.19.0.5`. После смены адреса пересоздай Caddy проекта. При несовпадении пользователи могут попасть под общий лимит прокси. Внешний Caddy должен очищать входящие заголовки клиента и передавать проверенный IP.

### 2. Создай production-настройки

При первом развёртывании скопируй `backend/.env.example` в `backend/.env`. Сохрани существующий файл при обновлении.

В `backend/.env` укажи строку подключения к уже существующему PostgreSQL и свой домен:

```env
DATABASE_URL=postgresql+psycopg://SITE_USER:POSTGRES_PASSWORD@host.docker.internal:5432/327_site
CORS_ORIGINS=https://portal.example.com
COOKIE_SAMESITE=lax
TOKEN_SECRET=long-random-secret
```

Подставь своего пользователя, пароль и случайный секрет. В этой конфигурации `host.docker.internal` указывает на `172.17.0.1`, а подсеть приложения — `172.30.0.0/24`. Production Compose включает Secure для cookie, отключает OpenAPI и доверяет заголовку адреса от Nginx из сети приложения. Не подключай к ней посторонние контейнеры.

Если PostgreSQL находится на другом сервере, используй его DNS-имя или IP вместо `172.30.0.1` и разреши подключение с IP приложения в настройках PostgreSQL/firewall.

Также заполни Google Sheets, администратора, Discord и остальные обязательные настройки из `.env.example`. Помести service account JSON в `backend/.creditials.json` — именно этот путь монтируется в production-контейнер.

> Пароль в `DATABASE_URL` должен быть URL-кодирован. Если в нём есть, например, `@`, `:`, `/` или `#`, замени их соответственно на `%40`, `%3A`, `%2F`, `%23`. Проще всего использовать пароль из букв, цифр, `-` и `_`.

### 3. Запусти

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f caddy backend
```

### 4. Обновление и резервные копии

На VPS с 1 ГБ ОЗУ собирай образы последовательно. Том данных сохраняется.

```bash
git pull --ff-only
docker compose -f docker-compose.prod.yml build backend
docker compose -f docker-compose.prod.yml build frontend
docker compose -f docker-compose.prod.yml up -d --force-recreate
docker compose -f docker-compose.prod.yml logs --tail=20 frontend
```

После открытия сайта проверь, что в логах виден клиентский IP. Nginx ограничивает частоту запросов отдельно для каждого IP. Общий предел API составляет 10 запросов в секунду с запасом на всплеск в 30 запросов. Загрузка картинок из `/api/uploads/` исключена из этого счётчика. Вход и проверка кодов вместе получают 5 запросов в минуту, отправка изображений — 5, ручная синхронизация — 2. Допускаются короткие всплески. При превышении лимита сервер возвращает 429. Запланированные обновления листов идут внутри backend.

При восстановлении входа backend проверяет, что в текущей базе есть активная сессия и её владелец. Перенос файлов без PostgreSQL потребует нового входа и регистрации отсутствующих пользователей. Если переносишь полную базу вместе с таблицей `refresh_sessions` и хочешь завершить все сеансы, задай новый случайный `TOKEN_SECRET` на новом сервере до запуска. При обычном обновлении сохраняй секрет. Браузер ждёт подтверждения сессии от сервера перед открытием архива.

Резервная копия JSON-данных и загрузок backend:

```bash
docker run --rm -v site327_backend-data:/data -v "$PWD":/backup alpine tar czf /backup/site327-backend-data.tar.gz -C /data .
```

PostgreSQL резервируй и восстанавливай средствами уже существующего сервера БД, например через `pg_dump` и `psql`; перед восстановлением останови `backend` командой `docker compose -f docker-compose.prod.yml stop backend`.

Compose допускает отдельный production-файл с изменениями для production-среды; этот проект использует самостоятельный `docker-compose.prod.yml`, чтобы локальный запуск на SQLite не менялся. [Документация Docker Compose](https://docs.docker.com/compose/how-tos/production/)

## Старый пример: Linux без HTTPS

Ниже оставлен пример локального HTTP-запуска для Ubuntu/Debian. Для реального сервера используй раздел production выше.

1. Установи Docker:

```bash
sudo apt update
sudo apt install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo tee /etc/apt/keyrings/docker.asc >/dev/null
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

2. Скопируй проект на сервер, например:

```bash
git clone <repo-url> site327
cd site327
```

Если проект переносится архивом, просто распакуй его и перейди в папку проекта.

3. Создай env-файл:

```bash
cp backend/.env.example backend/.env
nano backend/.env
```

4. Для сервера поменяй `CORS_ORIGINS` на домен или IP, с которого будет открываться сайт:

```env
CORS_ORIGINS=http://your-server-ip:5173
```

Если будет домен и HTTPS:

```env
CORS_ORIGINS=https://example.com
```

5. Запусти:

```bash
docker compose up -d --build
```

6. Проверь:

```bash
docker compose ps
curl http://127.0.0.1:8000/api/health
```

Сайт будет доступен на:

```text
http://SERVER_IP:5173
```

## Порты

В `docker-compose.yml`:

- frontend открыт наружу: `5173:8080`
- backend доступен только локально на сервере: `127.0.0.1:8000:8000`

Это сделано специально: пользователи должны ходить через frontend/Nginx, а не напрямую в API.

## Зачем нужен `backend/docker-entrypoint.sh`

Скрипт выполняется непосредственно перед командой запуска FastAPI:

```sh
chown -R app:app /app/data
exec su app -s /bin/sh -c "$*"
```

Он решает две production-задачи:

1. `/app/data` — Docker volume с SQLite, JSON-файлами и загрузками. Docker может создать или подключить его владельцем `root`, поэтому приложение от непривилегированного пользователя не сможет записывать данные. `chown` исправляет владельца при каждом старте контейнера.
2. После этого `uvicorn` запускается от отдельного непривилегированного пользователя `app`, а не от `root`. Если в приложении или зависимости окажется уязвимость, у процесса внутри контейнера будут существенно меньшие права.

Удалять этот скрипт не нужно. Его можно упростить только при отказе от named volume или при отдельной настройке прав на volume — оба варианта ухудшат надёжность либо безопасность запуска.

## Обновление

Если код обновился:

```bash
git pull
docker compose up -d --build
```

Если менялся только `backend/.env`, обычно достаточно:

```bash
docker compose up -d --force-recreate backend
```

## Данные и бэкапы

Важные runtime-данные лежат в Docker volume `site327_backend-data`:

- SQLite база пользователей и кэша состава: `/app/data/app.db`
- JSON с вкладками и формами: `/app/data/forms.json`
- JSON с разделами и Markdown-документами: `/app/data/docs.json`
- JSON главной страницы: `/app/data/home-page.json`

Сделать бэкап:

```bash
docker run --rm -v site327_backend-data:/data -v "$PWD":/backup alpine tar czf /backup/site327-backup.tar.gz -C /data .
```

Восстановить бэкап:

```bash
docker compose down
docker run --rm -v site327_backend-data:/data -v "$PWD":/backup alpine sh -c "rm -rf /data/* && tar xzf /backup/site327-backup.tar.gz -C /data"
docker compose up -d
```

## Google Sheets

Backend читает лист таблицы через Google Sheets API от service account.

1. Создай service account в Google Cloud.
2. Скачай JSON-ключ и положи его как `backend/.creditials.json`.
3. Добавь email service account в доступы таблицы с ролью `Viewer`.
4. В `backend/.env` укажи `GOOGLE_SERVICE_ACCOUNT_FILE=.creditials.json`.

После этого таблицу можно закрыть от публичного доступа.

При каждом запуске backend обновляет кэш состава, компетенций, онлайна и медалей из Google Sheets, даже если кэш уже заполнен. Далее синхронизация идёт каждые пять минут по часам контейнера в `:01`, `:06`, `:11`, `:16`, `:21`, `:26`, `:31`, `:36`, `:41`, `:46`, `:51` и `:56`. После завершения обновления выбирается ближайший будущий запуск.

Каждый лист загружается целиком. Сервер сравнивает хеш содержимого с сохранённой версией и пропускает перезапись неизменившихся данных. Поле `synced_at` в таблицах кеша показывает время последней записи. Время последней проверки видно в логах `Google Sheets sync`. Проверка выбывших пользователей выполняется при каждом успешном чтении непустого состава.

Статистика онлайна индексируется по позывному после изменения листа. При смене дня или перезапуске индекс можно восстановить из базы без обращения к Google. Индекс рассчитан на один процесс Uvicorn, как в текущем Dockerfile. При ошибке чтения, отсутствии заголовка «Дата» или сбое записи сохраняется предыдущая версия.

Для документов, форм, регламентов, главной страницы и настроек новогодней темы backend хранит по одному разобранному снимку JSON. При изменении метаданных файла он сверяет SHA-256 содержимого. Изменения в админке вступают в силу при следующем чтении. При ручном восстановлении из резервной копии лучше заменять файлы целиком.

В открытой вкладке браузер проверяет сессию и новости каждые 30 секунд. В архиве загружается только выбранный раздел. Состав и компетенции обновляются раз в пять минут, формы, список документов и снаряжение — через 30 секунд. Скрытая вкладка приостанавливает опрос. При возврате клиент проверяет сессию и обновляет просроченные данные без повторения пропущенных циклов. При сохранении в админке данные соответствующего раздела обновляются сразу.

Для списков документов, форм, состава и снаряжения используется приватный HTTP-кеш с обязательной проверкой доступа и ETag. Ответ 304 экономит трафик. Сервер по-прежнему формирует разрешённые данные для проверки версии.

Для `/api/me` каждый запрос проходит проверку действующей сессии и учётной записи в базе. Браузер может использовать приватную копию только после проверки у сервера. Если совпадают версия состава, онлайн бойца, роль, правила доступа, этап регистрации и сессия, сервер возвращает 304 до сборки профиля. При смене версии отдаёт полный профиль. При отзыве сессии возвращает 401.

Проверка таймеров из `frontend` на Node.js 22.18+ — `node --test tests/poll.test.mjs`.


Ручная синхронизация доступна в API только админу:

```text
POST /api/admin/soldiers-sync
```

Для вызова системного API задай отдельный случайный `SYNC_SECRET` в `backend/.env` и пересоздай backend. Если ключ пуст или совпадает с `TOKEN_SECRET`, маршрут возвращает 404. Админка и расписание работают без ключа. Пример запроса с установленной переменной окружения:

```bash
curl -X POST https://portal.example.com/api/system/sync \
  -H "X-Token-Secret: $SYNC_SECRET"
```

Ответ содержит количество прочитанных строк по каждому листу и ошибки:

```json
{"soldiers": 42, "competencies": 120, "online": 80, "medals": 15, "errors": {}, "synced_at": "2026-10-07T20:00:00+00:00"}
```

## Права доступа

В админке `/#/ghost-admin` есть отдельные блоки “Доступы форм” и “Доступы документации”. В каждом блоке можно создавать свои группы доступа, например “Инструкторы” или “Офицерский состав”, и указывать списки званий и специализаций через поп-ап настройки.

Вкладки/формы и разделы/документы используют разные наборы доступов. При удалении группы связанные элементы переводятся в доступ “Для всех”.

## Документация

Раздел “Документация” работает отдельно от форм. Админ создаёт разделы документации, привязывает их к группам доступа документации и добавляет документы в формате Markdown. Каждый документ открывается отдельной страницей `/#/docs/{id}`. Поддерживаются заголовки, списки, таблицы, ссылки и картинки через обычный Markdown-синтаксис.

## Безопасность

- Не коммить `backend/.env`.
- Меняй `ADMIN_PASSWORD` и `TOKEN_SECRET` перед запуском на сервере.
- Смена `TOKEN_SECRET` принудительно инвалидирует все старые access и refresh токены.
- Для публичного сервера лучше поставить reverse proxy с HTTPS.
- Backend-порт `8000` в compose привязан к `127.0.0.1`, не открывай его наружу без необходимости.
- Пароли пользователей хранятся хешированными.
- Пароль админа по умолчанию хранится только в `.env`.

## Полезные команды

Логи всех сервисов:

```bash
docker compose logs -f
```

Логи backend:

```bash
docker compose logs -f backend
```

Перезапуск:

```bash
docker compose restart
```

Полная остановка:

```bash
docker compose down
```
