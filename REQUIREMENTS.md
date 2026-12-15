# Матрица требований · P0

Пути тестов указаны относительно `tests/`. [Результаты испытаний](reports/TESTS.md) относятся только к локальной лаборатории. Статус внешних CRM: **Adapter unverified**.

| ID | Реализация | Проверка |
|---|---|---|
| SO-01 | [Адаптеры](salesops/adapters.py), [симуляторы](salesops/simulator.py), проверка подключений | `test_adapters.py`: HTTP-контракты, пагинация, протокол OAuth, state, синхронизация, 401 и 429. Живые аккаунты не использовались |
| SO-02 | [CSV и нормализация](salesops/imports.py); API `/export/{kind}` | `test_migration.py::test_csv_rejected_rows_and_formula_neutralisation`, проверка JSON и защищённого CSV |
| SO-03 | [Пять шагов](web/components/Migration.tsx), [снимок и соответствия](salesops/migration.py) | `test_invalid_mapping_is_rejected`, `test_mapping_and_conflicts`, [браузер](scripts/journey.py) |
| SO-04 | `matches`, пары `/duplicates/open`, сравнение и отдельное решение без слияния | `test_a3_dedupe_no_history_merge`, `test_e164_requires_country` |
| SO-05 | [Обработчик](salesops/worker.py), [карта ID](salesops/models.py), обратное чтение и отчёт | `test_a1_a2_halfway_and_replay`, `test_reconciliation_reads_actual_destination`, `test_cancel_and_lease` |
| SO-06 | [Заявки](salesops/ops.py), `/inbox/events`, `/inbox/telegram`; имитация телефонии | `test_a5_parallel_delivery_and_consent` и браузер |
| SO-07 | `assign`, `deadline`, `check_sla`, `/rules`, тестовые часы | `test_assignment_available_only_and_rotation`, `test_a5_weekend_closing_and_holiday`, `test_clock_and_response_all_local` |
| SO-08 | [КП](salesops/documents.py), [форма](web/components/Documents.tsx), PDF, DOCX, [черновик EML и тест локального SMTP](scripts/check_draft.py), подтверждение симуляции | `test_a7_documents_cyrillic_roundtrip`, `test_reject_document_overflow` |
| SO-09 | `scan`, `recover`, `/audit`, `/incidents` | `test_a4_all_five_recoveries_are_explicit`, `test_repeated_id_in_crm_is_detected`, `test_a6_destination_faults` |
| SO-10 | [Когорты и фильтры](web/components/Overview.tsx), `analytics`, текущие и достигнутые состояния | `test_cohorts_export_and_kanban`, браузер, CSV и JSON |
| Общий стандарт | [Роли и проверки](salesops/app.py), [версионирование](salesops/db.py), [CI](.github/workflows/ci.yml), [эксплуатация](RUNBOOK.md) | `test_a6_viewer`, `test_roles_and_csrf`, `test_reset_only_demo_and_migration`, `test_login_limiter_and_size_limit`; desktop и 375 px |
| Портфолио | [Страница](docs/index.html), [видео](docs/walkthrough.mp4), [скриншоты](docs/screenshots), [EN](README.en.md) | Осмотр пяти экранов и декодированных кадров; видео проверено ffprobe |

P1 (реальная SIP-телефония, AI-классификация, календарь и расширенные пользовательские объекты) не входит в эту поставку.
