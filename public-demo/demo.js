"use strict";
// A deliberately small in-memory counterpart of salesops/fixtures.py.
// It checks IDs, relationships and the segment field. Full CRM schemas,
// persistence and transaction handling belong to the local application.
const labels = {
  desk:["Отдел продаж / Аврора","Sales desk / Aurora"], reset:["Сбросить","Reset"],
  demo:["Интерактивная модель · тестовые данные","Interactive model · synthetic data"],
  headline:["300 сделок переезжают в новую CRM","Moving 300 deals to a new CRM"],
  intro:["Продолжите перенос после остановки. Затем проверьте, что будет, если менеджер изменит одну из сделок.","Resume after an interruption. Then see what happens if a manager changes a deal during the next run."],
  preview:["Предпросмотр","Preview"], paused:["Пауза 50%","Paused at 50%"], clean:["Сверено","Verified"],
  changed:["Правка менеджера","Manager edit"], conflict:["Нужна проверка","Review needed"],
  previewTitle:["Сначала справочники, потом сделки","Reference data comes first"],
  previewText:["Переносим 988 записей. У 30 сделок есть ссылки на архивы, их не копируем. Чтобы проверить восстановление, остановим перенос на половине.","Transfer 988 records, excluding 30 legacy archive links. This demo will pause halfway to test recovery."],
  previewAction:["Начать перенос","Start migration"],
  previewTip:["Сегмент из старой CRM появится в новой вместе со сделкой.","The segment will move with its deal."],
  pausedTitle:["Сохранили первые 494 записи","The first 494 records are safe"],
  pausedText:["Перенос прервался на контактах. Продолжите со строки 495: уже записанные данные останутся на месте.","The transfer paused during contacts. Resume at row 495 without rewriting earlier data."],
  pausedAction:["Продолжить с 495-й строки","Resume from row 495"],
  pausedTip:["До сделок очередь ещё не дошла. Карточка d001 пока не создана.","Deals have not been reached yet. There is no d001 card in the destination."],
  cleanTitle:["Все 300 сделок совпали","All 300 deals match"],
  cleanText:["Проверены связи с контактами, компаниями и задачами. Теперь попробуйте повторный перенос, когда менеджер изменит сделку после согласования.","Links to contacts, companies and tasks are intact. Now test a second pass where the manager edits a deal after approval."],
  cleanAction:["Изменить d001 в новой CRM","Edit d001 in the new CRM"],
  cleanTip:["Пока сегмент одинаковый. Повторный перенос согласован для B2B.","Both values still match. The next approved run expects B2B."],
  changedTitle:["Менеджер выбрал VIP вместо B2B","The manager switched B2B to VIP"],
  changedText:["После согласования данные в новой CRM изменились. Запустите второй перенос и проверьте, перезапишет ли он свежую правку.","The destination changed after approval. Run the import again to see whether it overwrites the new value."],
  changedAction:["Повторить перенос и сверить","Rerun and reconcile"],
  changedTip:["VIP есть только в новой CRM. Снимок для переноса всё ещё содержит B2B.","Only the destination shows VIP. The approved snapshot still says B2B."],
  conflictTitle:["Правка сохранена. Одна сделка спорная","Edit preserved. One deal needs review"],
  conflictText:["Обработано 988 строк, совпали 987. Запись d001 не перезаписана. Оператор должен согласовать сегмент с менеджером.","988 rows processed, 987 verified. The import did not overwrite d001. An operator must check its segment with the manager."],
  conflictAction:["Начать перенос заново","Restart migration demo"],
  conflictTip:["В новой CRM осталось VIP. У остальных 299 сделок расхождений нет.","The target kept VIP. The other 299 deals match."],
  processed:["Обработано строк","Rows processed"], deal:["Сделка d001","Deal d001"], field:["Поле: сегмент","Field: segment"],
  source:["Источник","Source"], target:["Новая CRM","New CRM"], register:["Сверка записей","Record check"],
  category:["Раздел","Type"], saved:["В CRM","In CRM"], match:["Совпало","Matched"], sum:["Всего","Total"],
  users:["Сотрудники","Team"], pipelines:["Воронки","Pipelines"], stages:["Этапы","Stages"], companies:["Компании","Companies"],
  contacts:["Контакты","Contacts"], deals:["Сделки","Deals"], tasks:["Задачи","Tasks"], verifiedDeals:["сделок сверено","deals matched"],
  verifiedLinks:["связей проверено","links checked"], mismatch:["расхождений","mismatches"], oneMismatch:["расхождение","mismatch"],
  separate:["Отдельный пример · входящие","Separate example · inbox"], inbox:["Все 50 заявок дошли до CRM?","Did all 50 leads reach the CRM?"],
  audit:["Сверить заявки","Check leads"], choose:["Пропущена","Missing"], cancel:["Отмена","Cancel"], confirm:["Подтвердить","Confirm"],
  initial:["Сравните номера входящих заявок с реестром старой CRM.","Compare incoming lead IDs with the original CRM."],
  missing:["Не найдены: ","Missing: "], recover:["Восстановить","Recover"], question:["Добавить запись в модель CRM? ","Add to the CRM model? "],
  complete:["В реестре все 50 заявок. Повторных записей нет.","The register now has 50 leads with no duplicates."],
  restart:["Сбросить заявки","Reset leads"],
  model:["Вкладка хранит только тестовые ID, связи и сегменты. Сброс или перезагрузка убирает все изменения.","Only synthetic IDs, links and segments live in this tab. Reset or refresh to clear changes."],
  safety:["Нет записи в настоящую CRM, загрузки файлов или отправки сообщений.","No live CRM access, file uploads or message delivery."],
};
let language = 0;
const t = key => labels[key][language];
const byId = id => document.getElementById(id);
const set = (id, value) => byId(id).textContent = value;
const pad = n => String(n).padStart(3,"0");
const rows = [];
function add(kind, count, make) {
  for (let n=1; n<=count; n++) {
    const [id, refs=[], segment=null] = make(n);
    rows.push({kind, id, refs, segment});
  }
}
add("users",10,n=>["u"+n]);
add("pipelines",3,n=>["p"+n]);
add("stages",15,n=>["s"+n,["p"+Math.ceil(n/5)]]);
add("companies",60,n=>["org"+n]);
add("contacts",500,n=>["c"+pad(n),["org"+(1+((n-1)%480+1)%60)]]);
add("deals",300,n=>{
  const contact = 1+n*47%500;
  const pipeline = (n-1)%3+1;
  const rank = (n*11+Math.floor(n/3))%20;
  const stage = (pipeline-1)*5 + [4,9,13,17,20].findIndex(x=>rank<x)+1;
  return ["d"+pad(n),["u"+(n%10+1),"p"+pipeline,"s"+stage,"c"+pad(contact),"org"+(1+((contact-1)%480+1)%60)],n%2?"B2B":"SMB"];
});
add("tasks",100,n=>["t"+n,["d"+pad(n*3),"u"+(n%10+1)]]);
const destination = new Map();
let phase, cursor, approved;
function resetJob() {
  destination.clear();
  phase = "preview";
  cursor = 0;
  approved = null;
}
function migrateTo(end) {
  for (;cursor<end;cursor++) {
    const row = rows[cursor];
    const current = destination.get(row.id);
    // Only the original preview may authorize updates on the second run.
    if (approved && (!current || current.segment !== approved.get(row.id))) continue;
    destination.set(row.id, {...row,refs:[...row.refs]});
  }
}
function summary() {
  const groups = new Map();
  let links = 0, matched = 0;
  for (const row of rows) {
    if (!groups.has(row.kind)) groups.set(row.kind,{total:0,saved:0,matched:0});
    const group = groups.get(row.kind);
    group.total++;
    const target = destination.get(row.id);
    if (!target) continue;
    group.saved++;
    const linked = row.refs.every((id,i)=>target.refs[i]===id && destination.has(id));
    if (linked) links += row.refs.length;
    if (linked && target.segment === row.segment) {group.matched++;matched++;}
  }
  return {groups,links,matched};
}
function renderJob() {
  const {groups,links,matched} = summary();
  const finished = phase === "clean" || phase === "conflict";
  const issue = phase === "conflict";
  const second = issue || phase === "changed";
  set("status",t(phase));
  byId("status").dataset.alert = issue || phase === "paused" || second ? "yes":"no";
  set("job",second?"AUR / 02":"AUR / 01");
  set("question",t(phase+"Title"));
  set("reason",t(phase+"Text"));
  set("primary",t(phase+"Action"));
  set("tip",t(phase+"Tip"));
  set("counter",cursor+" / "+rows.length);
  byId("progress").value = cursor;
  set("segment",destination.get("d001")?.segment || "—");
  byId("segment").dataset.alert = second?"yes":"no";
  set("ratio",Math.round(cursor/rows.length*100)+"%");
  const body = byId("counts");
  body.replaceChildren();
  for (const [kind,g] of groups) {
    const row = body.insertRow();
    const label = document.createElement("th");
    label.scope="row"; label.textContent=t(kind);
    row.append(label);
    row.insertCell().textContent=g.total;
    row.insertCell().textContent=g.saved;
    const verified = row.insertCell();
    verified.textContent=finished?g.matched:"—";
    if (finished && g.matched!==g.total) verified.dataset.alert="yes";
  }
  set("received",destination.size);
  set("verified",finished?matched:"—");
  set("deals",finished?groups.get("deals").matched+" / 300":"—");
  set("links",finished?links.toLocaleString(language?"en-US":"ru-RU"):"—");
  set("mismatch",finished?rows.length-matched:"—");
  document.querySelector('[data-i="mismatch"]').textContent=t(issue?"oneMismatch":"mismatch");
  for (const id of ["verified","mismatch"]) byId(id).dataset.alert=issue?"yes":"no";
}
byId("primary").addEventListener("click",()=>{
  switch (phase) {
    case "preview": migrateTo(494); phase="paused"; break;
    case "paused": migrateTo(rows.length); phase="clean"; break;
    case "clean":
      approved = new Map([...destination].map(([key,row])=>[key,row.segment]));
      destination.get("d001").segment = "VIP";
      cursor=0; phase="changed"; break;
    case "changed": migrateTo(rows.length); phase="conflict"; break;
    case "conflict": resetJob(); break;
  }
  renderJob();
});
const inbox = Array.from({length:50},(_,i)=>"L-"+String(i+1).padStart(4,"0"));
let crm, mode, choice;
const missing = () => inbox.filter(id=>!crm.has(id));
function resetInbox() {
  crm = new Set(inbox.filter((_,i)=>![4,11,29,38,47].includes(i+1)));
  mode = "initial";
  choice = "";
}
function renderInbox() {
  const ids = missing();
  const options = byId("lead");
  const pending = mode === "confirm";
  byId("choice").hidden = mode!=="missing";
  byId("undo").hidden = !pending;
  options.replaceChildren(...ids.map(id=>new Option(id,id)));
  if (!ids.includes(choice)) choice = ids[0] || "";
  options.value = choice;
  const info = mode==="missing"? t("missing")+ids.join(", "):
    pending ? t("question")+choice : t(mode);
  set("summary", info);
  set("recover",t({initial:"audit",missing:"recover",confirm:"confirm",complete:"restart"}[mode]));
}
byId("lead").addEventListener("change",e=>choice=e.target.value);
byId("recover").addEventListener("click",()=>{
  if (mode==="initial") mode="missing";
  else if (mode==="missing") mode="confirm";
  else if (mode==="confirm") {
    if (missing().includes(choice)) crm.add(choice);
    mode = missing().length?"missing":"complete";
  } else resetInbox();
  renderInbox();
});
byId("undo").addEventListener("click",()=>{mode="missing"; renderInbox(); byId("recover").focus();});
function render() {
  document.documentElement.lang = language ? "en":"ru";
  document.querySelectorAll("[data-i]").forEach(node=>node.textContent=t(node.dataset.i));
  set("lang",language?"RU":"EN");
  byId("lang").lang=language?"ru":"en";
  renderJob();
  renderInbox();
}
byId("reset").addEventListener("click",()=>{resetJob();resetInbox();render();});
byId("lang").addEventListener("click",()=>{language=1-language;render();});
resetJob();resetInbox();render();
