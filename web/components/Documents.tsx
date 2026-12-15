import { useState } from "react";
import { Check, Download, FileText, Plus, Send, X } from "lucide-react";
import { useApp, useData } from "../lib/api";
import type { Lead, Line, Proposal, Template } from "../lib/types";
import { money } from "../lib/ru";
import { Badge, Header, Wait } from "./ui";

function Builder({ template, leads }: { template: Template; leads: Lead[] }) {
  const { busy, mutate, confirm, announce } = useApp();
  const [lead, select] = useState(
    () => leads.find((l) => l.id === sessionStorage.getItem("proposal-lead"))?.id || leads[0]?.id || "",
  );
  const [buyer, name] = useState("Студия «Горизонт»");
  const [lines, edit] = useState<Line[]>(template.lines);
  const [doc, preview] = useState<Proposal>();
  const [saved, mark] = useState(false);
  const canContact = leads.find((item) => item.id === doc?.lead)?.consent === true;
  const total = lines.reduce((v, l) => v + l.price * l.qty, 0);
  function patch(i: number, line: Partial<Line>) {
    edit(lines.map((l, n) => (n === i ? { ...l, ...line } : l)));
  }
  async function send() {
    if (
      !doc ||
      !(await confirm(
        "Подтвердить симуляцию?",
        "Для " +
          doc.lead +
          " появится отметка в локальном журнале. Письмо и сообщения реальным получателям не отправляются.",
        "Только симуляция",
      ))
    )
      return;
    if (
      await mutate(
        "/documents/" + doc.id + "/send",
        { confirm: true },
        "Симуляция записана. Ничего не отправлено.",
      )
    )
      mark(true);
  }
  if (doc)
    return (
      <>
        <Header title="Предпросмотр КП" detail={"Для " + doc.buyer + " · " + doc.lead}>
          <button
            onClick={() => {
              preview(undefined);
              mark(false);
            }}
          >
            Редактировать
          </button>
        </Header>
        <div className="docReview">
          <section className="paper">
            <div className="row between">
              <b>{template.seller}</b>
              <code>№ {doc.id.toUpperCase()}</code>
            </div>
            <small>{template.details}</small>
            <h2>{template.title}</h2>
            <p>Заказчик: {doc.buyer}</p>
            <div className="tableWrap">
              <table>
                <thead>
                  <tr>
                    <th>Услуга</th>
                    <th>Кол-во</th>
                    <th>Цена</th>
                    <th>Стоимость</th>
                  </tr>
                </thead>
                <tbody>
                  {doc.lines.map((l, i) => (
                    <tr key={i}>
                      <td>{l.title}</td>
                      <td>{l.qty}</td>
                      <td>{money(l.price / 100)}</td>
                      <td>{money((l.qty * l.price) / 100)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="total">
              <b>Итого</b>
              <strong>{money(doc.total / 100)}</strong>
            </div>
            <small>Действует 14 дней · Без НДС · Демо, не для оплаты</small>
          </section>
          <section className="card stack">
            <h2>Файлы</h2>
            <a
              className="button"
              href={"/api/documents/" + doc.id + "/file?format=pdf"}
              target="_blank"
              rel="noreferrer"
            >
              <FileText />
              Открыть PDF
            </a>
            <a className="button" href={"/api/documents/" + doc.id + "/file?format=docx"}>
              <Download />
              Скачать DOCX
            </a>
            {canContact ? (
              <>
                <a className="button" href={"/api/documents/" + doc.id + "/file?format=eml"}>
                  <Download />
                  Скачать черновик .eml
                </a>
                <small>Письмо с PDF без адресата. Откройте в почтовой программе. Отправки нет.</small>
              </>
            ) : (
              <small>Нет согласия на контакт. Доступны только PDF и DOCX.</small>
            )}
            <hr />
            <Badge tone={saved ? "ok" : "accent"}>
              {saved ? "Записано в журнал" : "Локальный режим"}
            </Badge>
            <p>Ни одно сообщение не покинет лабораторию.</p>
            <button className="primary" disabled={busy || saved || !canContact} onClick={send}>
              {saved ? (
                <>
                  <Check />
                  Симуляция выполнена
                </>
              ) : (
                <>
                  <Send />
                  Тест отправки
                </>
              )}
            </button>
          </section>
        </div>
      </>
    );
  return (
    <>
      <Header
        title="Коммерческое предложение"
        detail={template.seller + " · Все цены в рублях, без НДС"}
      />
      <form
        className="card stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const res = await mutate<Proposal>("/documents/preview", { buyer, lead, lines });
          if (res) {
            if (res.total !== total) {
              announce("Проверьте итог: расчёты не совпадают", true);
              return;
            }
            preview(res);
            window.scrollTo(0, 0);
          }
        }}
      >
        <div className="inputs two">
          <label>
            Заказчик
            <input required value={buyer} maxLength={72} onChange={(e) => name(e.target.value)} />
          </label>
          <label>
            Заявка
            <select required value={lead} onChange={(e) => select(e.target.value)}>
              {leads.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.id} · {l.title}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="cardHead">
          <h2>Позиции · {lines.length} / 10</h2>
          <button
            type="button"
            disabled={lines.length >= 10}
            onClick={() => edit([...lines, { title: "", qty: 1, price: 10000 }])}
          >
            <Plus />
            Добавить
          </button>
        </div>
        <div className="lineItems">
          <div className="docline labels">
            <small>Название услуги</small>
            <small>Кол-во</small>
            <small>Цена, ₽</small>
            <small>Стоимость</small>
          </div>
          {lines.map((l, i) => (
            <div className="docline" key={i}>
              <input
                aria-label={"Услуга " + (i + 1)}
                required
                value={l.title}
                maxLength={46}
                onChange={(e) => patch(i, { title: e.target.value })}
              />
              <input
                aria-label={"Количество " + (i + 1)}
                type="number"
                min={1}
                max={999}
                required
                value={l.qty || ""}
                onChange={(e) => patch(i, { qty: Number(e.target.value) })}
              />
              <input
                aria-label={"Цена " + (i + 1)}
                type="number"
                min="0.01"
                step="0.01"
                max={10000000}
                required
                defaultValue={l.price / 100}
                onChange={(e) => patch(i, { price: Math.round(Number(e.target.value) * 100) })}
                key={"price-" + lines.length}
              />
              <b>{money((l.price * l.qty) / 100)}</b>
              <button
                type="button"
                aria-label={"Удалить позицию " + (i + 1)}
                className="icon"
                disabled={lines.length === 1}
                onClick={() => edit(lines.filter((_, n) => n !== i))}
              >
                <X />
              </button>
            </div>
          ))}
        </div>
        <div className="total">
          <b>Итого</b>
          <strong>{money(total / 100)}</strong>
        </div>
        <footer className="actions">
          <button className="primary" disabled={busy}>
            <FileText />
            Создать предпросмотр
          </button>
        </footer>
      </form>
    </>
  );
}

export function Documents() {
  const leads = useData<Lead[]>("/inbox");
  const template = useData<Template>("/documents/template");
  if (!leads.data || !template.data)
    return (
      <Wait
        error={leads.error || template.error}
        reload={() => {
          leads.reload();
          template.reload();
        }}
      />
    );
  return <Builder template={template.data} leads={leads.data} />;
}
