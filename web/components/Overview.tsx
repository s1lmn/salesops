import { useState } from "react";
import {
  ArrowRightLeft,
  BadgeCheck,
  Download,
  Timer,
  TriangleAlert,
} from "lucide-react";
import { useApp, useData } from "../lib/api";
import { dateTime, money, ru, shortDate } from "../lib/ru";
import type { Analytics, Lead, Stage } from "../lib/types";
import { Badge, Empty, Header, LinkButton, Wait } from "./ui";

function Funnel({ stages, total }: { stages: Stage[]; total: number }) {
  if (!total) return <Empty title="За этот период сделок нет" />;
  return (
    <div className="funnel tableWrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Этап</th>
            <th scope="col">Дошли</th>
            <th scope="col">Конверсия</th>
          </tr>
        </thead>
        <tbody>
          {stages.slice(0, 4).map((s, i) => (
            <tr key={s.id}>
              <th scope="row">{s.name}</th>
              <td>
                <div className="funnelBar">
                  <span>{s.reached}</span>
                  <progress aria-label={s.name} max={total} value={s.reached} />
                </div>
              </td>
              <td>
                {i === 0
                  ? "100%"
                  : s.conversion === null
                    ? "—"
                    : s.conversion.toLocaleString("ru-RU") + "%"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Filters({
  data,
  pipe,
  setPipe,
  month,
  setMonth,
}: {
  data: Analytics;
  pipe: string;
  setPipe: (p: string) => void;
  month: string;
  setMonth: (m: string) => void;
}) {
  return (
    <div className="row wrap filters">
      <select
        aria-label="Воронка продаж"
        value={pipe}
        onChange={(e) => setPipe(e.target.value)}
      >
        <option value="all">Все воронки</option>
        {data.pipelines.map((v, i) => (
          <option key={v} value={"p" + (i + 1)}>
            {v}
          </option>
        ))}
      </select>
      <select
        aria-label="Когорта"
        value={month}
        onChange={(e) => setMonth(e.target.value)}
      >
        <option value="all">Все когорты</option>
        {data.cohorts.map((m) => (
          <option key={m} value={m}>
            {shortDate(m)}
          </option>
        ))}
      </select>
    </div>
  );
}
export function Overview() {
  const { go, session } = useApp();
  const [pipe, setPipe] = useState("all");
  const [month, setMonth] = useState("all");
  const { data, error, reload } = useData<Analytics>(
    "/analytics?pipeline=" + pipe + "&cohort=" + month,
  );
  const leads = useData<Lead[]>(session.role !== "viewer" ? "/inbox" : null);
  if (!data) return <Wait error={error} reload={reload} />;
  const { deals, won, booked, sla, stages, losses, incidents } = data;
  const missing = incidents.missing || 0;
  const matched = sla.total - missing;
  const slaRate = sla.answered
    ? Math.round((100 * sla.within) / sla.answered)
    : 0;
  const metrics = [
    {
      title: "Сделки",
      value: deals,
      detail: stages.slice(0, 3).reduce((n, s) => n + s.count, 0) + " в работе",
    },
    { title: "Успешные", value: won, detail: "Сумма закрытых сделок" },
    {
      title: "Конверсия",
      value: deals
        ? ((100 * won) / deals).toLocaleString("ru-RU", {
            maximumFractionDigits: 1,
          }) + "%"
        : "—",
      detail: "От запроса до успеха",
    },
    {
      title: "Сумма продаж",
      value: money(booked),
      detail: "По успешным сделкам",
    },
  ];
  return (
    <>
      <Header
        title="Обзор продаж"
        detail={"Срез на " + dateTime(data.time) + " МСК · CRM-источник"}
      >
        <a
          className="button"
          href="/api/export/analytics?format=csv"
          title="Все когорты и воронки"
        >
          <Download />
          Все этапы · CSV
        </a>
        {session.role === "admin" && (
          <button className="primary" onClick={() => go("migration")}>
            <ArrowRightLeft />
            Начать перенос
          </button>
        )}
      </Header>
      <div className="row between wrap controls">
        <h2>Показатели воронки</h2>
        <Filters {...{ data, pipe, setPipe, month, setMonth }} />
      </div>
      <section className="metrics">
        {metrics.map(({ title, value, detail }, i) => (
          <article key={title} className="metric">
            <span>{title}</span>
            <strong>{value}</strong>
            <small>{i === 1 ? stages[4].count + " отказов" : detail}</small>
          </article>
        ))}
      </section>
      <div className="duo">
        <section className="card chart">
          <div className="cardHead">
            <div>
              <h2>Путь сделки</h2>
              <p>Дошли до этапа · конверсия от предыдущего</p>
            </div>
            {session.role !== "viewer" && (
              <LinkButton onClick={() => go("pipeline")}>К доске</LinkButton>
            )}
          </div>
          <Funnel stages={stages} total={deals} />
        </section>
        <section className="card quality">
          <h2>Сверка заявок</h2>
          <div className="health">
            <strong>
              {matched} / {sla.total}
            </strong>
            <span>заявок найдены в CRM</span>
            <progress
              aria-label="Заявки в CRM"
              max={sla.total || 1}
              value={matched}
            />
            <small>Пропущено: {missing}</small>
          </div>
          <div className={"qualityAction" + (missing ? "" : " good")}>
            {missing ? <TriangleAlert /> : <BadgeCheck />}
            {session.role === "viewer" ? (
              missing ? (
                "Есть пропуски"
              ) : (
                "Все на месте"
              )
            ) : (
              <LinkButton onClick={() => go("diagnostics")}>
                {missing ? "Разобрать пропуски" : "К диагностике"}
              </LinkButton>
            )}
          </div>
        </section>
        {session.role !== "viewer" ? (
          <section className="card">
            <div className="cardHead">
              <h2>Последние заявки</h2>
              <LinkButton onClick={() => go("inbox")}>Все заявки</LinkButton>
            </div>
            {!leads.data ? (
              <Wait error={leads.error} reload={leads.reload} />
            ) : (
              leads.data.slice(0, 4).map((l) => (
                <div key={l.id} className="compactLead">
                  <div>
                    <b>{l.title}</b>
                    <small>
                      {l.id} · {ru.sources[l.source]}
                    </small>
                  </div>
                  <span>{dateTime(l.arrived).slice(-5)}</span>
                  <Badge
                    tone={l.replied ? "ok" : l.breached ? "warn" : "accent"}
                  >
                    {l.replied
                      ? "Ответили"
                      : l.breached
                        ? "Просрочено"
                        : "В работе"}
                  </Badge>
                </div>
              ))
            )}
          </section>
        ) : (
          <section className="card">
            <h2>Входящие заявки</h2>
            <p>Доступны только агрегированные данные.</p>
            <div className="bigstat">
              {sla.open} / {sla.total}
            </div>
            Ожидают ответа
          </section>
        )}
        <section className="card">
          <div className="cardHead">
            <h2>Причины потерь</h2>
            <Badge>{stages[4].count}</Badge>
          </div>
          {Object.entries(losses)
            .sort((a, b) => b[1] - a[1])
            .map(([name, n]) => (
              <div className="loss" key={name}>
                <div className="row between">
                  <span>{name}</span>
                  <b>{n}</b>
                </div>
                <progress max={stages[4].count || 1} value={n} />
              </div>
            ))}
          {!Object.keys(losses).length && <Empty title="Отказов нет" />}
        </section>
      </div>
      <section className="card slaBar">
        <Timer />
        <div>
          <b>Ответы в срок · все заявки</b>
          <p>
            {sla.within} из {sla.answered} ответов в рамках SLA · {sla.late}{" "}
            просрочено без ответа
          </p>
        </div>
        <strong>{slaRate}%</strong>
      </section>
    </>
  );
}
