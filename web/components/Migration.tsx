import { useEffect, useState } from "react";
import {
  ArrowLeft,
  Check,
  CheckCircle,
  CircleDashed,
  Download,
  Info,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import { useApp, useData, request } from "../lib/api";
import type { Duplicate, Job, Report, Snapshot } from "../lib/types";
import { dateTime, ru } from "../lib/ru";
import { Badge, Empty, Header, Keys, Next, Wait } from "./ui";

const faultName: Record<string, string> = {
  none: "штатная",
  half: "остановка на 50%",
  partial: "частичная запись",
  edit: "правка после согласования",
  "401": "истечение токена",
  "429": "пауза и повтор",
};
const conflictName: Record<string, string> = {
  skip: "оставить целевую запись",
  manual: "решить вручную",
  update: "обновить только сегмент",
};
const active = (job: Job) =>
  ["queued", "retrying", "running"].includes(job.status);

function Counts({ counts }: { counts: Snapshot["counts"] }) {
  return (
    <div className="counts">
      {Keys(ru.entities)
        .filter((k) => counts[k] > 0)
        .map((k) => (
          <div key={k}>
            <b>{counts[k]}</b>
            <small>{ru.entities[k]}</small>
          </div>
        ))}
    </div>
  );
}
function Capture({
  onCapture,
  onSelect,
}: {
  onCapture: (s: Snapshot) => void;
  onSelect: (j: Job) => void;
}) {
  const { mutate, busy, announce } = useApp();
  const jobs = useData<Job[]>("/migrations");
  const [source, set] = useState("bitrix");
  const [csv, edit] = useState(
    "id,name,email,phone,country\n101,Север,north@example.invalid,+12025550199,US\n102,Юг,south@example.invalid,,",
  );
  return (
    <>
      <section className="card stack">
        <div>
          <h2>Новый перенос</h2>
          <p>
            Сначала снимок источника. Запись в целевую CRM начнётся только после
            подтверждения.
          </p>
        </div>
        <div className="inputs two">
          <label>
            Источник
            <select value={source} onChange={(e) => set(e.target.value)}>
              <option value="bitrix">Битрикс24 (симулятор)</option>
              <option value="csv">CSV · импорт контактов</option>
            </select>
          </label>
          <label>
            Назначение
            <select aria-label="Целевая CRM" defaultValue="amo">
              <option value="amo">amoCRM (симулятор)</option>
            </select>
          </label>
        </div>
        {source === "csv" ? (
          <>
            <label>
              UTF-8 · до 250 КБ · без реальных данных
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (f && f.size <= 250000) edit(await f.text());
                  else announce("Лимит файла 250 КБ", true);
                }}
              />
            </label>
            <label>
              Содержимое CSV
              <textarea
                aria-label="Содержимое CSV"
                rows={6}
                value={csv}
                onChange={(e) => edit(e.target.value)}
              />
            </label>
          </>
        ) : null}
        <footer className="actions">
          <Next
            disabled={busy || (source === "csv" && !csv)}
            onClick={async () => {
              const snap = await mutate<Snapshot>("/migrations/snapshot", {
                source,
                destination: "amo",
                csv: source === "csv" ? csv : "",
              });
              if (snap) onCapture(snap);
            }}
          >
            Создать снимок
          </Next>
        </footer>
      </section>
      <section className="card">
        <div className="cardHead">
          <h2>История переносов</h2>
          <button
            className="icon"
            aria-label="Обновить список"
            onClick={jobs.reload}
          >
            <RefreshCw />
          </button>
        </div>
        {!jobs.data ? (
          <Wait error={jobs.error} reload={jobs.reload} />
        ) : (
          <div className="tableWrap history">
            <table>
              <thead>
                <tr>
                  <th scope="col">Задание</th>
                  <th scope="col">Создано · МСК</th>
                  <th scope="col">Статус</th>
                </tr>
              </thead>
              <tbody>
                {jobs.data.length ? (
                  jobs.data.map((j) => (
                    <tr key={j.id}>
                      <td>
                        <button className="link" onClick={() => onSelect(j)}>
                          <code>{j.id}</code>
                        </button>
                      </td>
                      <td>{dateTime(j.created)}</td>
                      <td>
                        <span className={"jobState " + j.status}>
                          {ru.jobs[j.status]}
                        </span>
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={3}>Переносов пока нет</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
function Mapping({
  snap,
  next,
  back,
}: {
  snap: Snapshot;
  next: (j: Job) => void;
  back: () => void;
}) {
  const { busy, mutate } = useApp();
  const [segment, map] = useState("segment");
  const [policy, change] = useState("skip");
  const [fault, setFault] = useState("none");
  const [owners, setOwners] = useState<Record<string, string>>({});
  const [stages, setStages] = useState<Record<string, string>>({});
  const [loaded, mark] = useState(false);
  return (
    <section className="card stack">
      <div className="cardHead">
        <h2>Соответствия</h2>
        <code>{snap.id}</code>
      </div>
      <Counts counts={snap.counts} />
      {snap.errors.length > 0 && (
        <div className="hint warm">
          <TriangleAlert />
          <div>
            Исключено строк: {snap.errors.length}
            <div className="scrollSmall">
              {snap.errors.map((e) => (
                <div key={e.line}>
                  {e.line}: {e.errors.join(" · ")}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
      {snap.source === "bitrix" && (
        <>
          <label>
            Пользовательское поле · uf_segment
            <select value={segment} onChange={(e) => map(e.target.value)}>
              <option value="segment">Сегмент → segment</option>
              <option value="">Не переносить</option>
            </select>
          </label>
          <details>
            <summary>Сотрудники · {snap.users.length}</summary>
            <div className="inputs">
              {snap.users.map((u) => (
                <label key={u.id}>
                  {u.name} →
                  <select
                    value={owners[u.id] || u.id}
                    onChange={(e) =>
                      setOwners({ ...owners, [u.id]: e.target.value })
                    }
                  >
                    {snap.users.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.name}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
          </details>
          <details>
            <summary>Этапы воронок · {snap.stages.length}</summary>
            <div className="inputs">
              {snap.stages.map((s) => (
                <label key={s.id}>
                  {s.pipeline} · {s.title} →
                  <select
                    value={stages[s.id] || s.id}
                    onChange={(e) =>
                      setStages({ ...stages, [s.id]: e.target.value })
                    }
                  >
                    {snap.stages
                      .filter((x) => x.pipeline === s.pipeline)
                      .map((x) => (
                        <option key={x.id} value={x.id}>
                          {x.title}
                        </option>
                      ))}
                  </select>
                </label>
              ))}
            </div>
          </details>
        </>
      )}
      <div className="inputs two">
        <label>
          Конфликт с целевой записью
          <select value={policy} onChange={(e) => change(e.target.value)}>
            <option value="skip">Оставить целевую</option>
            <option value="manual">Решить вручную</option>
            {snap.source === "bitrix" && (
              <option value="update">Обновить только сегмент</option>
            )}
          </select>
        </label>
        <label>
          Испытание устойчивости
          <select value={fault} onChange={(e) => setFault(e.target.value)}>
            <option value="none">Без сбоев</option>
            <option value="half">Остановка на 50%</option>
            <option value="partial">Частичная запись</option>
            <option value="401">401 · истечение токена</option>
            <option value="429">429 · пауза и повтор</option>
            {snap.source === "bitrix" && (
              <option value="edit">Правка после согласования</option>
            )}
          </select>
        </label>
      </div>
      {fault === "edit" && (
        <div className="hint warm">
          <TriangleAlert />
          <div>
            Для повторного переноса выберите «Обновить только сегмент».
            После подтверждения симулятор изменит сегмент сделки d001 от лица менеджера.
            Система должна сохранить эту правку и выделить сделку для проверки.
          </div>
        </div>
      )}
      <div className="hint">
        <Info />
        Контакты сохраняются раздельно. Общее поле не означает, что у записей
        один владелец.
      </div>
      <footer className="actions between">
        <button onClick={back}>
          <ArrowLeft />К снимку
        </button>
        <Next
          disabled={!snap.counts.contacts || busy || loaded}
          onClick={async () => {
            mark(true);
            const result = await mutate<Job>("/migrations/preview", {
              snapshot_id: snap.id,
              field_mapping:
                segment && snap.source === "bitrix"
                  ? { uf_segment: segment }
                  : {},
              stage_mapping: stages,
              user_mapping: owners,
              policy,
              fault,
            });
            if (result) next(result);
            else mark(false);
          }}
        >
          Предпросмотр
        </Next>
      </footer>
    </section>
  );
}

function DuplicateReview({ job }: { job: Job }) {
  const { mutate, busy } = useApp();
  const pairs = useData<Duplicate[]>("/duplicates?job=" + job.id);
  async function resolve(id: string, decision: string) {
    if (
      await mutate(
        "/duplicates/" + id + "/resolve",
        { decision },
        "Решение сохранено",
      )
    )
      pairs.reload();
  }
  if (!pairs.data) return <Wait error={pairs.error} reload={pairs.reload} />;
  return (
    <div className="scrollSmall">
      {pairs.data.map((d) => (
        <div key={d.id} className="row wrap between compactLine">
          <code>
            {d.left} / {d.right}
          </code>
          <Badge tone={d.reason !== "email" ? "warn" : ""}>
            {d.reason === "phone"
              ? "Общий телефон"
              : d.reason === "target"
                ? "Конфликт"
                : "Email"}
          </Badge>
          {d.decision ? (
            <Badge tone="ok">Решено: {d.decision === "separate" ? "оставить раздельно" :
              d.decision === "keep_target" ? "оставить целевую запись" : "обновить сегмент"}</Badge>
          ) : d.reason === "target" ? (
            <div className="row wrap">
              <button
                disabled={busy}
                onClick={() => resolve(d.id, "keep_target")}
              >
                Оставить целевую
              </button>
              {d.left.includes(":deals:") && (
                <button
                  disabled={busy}
                  onClick={() => resolve(d.id, "update_segment")}
                >
                  Обновить сегмент
                </button>
              )}
            </div>
          ) : (
            <button disabled={busy} onClick={() => resolve(d.id, "separate")}>
              Оставить раздельно
            </button>
          )}
        </div>
      ))}
      {!pairs.data.length && <Empty title="Нет кандидатов" />}
    </div>
  );
}

function Preview({
  job,
  proceed,
  back,
}: {
  job: Job;
  proceed: () => void;
  back: () => void;
}) {
  const p = job.preview;
  return (
    <section className="card stack">
      <div>
        <h2>Результат пробного запуска</h2>
        <p>
          {p.source === "csv" ? "CSV" : "Битрикс24"} → amoCRM. Запись не
          выполнялась.
        </p>
      </div>
      <Counts counts={p.counts} />
      <div className="resultGrid">
        <div>
          <b>{p.new}</b>Новых записей
        </div>
        <div>
          <b>{p.unchanged}</b>Без изменений
        </div>
        <div>
          <b>{p.conflicts}</b>Конфликтов
        </div>
      </div>
      <div className="hint warm">
        <TriangleAlert />
        <div>
          <b>
            Совпадений email: {p.matches.email || 0} · Общих телефонов:{" "}
            {p.matches.phone || 0}
          </b>
          <br />
          Истории не объединяются. Без решения пары останутся в очереди.
        </div>
      </div>
      <details open={Boolean(p.matches.target)}>
        <summary>Кандидаты и ручная проверка</summary>
        <DuplicateReview job={job} />
      </details>
      <details>
        <summary>Сравнение до и после</summary>
        <pre>{JSON.stringify(p.sample, null, 2)}</pre>
      </details>
      <div className="hint">
        <Info />
        <div>
          Не переносятся:{" "}
          {Object.entries(p.unsupported)
            .map(([key, n]) => key + " (" + n + ")")
            .join(", ")}
          . Ошибки строк: {p.invalid.length}. Телефоны без определённой страны
          сохраняются без догадок: {p.unknown_phones}.
        </div>
      </div>
      <footer className="actions between">
        <button onClick={back}>
          <ArrowLeft />
          Назад
        </button>
        <Next onClick={proceed}>К подтверждению</Next>
      </footer>
    </section>
  );
}
function Approval({
  job,
  back,
  next,
}: {
  job: Job;
  back: () => void;
  next: (j: Job) => void;
}) {
  const [checked, check] = useState(false);
  const { busy, mutate } = useApp();
  return (
    <section className="card stack">
      <ShieldCheck className="standout" />
      <h2>Подтверждение переноса</h2>
      <p>
        Будет обработано {job.total} записей. Политика конфликтов: {conflictName[job.policy] ?? job.policy}.
        Назначение: локальный симулятор amoCRM. Внешние системы не используются.
      </p>
      {job.fault === "edit" && (
        <p>Тест: перед записью менеджер изменит сегмент сделки d001 в симуляторе.</p>
      )}
      <label className="check">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => check(e.target.checked)}
        />
        Я проверил соответствия и исключения
      </label>
      <footer className="actions between">
        <button onClick={back}>
          <ArrowLeft />
          Назад
        </button>
        <button
          disabled={busy || !checked}
          className="primary"
          onClick={async () => {
            const r = await mutate<Job>("/migrations/" + job.id + "/approve", {
              confirm: true,
            });
            if (r) next(r);
          }}
        >
          <Check />
          Подтвердить перенос
        </button>
      </footer>
    </section>
  );
}
function Result({ job, report }: { job: Job; report: Report }) {
  const t = report.totals;
  const drift = report.issues.filter((issue) =>
    ["destination-changed", "destination-deleted"].includes(issue.reason),
  );
  return (
    <section className="card stack">
      <div className="cardHead">
        <h2>Сверка назначения</h2>
        <Badge tone={report.clean ? "ok" : "warn"}>
          {report.clean ? <CheckCircle /> : <TriangleAlert />}
          {report.clean ? "Расхождений нет" : "Нужна проверка"}
        </Badge>
      </div>
      {drift.length > 0 && (
        <div className="hint warm" role="status">
          <TriangleAlert />
          <div>
            <b>Изменения после предпросмотра: {drift.length}</b>
            <p>
              {drift.slice(0, 3).map((i) => i.id).join(", ")}{drift.length > 3 && "…"}.
              Данные отличаются от ожидаемых.
              Сверьте изменения и создайте новый предпросмотр.
            </p>
          </div>
        </div>
      )}
      <div className="resultGrid">
        <div>
          <b>{report.kinds.deals.verified}</b>Сделок сверено
        </div>
        <div>
          <b>{report.links}</b>Связей проверено
        </div>
        <div>
          <b>
            {report.explained} / {t.source}
          </b>
          Строк с результатом
        </div>
      </div>
      <div className="tableWrap">
        <table>
          <thead>
            <tr>
              <th>Сущность</th>
              <th>Источник</th>
              <th>Цель</th>
              <th>Пропуски</th>
              <th>Пропущено по правилу</th>
              <th>Отличия</th>
              <th>Потеряно связей</th>
            </tr>
          </thead>
          <tbody>
            {Keys(ru.entities).map((k) => {
              const r = report.kinds[k];
              return (
                <tr key={k}>
                  <td>{ru.entities[k]}</td>
                  <td>{r.source}</td>
                  <td>{r.destination}</td>
                  <td>{r.missing}</td>
                  <td>{r.skipped}</td>
                  <td>{r.mismatched}</td>
                  <td>{r.broken_links}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {report.issues.length > 0 && (
        <details>
          <summary>Несовпадения · {report.issues.length}</summary>
          <pre>{JSON.stringify(report.issues, null, 2)}</pre>
        </details>
      )}
      <details>
        <summary>Контакты и решения</summary>
        <DuplicateReview job={job} />
      </details>
      <p>
        Только записи этого снимка · {dateTime(report.checked)} МСК. Отчёт
        восстановления не удаляет данные.
      </p>
      <div className="row wrap">
        <a
          className="button"
          href={"/api/migrations/" + job.id + "/reconciliation"}
          download="reconciliation.json"
        >
          <Download />
          Сверка · JSON
        </a>
        <a
          className="button"
          href={"/api/migrations/" + job.id + "/recovery"}
          download="recovery.json"
        >
          <Download />
          Карта ID
        </a>
      </div>
    </section>
  );
}

function Execution({
  job,
  onChange,
}: {
  job: Job;
  onChange: (j: Job) => void;
}) {
  const { mutate, busy, go, announce } = useApp();
  const [report, setReport] = useState<Report>();
  const url = "/migrations/" + job.id;
  const running = active(job);
  const latest = report || job.report;
  const percent = Math.round((100 * job.checkpoint) / job.total);
  useEffect(() => {
    if (!running) return;
    let alive = true;
    let handle: number;
    async function poll() {
      try {
        const fresh = await request<Job>(url);
        if (alive) onChange(fresh);
      } catch (e) {
        if (alive) announce((e as Error).message, true);
      }
      if (alive) handle = window.setTimeout(poll, 800);
    }
    handle = window.setTimeout(poll, 350);
    return () => {
      alive = false;
      clearTimeout(handle);
    };
  }, [url, running, onChange, announce]);
  async function run(action: string) {
    const next = await mutate<Job>(url + "/" + action);
    if (next) {
      setReport(undefined);
      onChange(next);
    }
  }
  return (
    <>
      <section className="card stack">
        <div className="cardHead">
          <h2>{ru.jobs[job.status]}</h2>
          <code>{job.id}</code>
        </div>
        <div className="row between">
          <b>
            {job.checkpoint} / {job.total} записей
          </b>
          <b>Обработано: {percent}%</b>
        </div>
        <progress value={job.checkpoint} max={job.total} />
        <p>
          Попытка {job.attempt} · Проверка:{" "}
          {faultName[job.fault] ?? job.fault} · Сохраняем прогресс
          после каждого пакета.
        </p>
        {job.error && (
          <div className="hint warm">
            <TriangleAlert />
            {job.error === "checkpoint-50%" ? "Пауза на половине переноса" : job.error} ·{" "}
            {job.error.startsWith("401")
              ? "Проверьте подключение amoCRM и повторите."
              : running
                ? "Задание повторится автоматически."
                : "Можно продолжить с сохранённой позиции."}
          </div>
        )}
        <div className="row wrap">
          {running ? (
            <button onClick={() => run("cancel")} disabled={busy || job.cancel}>
              <Pause />
              {job.cancel ? "Останавливаем…" : "Остановить"}
            </button>
          ) : !job.report ? (
            <button
              className="primary"
              onClick={() => run("execute")}
              disabled={busy}
            >
              <Play />
              {job.status === "approved" ? "Запустить перенос" : "Продолжить"}
            </button>
          ) : (
            <Next onClick={() => go("diagnostics")}>Проверить заявки</Next>
          )}
          {!running && job.status !== "approved" && (
            <button
              onClick={async () => {
                try {
                  setReport(await request<Report>(url + "/reconciliation"));
                  announce("Назначение прочитано заново");
                } catch (e) {
                  announce((e as Error).message, true);
                }
              }}
            >
              <RefreshCw />
              Сверить сейчас
            </button>
          )}
          {job.error?.startsWith("401") && (
            <button onClick={() => go("connections")}>Подключения</button>
          )}
        </div>
      </section>
      {latest && <Result job={job} report={latest} />}
    </>
  );
}

export function Migration() {
  const [step, set] = useState(0);
  const [snapshot, capture] = useState<Snapshot>();
  const [job, update] = useState<Job>();
  const reset = () => {
    set(0);
    capture(undefined);
    update(undefined);
  };
  const choose = (j: Job) => {
    update(j);
    set(j.status === "preview" ? 2 : 4);
    window.scrollTo(0, 0);
  };
  return (
    <>
      <Header title="Миграция" detail="Битрикс24 / CSV → amoCRM">
        {step > 0 && <button onClick={reset}>К списку переносов</button>}
      </Header>
      <ol className="steps">
        {ru.steps.map((name, i) => (
          <li
            key={name}
            className={step > i ? "done" : step === i ? "current" : ""}
            aria-current={step === i ? "step" : undefined}
          >
            <span>
              {step > i ? <Check /> : step === i ? <CircleDashed /> : i + 1}
            </span>
            {name}
          </li>
        ))}
      </ol>
      {step === 0 && (
        <Capture
          onCapture={(s) => {
            capture(s);
            set(1);
          }}
          onSelect={choose}
        />
      )}
      {step === 1 && snapshot && (
        <Mapping snap={snapshot} back={reset} next={choose} />
      )}
      {step === 2 && job && (
        <Preview
          job={job}
          proceed={() => set(3)}
          back={() => set(snapshot ? 1 : 0)}
        />
      )}
      {step === 3 && job && (
        <Approval job={job} back={() => set(2)} next={choose} />
      )}
      {step === 4 && job && <Execution job={job} onChange={update} />}
    </>
  );
}
