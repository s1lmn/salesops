// Locale entry point. Navigation, API states and domain vocabulary live outside components.
export const ru = {
  pages: {
    overview: "Обзор",
    inbox: "Заявки",
    pipeline: "Воронка",
    documents: "Документы",
    migration: "Миграция",
    diagnostics: "Диагностика",
    connections: "Подключения",
    rules: "Правила и SLA",
  },
  roles: { admin: "Администратор", manager: "Руководитель", operator: "Оператор", viewer: "Наблюдатель" },
  sources: { site: "Сайт", webhook: "Webhook", telegram: "Telegram", phone: "Телефон" },
  entities: {
    contacts: "Контакты",
    deals: "Сделки",
    tasks: "Задачи",
    companies: "Компании",
    users: "Сотрудники",
    pipelines: "Воронки",
    stages: "Этапы",
  },
  jobs: {
    preview: "Предпросмотр",
    approved: "Подтверждено",
    queued: "В очереди",
    running: "Перенос",
    cancelled: "Остановлено",
    paused: "Пауза",
    failed: "Ошибка записи",
    retrying: "Повтор",
    completed: "Завершено",
    review: "Нужна сверка",
  },
  incidents: { missing: "Нет в CRM", duplicate: "Повтор ID", token: "Истёк токен", lag: "Задержка" },
  weekdays: ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
  steps: ["Снимок", "Соответствия", "Предпросмотр", "Подтверждение", "Сверка"],
  loading: "Загружаем данные…",
  retry: "Повторить",
  cancel: "Отмена",
} as const;
export type Page = keyof typeof ru.pages;
export type Role = keyof typeof ru.roles;
export type Source = keyof typeof ru.sources;
export type Entity = keyof typeof ru.entities;
export const money = (amount: number) =>
  amount.toLocaleString("ru-RU", { maximumFractionDigits: 2 }) + " ₽";
export const dateTime = (stamp: string) =>
  new Date(stamp).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Europe/Moscow",
  });
export const shortDate = (value: string) =>
  new Date(value + "-01T12:00:00Z").toLocaleString("ru-RU", { year: "numeric", month: "long" });
