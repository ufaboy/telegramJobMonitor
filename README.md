# Telegram Job Monitor

Бесплатный мониторинг вакансий в Telegram-каналах через **MTProto (Telethon)** с двухэтапной фильтрацией (**правила → Google Gemini**) и управлением настройками прямо из Telegram-бота (**Cloudflare Workers + KV**).

## Архитектура

```text
Telegram (ты) ──команды──► Cloudflare Worker (/webhook) ──► Cloudflare KV (config, state)
                                  │
                                  └─ /check ──► GitHub Actions API (workflow_dispatch)

GitHub Actions (cron */5 * * * *)
  1. Читает config & state из Worker (/api/config, /api/state)
  2. Читает новые посты из каналов через Telegram MTProto (Telethon + StringSession)
  3. Этап 1: ключевые слова / стоп-слова + дедупликация по хэшу
  4. Этап 2: оценка релевантности и резюме через Google Gemini (gemini-3.5-flash-lite)
  5. Отправляет уведомление через Telegram Bot API (с кнопкой-ссылкой на пост)
  6. Сохраняет обновлённый state в Worker (PUT /api/state) — 1 запись за запуск
```

> **Почему гибридная схема?**
> - Бесплатные минуты GitHub Actions **безлимитны** для публичных репозиториев (для приватного — 2 000 мин/мес, поэтому с интервалом 5 минут лучше использовать публичный репозиторий).
> - Все твои каналы, ключевые слова, профиль и история хранятся **приватно в Cloudflare KV**, а ключи — в **GitHub Secrets** и **Worker Secrets**.

---

## Пошаговая настройка

### 1. Получи доступы Telegram

1. **MTProto (`TG_API_ID`, `TG_API_HASH`)**:
   - Зайди на https://my.telegram.org → **API development tools** → создай приложение.
2. **StringSession (`TG_SESSION_STRING`)**:
   - Установи зависимости: `pip install -r monitor/requirements.txt`
   - Запусти скрипт один раз локально:
     ```bash
     python scripts/generate_session.py
     ```
   - Введи телефон и код подтверждения. Скопируй выведенный `TG_SESSION_STRING` (держи в секрете!).
3. **Telegram Bot (`TELEGRAM_BOT_TOKEN`)**:
   - Создай бота в `@BotFather`, скопируй токен.
4. **Твой Chat ID (`ALLOWED_CHAT_ID`)**:
   - Узнай свой числовой ID (например, через `@userinfobot`).
   - Обязательно нажми **Start** в чате со своим новым ботом, чтобы он мог тебе писать.

### 2. Получи ключ Google Gemini

- Перейди в https://aistudio.google.com/apikey и создай бесплатный API-ключ (`GEMINI_API_KEY`).
- По умолчанию используется `gemini-3.5-flash-lite` (можно переопределить через `GEMINI_MODEL`).

### 3. Задеплой Cloudflare Worker + KV

```bash
cd worker
npm install

# 1. Создай KV namespace
npx wrangler kv namespace create MONITOR_KV
```

Скопируй выданный `id` и вставь его в `worker/wrangler.jsonc` вместо `REPLACE_WITH_KV_NAMESPACE_ID`.

```bash
# 2. Задай секреты Worker
npx wrangler secret put TELEGRAM_BOT_TOKEN
npx wrangler secret put TELEGRAM_WEBHOOK_SECRET   # любая длинная случайная строка
npx wrangler secret put ALLOWED_CHAT_ID
npx wrangler secret put INTERNAL_API_SECRET       # любая длинная случайная строка (та же пойдёт в GitHub Secrets)

# (Опционально) для работы команды /check:
npx wrangler secret put GITHUB_PAT                # fine-grained PAT с правом Actions: Read and write на этот репо
npx wrangler secret put GITHUB_REPO               # формат: username/repo-name

# 3. Задеплой Worker
npm run deploy
```

Запомни выданный URL Worker (например, `https://telegram-job-monitor-bot.your-name.workers.dev`).

### 4. Подключи Webhook Telegram-бота

Замени значения в угловых скобках и выполни команду:

**PowerShell:**
```powershell
$token = "<TELEGRAM_BOT_TOKEN>"
$url = "https://<WORKER_URL>/webhook"
$secret = "<TELEGRAM_WEBHOOK_SECRET>"
Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$token/setWebhook" -Body @{ url = $url; secret_token = $secret }
```

**curl (bash):**
```bash
curl -X POST "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://<WORKER_URL>/webhook","secret_token":"<TELEGRAM_WEBHOOK_SECRET>"}'
```

### 5. Настрой GitHub Secrets

В репозитории перейди в **Settings → Secrets and variables → Actions → New repository secret** и добавь:

| Секрет | Описание |
|---|---|
| `WORKER_URL` | URL твоего Cloudflare Worker (без слэша на конце) |
| `INTERNAL_API_SECRET` | Та же строка, что в Worker Secret `INTERNAL_API_SECRET` |
| `TG_API_ID` | API ID с my.telegram.org |
| `TG_API_HASH` | API Hash с my.telegram.org |
| `TG_SESSION_STRING` | Вывод `scripts/generate_session.py` |
| `TELEGRAM_BOT_TOKEN` | Токен от @BotFather |
| `ALLOWED_CHAT_ID` | Твой числовой Telegram ID |
| `GEMINI_API_KEY` | Ключ из Google AI Studio |
| `GEMINI_MODEL` | *(необязательно)* по умолчанию `gemini-3.5-flash-lite` |

---

## Команды бота

Все команды работают строго только от `ALLOWED_CHAT_ID`.

- `/help` — список всех команд
- `/channels`, `/add_channel @name1 @name2`, `/remove_channel @name` — управление каналами
- `/keywords`, `/add_keyword python, fastapi, remote`, `/remove_keyword python` — ключевые слова этапа 1
- `/stopwords`, `/add_stopword junior, intern`, `/remove_stopword junior` — стоп-слова
- `/profile`, `/set_profile <текст>` — описание опыта и требований для Gemini
- `/llm on|off` — включить или выключить этап 2 (Gemini)
- `/status` — текущий статус и статистика последнего запуска
- `/check` — вручную запустить проверку через GitHub Actions
- `/pause`, `/resume` — поставить мониторинг на паузу / возобновить

## Поведение по умолчанию

- **Новый канал**: при первом проходе проверяются последние **20 постов за последние 24 часа**, чтобы не заспамить архивом.
- **Если Gemini недоступен** (ошибка API / лимит 429): вакансия, прошедшая этап 1, всё равно придёт с пометкой `⚠️ Gemini недоступен — совпадение по ключевым словам`.
- **Дедупликация**: одинаковые посты из разных каналов отсеиваются по SHA-256 хэшу нормализованного текста (хранится до 500 записей за 14 дней).

## Локальные тесты

```bash
# Проверка типов Worker
cd worker && npm run typecheck

# Юнит-тесты Python
pip install -r monitor/requirements.txt pytest
pytest -v
```
