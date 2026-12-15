# SalesOps · материалы для eloshkarev.ru

**Раздел:** CRM / автоматизация отдела продаж. **Формат:** самостоятельный проект на тестовых данных.

## Карточка RU

**Как перевезти сделки, пока отдел продаж продолжает работать?** Программа остановилась на 494-й строке и продолжила с 495-й. После переноса в тестовой CRM проверены все 300 сделок и 2 215 связей. Во втором сценарии менеджер изменил сегмент сделки. Его правка сохранилась, а расхождение попало в отчёт.

В отдельном примере можно найти потерянную заявку. Локальное приложение формирует предложение и письмо с PDF без адресата.

**Кнопка:** Продолжить тестовый перенос.

## Card EN

**Move deals while the sales team keeps working.** Resume from row 495, reconcile 300 deals and check 2,215 links in a synthetic CRM lab. In the next run, a manager edits a deal. The import keeps the new value and reports a discrepancy instead of hiding it.

Find a missing lead in the browser model. The full local application also exports a proposal as a PDF and as an unaddressed email draft.

**Action:** Resume the test migration.

## Материалы

- [Модель RU/EN](../public-demo/index.html), [обложка](screenshots/07-interactive.png), [мобильный кадр](screenshots/08-mobile-demo.png). Скопировать только файлы `public-demo/` в отдельную папку, открывать как страницу.
- [Первая сверка](screenshots/03-reconciled.png), [защита изменения](screenshots/06-manager-edit.png), [файлы КП](screenshots/05-proposal.png). Alt: «Сверка в SalesOps: 299 сделок совпали, VIP в сделке d001 сохранён».
- [Запись рабочего стенда, 66 с](walkthrough.mp4). Эпизод 00:30–00:42: продолжение переноса. Исходная запись не показывает добавленную позднее выгрузку EML. [Код](https://github.com/s1lmn/salesops) · [Синтетический отчёт](../reports/manager-edit.json).

Не заявлять об интеграции с боевой CRM, отправке покупателю или возврате реальной выручки. Не публиковать саму лабораторию.
