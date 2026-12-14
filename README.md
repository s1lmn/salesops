# SalesOps · перенос и контроль CRM

**Остановите миграцию на 494-й записи, продолжите её и проверьте все связи.** Затем найдите пять потерянных заявок и восстановите одну из них. Этот сценарий можно пройти локально без ключей, почтового сервера и доступа к клиентским аккаунтам.

[Видео · 66 с](docs/walkthrough.mp4) · [Пример КП](docs/example.pdf) · [Проверки](reports/TESTS.md) · [API](docs/openapi.json) · [English](README.en.md)

![Рабочая область администратора: источник, назначение и история переносов](docs/screenshots/00-migration.png)

## Запуск

```bash
docker compose up --build
```

Откройте [127.0.0.1:3722](http://127.0.0.1:3722). Выберите **Администратор** и нажмите **Войти**. Демо-пароль уже подставлен. Первый запуск скачает зависимости. Не публикуйте этот стенд в интернете.

**Проверенный вариант без Docker:** на Linux с Python 3.12, Node.js 24, npm, curl и шрифтами `fonts-dejavu-core` запустите `bash demo.sh`. Он использует SQLite и встроенный обработчик вместо сетевых сервисов. Для повторного старта без сборки: `bash scripts/serve.sh`. [Остановка, сброс и полная локальная топология](RUNBOOK.md).

## Что открыть первым

1. **Миграция → Создать снимок.** На этапе соответствий оставьте исходные значения, в «Испытании устойчивости» выберите **Остановка на 50%**.
2. **Предпросмотр.** В снимке 988 записей. Найдено 20 совпадений email и один общий телефон. Истории остаются раздельными. Ссылки на 30 старых архивов не копируются.
3. **К подтверждению → подтвердить → запустить.** На 494/988 нажмите **Продолжить**. После чтения назначения проверьте отчёт и скачайте карту ID.
4. **Проверить заявки.** Из 50 входящих заявок пять отсутствуют в источнике. Кнопка «Восстановить» требует отдельного подтверждения. Задержка webhook считается другим типом инцидента.
5. **Заявки → Подготовить КП.** Откройте десять позиций, проверьте итог 65 000 ₽, скачайте PDF или DOCX. Даже после подтверждения теста отправки появится только запись в журнале.

| Предпросмотр | Проверка назначения |
|---|---|
| [![Снимок, исключения и совпадения](docs/screenshots/02-preview.png)](docs/screenshots/02-preview.png) | [![Сверка связей после продолжения](docs/screenshots/03-reconciled.png)](docs/screenshots/03-reconciled.png) |
| Диагностика | Документ |
| [![Пять пропусков и задержка вебхука](docs/screenshots/04-diagnostics.png)](docs/screenshots/04-diagnostics.png) | [![КП на 10 позиций](docs/screenshots/05-proposal.png)](docs/screenshots/05-proposal.png) |

[Скриншот обзора продаж и SLA](docs/screenshots/01-overview.png)

## Что подтверждено

На детерминированном наборе после продолжения: **300 из 300 сделок, 988 из 988 записей, 2 215 проверенных ссылок, 0 расхождений**. Десять повторов одного webhook создали одну заявку. Результаты относятся к синтетической лаборатории, а не к реальному внедрению или выручке. [Машиночитаемый отчёт](reports/evidence.json).

| Компонент | Статус |
|---|---|
| Next.js, FastAPI, PostgreSQL / SQLite, фоновый обработчик, Redis, CSV, PDF и DOCX | **Local real** |
| Битрикс24 и amoCRM в интерфейсе, вебхуки, Telegram, телефония, отправка | **Simulator**, только локальные эффекты |
| Клиенты Bitrix24 REST и amoCRM API v4, OAuth | **Adapter unverified**: отдельный CLI чтения, контрактные тесты на ответах HTTP; без живых аккаунтов |
| Контейнерная сборка | Файл Compose проверен по схеме. Те же процессы запущены напрямую. На узле проверки не было Docker. |

## Разработка и проверка

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
npm ci --prefix web
ruff check salesops tests scripts
ruff format --check salesops tests scripts
mypy salesops
python -m pytest -q
npm run lint --prefix web
npm run typecheck --prefix web
npm run build --prefix web
python -m playwright install --with-deps chromium
DATABASE_URL=sqlite:///./.data/check-$(date +%s).sqlite3 bash scripts/serve.sh python scripts/journey.py
```

Проверка в браузере изменяет только данные запущенной демоверсии. Начинайте с пустой тестовой базы. Для генерации PDF, сверки и схемы API в отдельной временной базе: `python -m scripts.evidence`.

## Документация

- [Маршрут демонстрации](DEMO.md) · [Страница портфолио для локального просмотра](docs/index.html)
- [Архитектура и ADR](ARCHITECTURE.md) · [Контракты и интеграции](docs/INTEGRATIONS.md)
- [Матрица требований](REQUIREMENTS.md) · [План](PLAN.md) · [Журнал испытаний](reports/TESTS.md)
- [Эксплуатация](RUNBOOK.md) · [Безопасность](SECURITY.md) · [Ограничения](LIMITATIONS.md)
- [Зависимости и лицензии](THIRD_PARTY.md) · [CI](.github/workflows/ci.yml)

**EN.** A local CRM migration and revenue-operations lab. Test a mid-job interruption, verify foreign keys against the destination, recover missing leads and generate a proposal. No live CRM writes or messages. See [English quick start](README.en.md).
