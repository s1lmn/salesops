# Контракты и границы интеграций

Сверка с документацией: **14.12.2026**. [OpenAPI](openapi.json) описывает маршруты FastAPI; через Next добавьте префикс `/api`. Секреты внешних CRM в рабочее пространство не поступают.

## Адаптеры чтения · Adapter unverified

- Bitrix24, облачный REST с путём `/rest/{method}.json`: [crm.item.list](https://apidocs.bitrix24.ru/api-reference/crm/universal/crm-item-list.html) для сделок, контактов и компаний (2/3/4); [crm.status.list](https://apidocs.bitrix24.ru/api-reference/crm/status/crm-status-list.html) для этапов DEAL_STAGE; [tasks.task.list](https://apidocs.bitrix24.ru/api-reference/tasks/tasks-task-list.html) для задач. Курсор start/next, не смешивается с форматом REST 3.0. [OAuth](https://apidocs.bitrix24.ru/settings/oauth/) и [обновление пары](https://apidocs.bitrix24.ru/settings/oauth/auto-renewal.html).
- amoCRM v4: [объекты API](https://www.amocrm.ru/developers/content/crm_platform/api-reference), [контакты](https://www.amocrm.ru/developers/content/crm_platform/contacts-api), [компании](https://www.amocrm.ru/developers/content/crm_platform/companies-api), [воронки и этапы](https://www.amocrm.ru/developers/content/crm_platform/leads_pipelines), [задачи](https://www.amocrm.ru/developers/content/crm_platform/tasks-api), сделки `GET /api/v4/leads?with=contacts`. Пагинация page/limit и проверка наличия следующей страницы, без перехода по произвольному href. [OAuth по шагам](https://www.amocrm.ru/developers/content/oauth/step-by-step) и [вебхуки](https://www.amocrm.ru/developers/content/crm_platform/webhooks-api).
- Перед любым подключением проверьте у владельца тестового аккаунта права приложения, тариф, разрешения на сущности и доступность событий. Если вебхуки не разрешены, используйте только согласованное периодическое чтение с ограничением частоты. Здесь есть разовый count, не назначенное расписание. Гарантий доступности на конкретном тарифе нет.

CLI предназначен для **отдельного** авторизованного теста с согласия владельца. Укажите в защищённой серверной среде `ALLOW_PRIVATE_CRM_READ=yes`, `CRM_TENANT` (только slug), `CRM_CLIENT_ID`, `CRM_SECRET`, `CRM_REDIRECT` (заранее зарегистрированный HTTPS URL без query), `CRM_VAULT_KEY` (постоянный отдельный ключ Fernet). Не передавайте секреты в параметрах shell, демонстрационный UI, файлы репозитория или клиентские логи.

```bash
python -m salesops.adapters amo authorize
python -m salesops.adapters amo test
python -m salesops.adapters amo count
```

Для Bitrix24 замените `amo` на `bitrix`. Оператор проходит авторизацию сам и передаёт полный URL редиректа скрытому вводу. Метод `callback` проверяет URL, наличие одного code и одного state, TTL и одноразовость. Токены шифруются в `.data/private.sqlite3`, не попадают в браузер. Команда count выводит только количества. Контрактные тесты: `python -m pytest tests/test_adapters.py -q`, без сети. При 401 разрешено одно обновление пары, 429/5xx повторяются ограниченно; длинный Retry-After переводит чтение в ошибку вместо ожидания. Сырые ответы поставщика не являются готовой схемой миграции.

## Локальный API · Simulator / Local real

Короткий пример на Python из установленной среды. Запустите локальный стенд. Команды не затрагивают внешние CRM.

```python
import httpx

with httpx.Client(base_url="http://127.0.0.1:3722/api/", headers={"X-SalesOps":"local"}) as c:
    auth = c.post("auth/login", json={"role":"admin","password":"admin-demo"}).raise_for_status().json()
    c.headers["X-CSRF-Token"] = auth["csrf"]
    snap = c.post("migrations/snapshot",json={"source":"bitrix","destination":"amo"}).raise_for_status().json()
    preview = c.post("migrations/preview",json={"snapshot_id":snap["id"],"fault":"half"}).raise_for_status().json()
    print(preview["id"], preview["preview"]["counts"])
```

После просмотра и подтверждения используйте `POST /migrations/{id}/approve` с `{"confirm":true}`, затем `POST /migrations/{id}/execute` с `{}`. Текущее состояние доступно в `GET /migrations/{id}`, независимая сверка — `GET /migrations/{id}/reconciliation`. Во время переноса технические пропуски «not-committed» означают отсутствие подтверждённой ссылки на запись, а не обязательно физическое отсутствие записи в назначении.

Входящие события: `POST /inbox/events` с полями `external_id`, `title`, `source` (site, webhook, phone, telegram) и `consent=true`. Для telegram обязателен `telegram_start=true`. Отдельно `POST /inbox/telegram` принимает лишь демонстрационную форму Update: `{"update_id":12,"message":{"chat":{"type":"private"},"text":"/start"},"consent":true}`. Общедоступного канала входящих событий нет.

## Локальная проверка черновика без отправки клиенту

`GET /documents/{id}/file?format=eml` доступен сотрудникам с правом на КП. Перед выгрузкой проверяется согласие, иначе 409. В MIME есть текст, одна PDF-копия и признак `X-Unsent: 1`; почтовых адресов в заголовках нет. Открытие в режиме редактирования зависит от почтовой программы. Интерфейс не отправляет письмо.

Проверка вне приложения, в отдельном окружении с dev-зависимостями:

```bash
python -m pip install -r requirements-mail-check.txt
python -m scripts.check_draft
```

[Скрипт](../scripts/check_draft.py) создаёт свой пример с итогом 250,02 ₽, поднимает временный приёмник SMTP на 127.0.0.1 и передаёт ровно одно письмо через локальный сокет. Фиксированный конверт использует только домен `.invalid`; приёмник не пересылает и не хранит данные на диске. Сравниваются байты, извлекается PDF и проверяется итог. [Результат](../reports/local-mail.txt). Этот тест не нужен для запуска и не проверяет доставляемость внешней почты.
