# PROJECT_HISTORY.md — Инженерные заметки `astro_bot_aiMOD`

## [v12.3 — Start Header & Clean Admin Panel] (2026-12-02)
- **Стартовый экран (`app/handlers/start.py`, `app/content/texts.py`):** общий хелпер `_build_main_menu_payload` выводит знак, статус (`FREE`/`MAX`/`MAX ∞`), остаток дней/триалов и короткую подсказку по разделам без рекламы канала под кнопками.
- **Админ-панель (`app/handlers/admin.py`, `app/keyboards/__init__.py`):** убран риск случайного сноса всей БД (`admin_reset_confirm/execute`), добавлены метрики (`active_max`, `active_tarot`, выручка Stars, `\STAR`), `🧪 Диагностика` (БД, таблицы, Telegram API, прокси, APScheduler + тест пуша себе), управление промокодами (вкл/выкл, лимиты, создание) и безопасные действия над юзерами (`+7д MAX`, подтверждаемый сброс анкеты).

## [v12.2 — Subscriptions, Daily Horoscope/Tarot, \STAR & Alembic] (2026-12-02)
- **Alembic (`001`–`004`):** добавлены таблицы `subscriptions`, `user_profiles`, `daily_settings`, `promocodes` (seed `\STAR`: 2 дня, лимит 10, до `31.01.2027`), `sent_notifications`, `payments_log`.
- **Профиль и пуши истечения:** экран `👤 Профиль` (`FREE` / `MAX` / `MAX ∞`), 3 идемпотентных пуша в таймзоне юзера (`Europe/Moscow` дефолт) с `notify_expiry`.
- **Ежедневные рассылки:** гороскоп (MAX) + расклад (включён в MAX или покупка за `10 ⭐` на 7 дней с демо) объединяются в 1 сообщение; сдвиг `+15 минут` при пуше истечения; идемпотентный `pre_checkout_query`.
- **Меню и канал:** структура по п. 7, кнопка `🔗 Наш канал` без текста под меню, `/admin` строго по команде.

## [v12.1 — Paywall, Visual Dashboards & Subscription Engine] (2026-11-26)
- **Единый слой доступа (`app/services/access.py`):**
  - `check_feature_access(user, feature_key)` — единая проверка (подписка MAX, бессрочная разблокировка или 24ч-доступ для динамических разделов).
  - `build_paywall_block(feature_key, pending_ctx)` — единая HTML-плашка с кнопками `⚡ Открыть расширенный за 50 ⭐` и `👑 Подписка (всё включено)`.
- **Визуальные дашборды (`app/services/renderers.py`):**
  - Единый стандарт Telegram HTML: разделители `━━━━━━━━━━━━━━`, прогресс-бары `▓▓▓▓▓▓░░░░`, цитаты `<blockquote>`.
  - **Биоритмы:** header с возрастом в днях, 3 базовых цикла (23/28/33 дн.) с 4-уровневой расшифровкой (бесплатно) + Интуитивный цикл (38 дн.), общий индекс дня, критические дни на 7 дней вперёд и план по сферам (VIP / 50 ⭐).
  - **Натальная карта, Совместимость, Таро, Квадрат Пифагора:** разделены на бесплатную базу и расширенный блок с единым Paywall.
- **Профиль (`app/handlers/profile.py`):**
  - Полностью удалена «История прогнозов» из UI и клавиатур (таблица в БД сохранена для безопасности миграций).
  - Оставлены имя/username, дата/время/город рождения, натальное ядро (Солнце/Луна/Асцендент), статус подписки и рефералка.
- **Subscription Engine (`app/handlers/payments.py` + `app/services/scheduler.py`):**
  - Единый экран подписки с сеткой в Stars (7 дн. — 25 ⭐, 30 дн. — 70 ⭐, Навсегда — 290 ⭐).
  - Автоматический возврат (`pending_feature` в БД): после `successful_payment` бот сразу досылает расширенный результат раздела, из которого ушёл юзер.
  - Часовая проверка `check_subscription_expiry_job`: за 24 часа до конца подписки шлёт напоминание с кнопкой продления в 1 клик.

## [v12.0 — astro_bot_aiMOD] (2026-11-26)
**Ключевые изменения и фиксы:**
- **Безопасность и Git:**
  - Убраны захардкоженные `BOT_TOKEN`, `ADMIN_ID`, `CHANNEL_ID` и мастер-промокод из `app/config.py`, `.env.example`, `app/models/__init__.py` и `PROJECT_HISTORY.md` — всё берётся строго из `.env`.
  - Добавлен `.gitignore` (исключены `.env`, `*.db*`, `logs/`, `venv/`, `__pycache__/`, `-YDALIT/`).
- **Стабильность и БД:**
  - `app/models/__init__.py`: включён `PRAGMA journal_mode=WAL` и `PRAGMA synchronous=NORMAL` для SQLite.
  - `app/services/math.py` + `app/handlers/profile.py`: расчёт натальной карты (`kerykeion` / `geopy`) вынесен в `asyncio.to_thread()`, чтобы не блокировать event loop; время и город рождения (`birth_time`, `birth_city`) теперь сохраняются в БД.
  - Во всех FSM-хендлерах добавлена защита от не-текстовых сообщений (`if not message.text:`).
  - `app/main.py`: явно задан `session.timeout = 60.0` и `request_timeout=60` в `start_polling`.
- **Умная рассылка (3 раза в неделю) и 9 сценариев (`app/services/scheduler.py`, `app/services/push_scenarios.py`, `app/handlers/push_actions.py`):**
  - `scheduler.py` теперь переиспользует основной `Bot` с прокси и таймаутами + retry при сетевых сбоях и `TelegramRetryAfter`.
  - Расписание: **Пн 20:00**, **Ср 19:00**, **Пт 20:00** (с приоритетом `/weekend_vibe` в пятницу).
  - Пул из 9 команд/сценариев (`/tomorrow_day`, `/tomorrow_evening`, `/horoscope_secret`, `/card_of_day`, `/love_vibe`, `/energy_check`, `/money_chance`, `/yes_no_oracle`, `/weekend_vibe`) с проверкой `last_command_id` от повторов.
  - Анти-спам: `ActivityMiddleware` фиксирует `last_active_at` (троттлинг 60с); если юзер был активен за последние 6 часов — пуш в этот день пропускается. Батчинг по 25 юзеров с паузой `0.05s`.

## Заметки по деплою на сервер (`Barabashka`)
- Прошлая продакшн-папка на сервере: `~/bots/astro_bot` (systemd `astro_bot.service`).
- Миграция БД `bot.db` выполняется автоматически при старте через `auto_migrate_db()` (`ALTER TABLE` без потери данных). Перед переключением на `astro_bot_aiMOD` обязательно делать резервную копию `bot.db`.
