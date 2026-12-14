# Зависимости и лицензии

Перечень относится к зависимостям. Отдельная открытая лицензия на собственный код приложения в репозитории не указана.

Код приложения не включает vendored node_modules, интерпретаторы, токены или клиентские выгрузки. Перечни ниже сформированы из установленной изолированной Python-среды и npm lock-файла, включая инструменты разработки. Это метаданные пакетов, не юридическое заключение.

- [Python: пакеты, версии, лицензии, URL](reports/python-licenses.md), [runtime lock](requirements.txt), [dev lock](requirements-dev.txt).
- [npm: пакеты, версии, лицензии и область](reports/npm-licenses.md), [точные разрешения и integrity](web/package-lock.json).
- [IBM Plex Mono](https://github.com/IBM/plex): OFL-1.1, поставляется через Fontsource. [Lucide](https://lucide.dev/license): ISC / MIT. Векторная эмблема приложения создана для демонстрации.
- [DejaVu Sans](https://dejavu-fonts.github.io/License.html) используется при локальном рендеринге PDF. Лицензия встроенного поднабора шрифта: [текст дистрибутива](docs/DEJAVU-LICENSE.txt).
- Стенд опирается на образы Python 3.12 и Node 24 (Debian), PostgreSQL 16 и Redis 7 (Alpine). ОС и серверные образы не распространяются в этом репозитории; теги веток обновляемы, digest образов не фиксируется. [PostgreSQL License](https://www.postgresql.org/about/licence/), [лицензионные условия Redis по версиям](https://redis.io/legal/licenses/). Для конкретного выпуска сверяйте условия его дистрибутива.
- Имена коммерческих CRM используются для обозначения совместимости API. Это не официальный продукт, интеграционный сертификат или подтверждение партнёрства.
