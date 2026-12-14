import { useState } from "react";
import {
  ArrowRight,
  Check,
  Clock3,
  Download,
  FileText,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Unplug,
  Users,
  X,
} from "lucide-react";
import { useApp, useData } from "../lib/api";
import { dateTime, money, ru, type Source } from "../lib/ru";
import type { Analytics, Connection, Deal, Duplicate, Incident, Lead, Log, Rules } from "../lib/types";
import { Badge, Empty, Header, Keys, Next, Wait } from "./ui";

export function Connections() {
  const { data, error, reload } = useData<Connection[]>("/connections");
  const { mutate, busy, go } = useApp();
  if (!data) return <Wait {...{ error, reload }} />;
  return (
    <>
      <Header title="Подключения" detail="Изолированный контур. Внешние CRM не подключены.">
        <Next onClick={() => go("migration")}>К миграции</Next>
      </Header>
      <div className="stack">
        {data.map((c) => (
          <section className="card connector" key={c.id}>
            <div className={"emblem " + c.id}>
              {c.id === "bitrix" ? "24" : c.id === "amo" ? "a" : <FileText />}
            </div>
            <div>
              <div className="row wrap">
                <h2>{c.name}</h2>
                <Badge tone={c.state === "expired" ? "warn" : ""}>
                  {c.state === "expired" ? "401 · истёк" : c.mode}
                </Badge>
              </div>
              <p>
                {c.id === "csv"
                  ? "Импорт контактов из файла · UTF-8 до 250 КБ"
                  : c.id === "amo"
                    ? "Назначение · запись, повтор и обратное чтение"
                    : "Источник · снимок, доска и восстановление заявок"}
              </p>
              <small>
                {c.checked ? "Проверено " + dateTime(c.checked) + " МСК" : "Ещё не проверено"}
              </small>
            </div>
            <button
              disabled={busy}
              onClick={async () => {
                const res = await mutate<{ ok: boolean }>(
                  "/connections/" + c.id + "/test",
                  {},
                  c.name + ": доступно локально",
                );
                if (res) reload();
              }}
            >
              <Unplug />
              Проверить
            </button>
          </section>
        ))}
        <section className="card">
          <h2>Адаптеры внешнего чтения</h2>
          <p>
            Bitrix24 REST и amoCRM API v4 · Adapter unverified. Доступ только из отдельной консоли
            администратора. Секреты и клиентские данные не загружаются в демо.
          </p>
        </section>
        <section className="card">
          <h2>Экспорт источника</h2>
          {(["contacts", "deals", "inbox"] as const).map((k) => (
            <div className="row between compactLine" key={k}>
              <b>{k === "inbox" ? "Заявки" : ru.entities[k]}</b>
              <div className="row">
                {["csv", "json"].map((fmt) => (
                  <a className="button" key={fmt} href={"/api/export/" + k + "?format=" + fmt}>
                    <Download />
                    {fmt.toUpperCase()}
                  </a>
                ))}
              </div>
            </div>
          ))}
        </section>
      </div>
    </>
  );
}

function Compare({ id }: { id: string }) {
  const [show, toggle] = useState(false);
  const records = useData<
    { id: string; name: string; email: string; phone: string | null; history: number }[]
  >(show ? "/duplicates/" + id + "/compare" : null);
  return (
    <div className="compare">
      <button onClick={() => toggle(!show)} aria-expanded={show}>
        {show ? "Скрыть пару" : "Сравнить"}
      </button>
      {show &&
        (!records.data ? (
          <Wait error={records.error} reload={records.reload} />
        ) : (
          records.data.map((r) => (
            <div className="hint" key={r.id}>
              <div>
                <b>
                  {r.name} · {r.id}
                </b>
                <br />
                {r.email} · {r.phone || "Без номера"}
                <br />
                Записей истории: {r.history}
              </div>
            </div>
          ))
        ))}
    </div>
  );
}
export function Diagnostics() {
  const incidents = useData<Incident[]>("/incidents");
  const log = useData<Log[]>("/audit");
  const pairs = useData<(Duplicate & { job: string })[]>("/duplicates/open");
  const { mutate, confirm, go, busy, session } = useApp();
  const reload = () => {
    incidents.reload();
    log.reload();
    pairs.reload();
  };
  if (!incidents.data) return <Wait error={incidents.error} reload={reload} />;
  const missing = incidents.data.filter((i) => i.kind === "missing");
  return (
    <>
      <Header
        title="Диагностика"
        detail="Сопоставление заявок по external_id. Повторы не создают новых лидов."
      >
        <button onClick={reload}>
          <RefreshCw />
          Сверить снова
        </button>
      </Header>
      <div className="diagGrid">
        <section className="card">
          <div className="cardHead">
            <h2>Нет в CRM</h2>
            <Badge tone={missing.length ? "warn" : "ok"}>{missing.length} заявок</Badge>
          </div>
          <p>Заявки из Inbox без соответствия в Битрикс24.</p>
          {missing.map((i) => (
            <div className="incident" key={i.key}>
              <div className="iconTile">
                <Users />
              </div>
              <div>
                <code>{i.ref}</code>
                <small>{i.description}</small>
              </div>
              <button
                disabled={busy}
                onClick={async () => {
                  if (
                    await confirm(
                      "Восстановить " + i.ref + "?",
                      "В локальном симуляторе Битрикс24 появится одна запись. Реальная CRM не изменится.",
                      "Подтвердить",
                    )
                  ) {
                    const result = await mutate(
                      "/incidents/" + i.ref + "/recover",
                      { confirm: true },
                      "Заявка " + i.ref + " учтена в CRM",
                    );
                    if (result) reload();
                  }
                }}
              >
                Восстановить
              </button>
            </div>
          ))}
          {!missing.length && (
            <Empty title="Все заявки найдены">
              <ShieldCheck />
            </Empty>
          )}
        </section>
        <section className="card">
          <h2>Сигналы интеграций</h2>
          {incidents.data
            .filter((i) => i.kind !== "missing")
            .map((i) => (
              <article className="issue" key={i.key}>
                <Badge tone="warn">{ru.incidents[i.kind]}</Badge>
                <h3>{i.ref}</h3>
                <p>{i.description}</p>
                {i.kind === "token" ? (
                  session.role === "admin" ? (
                    <button onClick={() => go("connections")}>Проверить подключение</button>
                  ) : (
                    <small>Передайте администратору</small>
                  )
                ) : i.kind === "lag" ? (
                  <small>Порог 5 минут. Сравните время события и приёма в заявке.</small>
                ) : (
                  <small>Проверьте историю обеих записей вручную.</small>
                )}
              </article>
            ))}
          {incidents.data.length === missing.length && <Empty title="Других сигналов нет" />}
        </section>
      </div>
      <details className="card">
        <summary>Совпадения контактов · ручная очередь ({pairs.data?.length ?? 0})</summary>
        <p>
          Первые 100 кандидатов из всех снимков. Совпадение не объединяет людей или их истории. Сравните
          исходные данные перед решением.
        </p>
        {!pairs.data ? (
          <Wait error={pairs.error} reload={pairs.reload} />
        ) : (
          <div className="scrollSmall">
            {pairs.data.map((d) => (
              <div className="row wrap between compactLine" key={d.id}>
                <code>
                  {d.left} / {d.right} · {d.job}
                </code>
                <Badge tone={d.reason === "phone" ? "warn" : ""}>
                  {d.reason === "phone" ? "Общий телефон" : "Email"}
                </Badge>
                <Compare id={d.id} />
                <button
                  disabled={busy}
                  onClick={async () => {
                    if (
                      (await confirm(
                        "Оставить раздельно?",
                        "Истории обеих записей сохранятся. Решение попадёт в журнал.",
                        "Оставить",
                      )) &&
                      (await mutate(
                        "/duplicates/" + d.id + "/resolve",
                        { decision: "separate" },
                        "Решение сохранено",
                      ))
                    )
                      reload();
                  }}
                >
                  Оставить раздельно
                </button>
              </div>
            ))}
            {!pairs.data.length && <Empty title="Нет открытых кандидатов" />}
          </div>
        )}
      </details>
      <section className="card">
        <div className="cardHead">
          <h2>Журнал действий</h2>
          <small>Последние 60 · МСК</small>
        </div>
        {!log.data ? (
          <Wait error={log.error} reload={log.reload} />
        ) : (
          <div className="tableWrap journal">
            <table>
              <thead>
                <tr>
                  <th>Время</th>
                  <th>Роль</th>
                  <th>Операция</th>
                  <th>Ссылка</th>
                </tr>
              </thead>
              <tbody>
                {log.data.map((e, i) => (
                  <tr key={i}>
                    <td>{dateTime(e.at)}</td>
                    <td>{e.role}</td>
                    <td>
                      <code>{e.action}</code>
                    </td>
                    <td>{e.ref || "·"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

function NewLead({ done }: { done: () => void }) {
  const { mutate, busy, announce } = useApp();
  const [source, pick] = useState<Source>("site");
  const [external, set] = useState(() => "DEMO-" + Date.now());
  return (
    <form
      className="card stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const body = new FormData(e.currentTarget);
        const result = await mutate<{ created: boolean }>("/inbox/events", {
          external_id: external,
          source,
          title: body.get("title"),
          consent: body.has("consent"),
          telegram_start: body.has("start"),
        });
        if (result) {
          announce(result.created ? "Заявка добавлена" : "Этот ID уже учтён");
          done();
        }
      }}
    >
      <div className="cardHead">
        <h2>Новая тестовая заявка</h2>
        <Badge>Simulator</Badge>
      </div>
      <div className="inputs">
        <label>
          Источник
          <select value={source} onChange={(e) => pick(e.target.value as Source)}>
            {Keys(ru.sources).map((s) => (
              <option key={s} value={s}>
                {ru.sources[s]}
              </option>
            ))}
          </select>
        </label>
        <label>
          External ID
          <input
            required
            maxLength={50}
            pattern="[a-zA-Z0-9_\-]+"
            value={external}
            onChange={(e) => set(e.target.value)}
          />
        </label>
        <label>
          Запрос
          <input name="title" required maxLength={72} placeholder="Например: аудит CRM" />
        </label>
      </div>
      {source === "telegram" && (
        <label className="check">
          <input type="checkbox" name="start" required />
          Пользователь сам отправил /start
        </label>
      )}
      <label className="check">
        <input type="checkbox" name="consent" required />У заявителя есть согласие на обработку и ответ
      </label>
      <div>
        <button className="primary" disabled={busy}>
          Принять заявку
        </button>
      </div>
    </form>
  );
}

export function InboxView() {
  const leads = useData<Lead[]>("/inbox");
  const stats = useData<Analytics>("/analytics");
  const [newLead, open] = useState(false);
  const [tab, select] = useState("open");
  const [q, query] = useState("");
  const [active, focus] = useState("");
  const { mutate, confirm, busy, go, session } = useApp();
  if (!leads.data || !stats.data)
    return (
      <Wait
        error={leads.error || stats.error}
        reload={() => {
          leads.reload();
          stats.reload();
        }}
      />
    );
  const filtered = leads.data.filter(
    (l) =>
      (tab === "open" ? !l.replied : tab === "late" ? !l.replied && l.breached : true) &&
      (l.id + " " + l.title + " " + ru.sources[l.source]).toLowerCase().includes(q.trim().toLowerCase()),
  );
  const lead = filtered.find((l) => l.id === active) || filtered[0];
  const { sla, users } = stats.data;
  const changed = () => {
    leads.reload();
    stats.reload();
    open(false);
  };
  return (
    <>
      <Header title="Заявки" detail={"Общая очередь · " + dateTime(stats.data.time) + " МСК · Демо-часы"}>
        {session.role !== "operator" && (
          <button
            disabled={busy}
            onClick={async () => {
              if (
                (await confirm(
                  "Перевести демо-часы на час вперёд?",
                  "Появятся напоминания и задачи по просроченным заявкам. Время изменится для всей лаборатории.",
                  "Перевести",
                )) &&
                (await mutate("/demo/advance", { minutes: 60 }, "Демо-время обновлено"))
              )
                changed();
            }}
          >
            <Clock3 />
            +1 час
          </button>
        )}
        <button className="primary" onClick={() => open(!newLead)}>
          {newLead ? <X /> : <Plus />}
          {newLead ? "Закрыть форму" : "Добавить заявку"}
        </button>
      </Header>
      {newLead && (
        <NewLead
          done={() => {
            changed();
            select("open");
            query("");
            focus("");
          }}
        />
      )}
      <div className="row between wrap controls">
        <div className="tabs">
          {[
            ["open", "Открыты", sla.open],
            ["late", "Просрочены", sla.late],
            ["all", "Все", sla.total],
          ].map(([key, label, n]) => (
            <button key={key} aria-pressed={tab === key} onClick={() => select(String(key))}>
              {label} · {n}
            </button>
          ))}
        </div>
        <div className="search">
          <Search />
          <input
            aria-label="Поиск по заявкам"
            value={q}
            onChange={(e) => query(e.target.value)}
            placeholder="ID, запрос или источник"
          />
        </div>
      </div>
      <div className="diagGrid inboxView">
        <section className="card leadList">
          {filtered.map((l) => (
            <button
              className="lead"
              key={l.id}
              aria-pressed={l.id === lead.id}
              onClick={() => focus(l.id)}
            >
              <div>
                <small>
                  {l.id} · {ru.sources[l.source]}
                </small>
                <b>{l.title}</b>
              </div>
              <Badge tone={l.replied ? "ok" : l.breached ? "warn" : "accent"}>
                {l.replied
                  ? "Закрыта"
                  : l.breached
                    ? "SLA истёк"
                    : "До " + dateTime(l.deadline).slice(-5)}
              </Badge>
            </button>
          ))}
          {!lead && <Empty title="Нет подходящих заявок" />}
        </section>
        {lead && (
          <section className="card detail stack">
            <div className="cardHead">
              <code>{lead.id}</code>
              <Badge tone="ok">Согласие · {lead.consent ? "Да" : "Нет"}</Badge>
            </div>
            <h2>{lead.title}</h2>
            <dl>
              <dt>Источник</dt>
              <dd>{ru.sources[lead.source]}</dd>
              <dt>Ответственный</dt>
              <dd>{lead.manager ? users[lead.manager] : "Не назначен"}</dd>
              <dt>Событие</dt>
              <dd>{dateTime(lead.received)}</dd>
              <dt>В очереди</dt>
              <dd>{dateTime(lead.arrived)}</dd>
              <dt>Срок ответа</dt>
              <dd>{dateTime(lead.deadline)}</dd>
              <dt>Ответ</dt>
              <dd>{lead.replied ? dateTime(lead.replied) : "Ожидается"}</dd>
            </dl>
            {lead.task && (
              <div className="hint warm">
                <Clock3 />
                {lead.task} · напоминание {lead.reminder ? dateTime(lead.reminder) : "отложено"}
              </div>
            )}
            {!lead.replied && (
              <button
                className="primary"
                disabled={busy}
                onClick={async () => {
                  if (
                    (await confirm(
                      "Отметить ответ?",
                      "Зафиксируем время ответа на " + lead.id + ". Сообщение не отправляется.",
                      "Отметить",
                    )) &&
                    (await mutate("/inbox/" + lead.id + "/respond", {}, "Ответ зафиксирован"))
                  )
                    changed();
                }}
              >
                <Check />
                Отметить ответ
              </button>
            )}
            <button
              onClick={() => {
                sessionStorage.setItem("proposal-lead", lead.id);
                go("documents");
              }}
            >
              <FileText />
              Подготовить КП
            </button>
          </section>
        )}
      </div>
    </>
  );
}

export function Pipeline() {
  const deals = useData<Deal[]>("/deals");
  const stats = useData<Analytics>("/analytics");
  const [p, pick] = useState("p1");
  const [chosen, choose] = useState<Deal>();
  const { mutate, busy } = useApp();
  if (!stats.data || !deals.data)
    return (
      <Wait
        error={stats.error || deals.error}
        reload={() => {
          stats.reload();
          deals.reload();
        }}
      />
    );
  const data = stats.data;
  return (
    <>
      <Header title="Воронка" detail="Доска источника · Выберите сделку, чтобы обновить этап">
        <select
          aria-label="Выбор воронки"
          value={p}
          onChange={(e) => {
            pick(e.target.value);
            choose(undefined);
          }}
        >
          {data.pipelines.map((title, i) => (
            <option key={title} value={"p" + (i + 1)}>
              {title}
            </option>
          ))}
        </select>
      </Header>
      {chosen && (
        <form
          className="card stack"
          key={chosen.id}
          onSubmit={async (e) => {
            e.preventDefault();
            const fields = new FormData(e.currentTarget);
            const stage = fields.get("stage");
            if (
              await mutate(
                "/deals/" + chosen.id,
                { stage, loss: stage === "lost" ? fields.get("loss") : null },
                "Сделка обновлена",
                "PATCH",
              )
            ) {
              deals.reload();
              choose(undefined);
            }
          }}
        >
          <div className="cardHead">
            <h2>
              {chosen.title} · {money(chosen.amount)}
            </h2>
            <button
              type="button"
              className="icon"
              aria-label="Закрыть сделку"
              onClick={() => choose(undefined)}
            >
              <X />
            </button>
          </div>
          <p>
            {data.users[chosen.owner]} · {chosen.company} / {chosen.contact} ·{" "}
            {chosen.history.map((k) => data.stages.find((s) => k.endsWith("-" + s.id))?.name).join(" → ")}
          </p>
          <div className="row wrap">
            <label>
              Этап
              <select name="stage" defaultValue={chosen.stage.split("-")[1]}>
                {data.stages.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Причина отказа
              <select name="loss" defaultValue={chosen.loss || "Цена"}>
                {["Цена", "Нет ответа", "Сроки", "Выбран другой"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <button disabled={busy} className="primary bottom">
              Сохранить этап
            </button>
          </div>
        </form>
      )}
      <div className="kanban">
        {data.stages.map((stage) => {
          const list = deals.data!.filter((d) => d.stage === p + "-" + stage.id);
          return (
            <section key={stage.id}>
              <h3>
                <i />
                {stage.name} <span>{list.length}</span>
              </h3>
              <small>{money(list.reduce((n, d) => n + d.amount, 0))}</small>
              {list.map((d) => (
                <button
                  key={d.id}
                  aria-pressed={chosen?.id === d.id}
                  onClick={() => {
                    choose(d);
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                >
                  <span>{d.title}</span>
                  <b>{money(d.amount)}</b>
                  <small>
                    {data.users[d.owner]} · {d.uf_segment}
                  </small>
                </button>
              ))}
              {!list.length && <small>Нет сделок</small>}
            </section>
          );
        })}
      </div>
    </>
  );
}

function RulesEditor({ initial, users }: { initial: Rules; users: Record<string, string> }) {
  const { busy, mutate } = useApp();
  const [draft, change] = useState(initial);
  const [channel, pick] = useState<Source>("telegram");
  function toggle<T>(arr: T[], v: T) {
    return arr.includes(v) ? arr.filter((n) => n !== v) : [...arr, v];
  }
  const pool = draft.routes[channel] || [];
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const r = await mutate<Rules>("/rules", draft, "Правила для новых заявок сохранены", "PUT");
        if (r) change(r);
      }}
    >
      <section className="card stack">
        <h2>Первый ответ · Москва, UTC+3</h2>
        <div className="inputs">
          {(["minutes", "start", "end"] as const).map((k, i) => (
            <label key={k}>
              {["Лимит, мин", "Начало, ч", "Конец, ч"][i]}
              <input
                type="number"
                required
                min={[5, 0, 1][i]}
                max={[480, 22, 23][i]}
                value={draft[k]}
                onChange={(e) => change({ ...draft, [k]: Number(e.target.value) })}
              />
            </label>
          ))}
        </div>
        <div className="row wrap">
          {ru.weekdays.map((d, i) => (
            <button
              type="button"
              key={d}
              aria-pressed={draft.days.includes(i)}
              onClick={() => change({ ...draft, days: toggle(draft.days, i) })}
            >
              {d}
            </button>
          ))}
        </div>
        <label>
          Исключения · YYYY-MM-DD через запятую
          <input
            defaultValue={draft.holidays.join(", ")}
            onChange={(e) =>
              change({
                ...draft,
                holidays: e.target.value
                  .split(",")
                  .map((v) => v.trim())
                  .filter(Boolean),
              })
            }
          />
        </label>
        <p>
          После закрытия остаток переносится на следующий рабочий день. Сроки ранее принятых заявок не
          изменятся.
        </p>
      </section>
      <section className="card stack">
        <h2>Доступные менеджеры</h2>
        <div className="row wrap">
          {Object.entries(users).map(([id, name]) => (
            <button
              key={id}
              type="button"
              aria-pressed={draft.available.includes(id)}
              onClick={() => change({ ...draft, available: toggle(draft.available, id) })}
            >
              {name}
            </button>
          ))}
        </div>
        <div className="row wrap">
          <select
            aria-label="Источник для правила"
            value={channel}
            onChange={(e) => pick(e.target.value as Source)}
          >
            {Keys(ru.sources).map((s) => (
              <option key={s} value={s}>
                {ru.sources[s]}
              </option>
            ))}
          </select>
          <ArrowRight />
          Приоритетная группа
        </div>
        <div className="row wrap">
          {Object.entries(users).map(([id, name]) => (
            <label className="check" key={id}>
              <input
                type="checkbox"
                checked={pool.includes(id)}
                onChange={() =>
                  change({ ...draft, routes: { ...draft.routes, [channel]: toggle(pool, id) } })
                }
              />
              {name}
            </label>
          ))}
        </div>
        <p>
          Назначаем по очереди внутри доступной части группы, затем используем общую очередь. Если никого
          нет, заявка остаётся без менеджера.
        </p>
      </section>
      <footer className="actions">
        <button className="primary" disabled={busy || !draft.days.length || draft.end <= draft.start}>
          Сохранить правила
        </button>
      </footer>
    </form>
  );
}

export function RulesView() {
  const rules = useData<Rules>("/rules");
  const users = useData<Analytics>("/analytics");
  if (!rules.data || !users.data)
    return (
      <Wait
        error={rules.error || users.error}
        reload={() => {
          rules.reload();
          users.reload();
        }}
      />
    );
  return (
    <>
      <Header
        title="Правила и SLA"
        detail="Изменения применяются только к новым заявкам и начинают очередь заново."
      />
      <RulesEditor initial={rules.data} users={users.data.users} />
    </>
  );
}
