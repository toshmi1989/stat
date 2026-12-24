// The forecast by decades (1–10, 11–20, 21–end of a month): the figures, the forecast of the next ones and how to read them.
// decadesCard(fc) -> html; decadesWire(root, fc) binds the switch of the chart. fc is the answer of /api/forecast/decades.
const DEC_MONTH = { ru: ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"],
  uz: ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"] };
const DEC_MONTH_NOM = { ru: ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"],
  uz: ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"] };
const decMon = r => (DEC_MONTH[LANG] || DEC_MONTH.ru)[r.month - 1];
const decDays = r => `${+r.start.slice(8)}–${+r.end.slice(8)}`;
const decLabel = r => `${decDays(r)} ${decMon(r).slice(0, 3)}`;
const decMonthTitle = r => `${(DEC_MONTH_NOM[LANG] || DEC_MONTH_NOM.ru)[r.month - 1]} ${r.year}`;
const decState = o => { const th = (typeof ME !== "undefined" && ME.thresholds) || { elevated: 70, critical: 85 }; return o == null ? "none" : o >= th.critical ? "critical" : o >= th.elevated ? "elevated" : "normal"; };
const decPct = (a, b) => (a == null || !b) ? null : Math.round(1000 * (a - b) / b) / 10;
const decArrow = p => p == null ? "" : `<span class="dc-d ${p > 5 ? "up" : p < -5 ? "down" : "flat"}">${p > 0 ? "▲ +" : p < 0 ? "▼ " : "● "}${num(p)}%</span>`;
const decRelText = l => ({ low: T("низкая"), medium: T("средняя"), high: T("высокая") }[l] || l);

function decSpark(rows, key, upto) {                       // the little bars of a tile: the last decades with a figure, the forecast ones are lighter
  const list = rows.filter(r => r[key] != null).slice(-(upto || 9)), max = Math.max(1, ...list.map(r => r[key]));
  return `<div class="dc-spark">${list.map(r => `<i class="${r.forecast ? "fc" : ""}" style="height:${Math.max(6, Math.round(100 * r[key] / max))}%" title="${esc(decLabel(r))}: ${esc(num(r[key]))}${r.forecast ? " · " + esc(T("прогноз")) : ""}"></i>`).join("")}</div>`;
}
function decRing(o, big) {
  const st = decState(o), col = { normal: "var(--ok)", elevated: "var(--warn)", critical: "var(--bad)", none: "var(--line)" }[st];
  return `<div class="dc-ring ${big ? "big" : ""}" style="--p:${o == null ? 0 : Math.min(o, 100)}%;--c:${col}"><b>${o == null ? "—" : num(Math.round(o)) + "%"}</b></div>`;
}

// the second figure of the decades: the admitted of the questionnaire the last days were collected by (the children, or everybody with flu)
const decAdm = rows => rows.some(r => r.basis === "ch") ? "som_new" : "visits_flu_inp", decKids = rows => decAdm(rows) === "som_new";
const decBeds = rows => decKids(rows) ? T("Соматических коек") : T("Коек для гриппа и ОРВИ"), decIn = rows => decKids(rows) ? T("Поступили дети") : T("Госпитализации");
const decNoData = () => `<div class="dc-nd">${T("Не хватает данных")}</div>`;
function decTiles(rows, fits) {
  const next = rows.find(r => r.forecast), acts = rows.filter(r => !r.forecast), lastFull = [...acts].reverse().find(r => r.complete) || acts[acts.length - 1];
  if (!next) return "";
  const has = k => fits && fits[k] && fits[k].ok;
  const perDay = (r, k) => r[k] == null ? null : r[k] / Math.max(r.forecast ? r.len : r.days, 1);
  const tile = (icon, title, key) => {
    if (!has(key) || next[key] == null) return `<div class="dc-tile"><div class="dc-ic">${icon}</div><div class="dc-t">${title}</div>${decNoData()}</div>`;
    const v = next[key], lo = next[key + "_low"], hi = next[key + "_high"], p = lastFull ? decPct(perDay(next, key), perDay(lastFull, key)) : null;
    return `<div class="dc-tile"><div class="dc-ic">${icon}</div><div class="dc-t">${title}</div>
      <div class="dc-v">${num(v)}</div><div class="dc-s">${esc(decLabel(next))} · ${T("прогноз")}${lo != null ? ` · ${num(lo)}–${num(hi)}` : ""}</div>
      <div class="dc-c">${decArrow(p)} <span class="muted sm">${T("к последней полной декаде, в среднем за день")}</span></div>${decSpark(rows, key)}</div>`;
  };
  const o = next.occupancy, dp = o != null && lastFull && lastFull.occupancy != null ? Math.round((o - lastFull.occupancy) * 10) / 10 : null;
  const occ = !has("occupancy") || o == null ? `<div class="dc-tile"><div class="dc-ic">🛏</div><div class="dc-t">${T("Загрузка коек")}</div>${decNoData()}</div>`
    : `<div class="dc-tile"><div class="dc-ic">🛏</div><div class="dc-t">${T("Загрузка коек")}</div>
      <div class="dc-ringrow">${decRing(o, true)}<div><div class="dc-s">${esc(decLabel(next))} · ${T("прогноз")}${next.occupancy_low != null ? ` · ${num(next.occupancy_low)}–${num(next.occupancy_high)}%` : ""}</div>
      <div class="dc-c">${dp != null ? `<span class="dc-d ${dp > 3 ? "up" : dp < -3 ? "down" : "flat"}">${dp > 0 ? "▲ +" : dp < 0 ? "▼ " : "● "}${num(dp)} ${T("п.п.")}</span>` : ""}</div>
      <div class="muted sm">${next.beds_occupied != null ? (decKids(rows) ? T("занято ≈ {a} из {b} соматических коек", { a: num(next.beds_occupied), b: num(next.beds_flu) }) : T("занято ≈ {a} из {b} коек для гриппа и ОРВИ", { a: num(next.beds_occupied), b: num(next.beds_flu) })) : ""}</div></div></div></div>`;
  return `<div class="dc-tiles">${tile("🩺", T("Обращения: грипп и ОРВИ"), "visits_flu")}${tile("🏥", decKids(rows) ? T("Поступили дети (соматика)") : T("Госпитализации: грипп и ОРВИ"), decAdm(rows))}${occ}</div>`;
}

function decMonthCards(rows) {                             // the last decades with facts and the next ones: the facts, then the forecast
  const acts = rows.filter(r => !r.forecast).slice(-2), fcs = rows.filter(r => r.forecast).slice(0, 4), list = acts.concat(fcs);
  if (!list.length) return "";
  return `<div class="dc-months">${list.map((r, i) => {
    const prev = list[i - 1], st = decState(r.occupancy), chg = prev && prev.visits_flu != null && r.visits_flu != null ? decPct(r.visits_flu / Math.max(r.forecast ? r.len : r.days, 1), prev.visits_flu / Math.max(prev.forecast ? prev.len : prev.days, 1)) : null;
    const line = (l, v, cls) => v == null ? "" : `<div class="dc-ml"><span>${l}</span><b class="${cls || ""}">${num(v)}</b></div>`;
    return `<div class="dc-m ${r.forecast ? "fc" : r.complete ? "" : "part"}"><div class="dc-mh"><b>${esc(decLabel(r))}</b><span class="dc-badge ${r.forecast ? "fc" : r.complete ? "fact" : "part"}">${r.forecast ? T("прогноз") : r.complete ? T("факт") : T("идёт")}</span></div>
      <div class="muted sm">${esc(decMonthTitle(r))}${r.partial ? ` · ${T("факт за {a} из {b} дн., остальное — прогноз", { a: r.days, b: r.len })}` : ""}</div>
      <div class="dc-mv"><span>${T("Обращения")}</span><b>${r.visits_flu == null ? "—" : num(r.visits_flu)}</b>${decArrow(chg)}</div>
      ${line(decIn(rows), r[decAdm(rows)])}${line(decBeds(rows), r.beds_flu)}
      <div class="dc-mo">${decRing(r.occupancy)}<div><div class="muted sm">${T("Загрузка")}</div><span class="pill ${st === "none" ? "" : st}">${st === "none" ? "—" : STATE[st]}</span></div></div></div>`;
  }).join('<div class="dc-arrow">›</div>')}</div>`;
}

function decChart(rows, key, fits) {
  const th = (typeof ME !== "undefined" && ME.thresholds) || { elevated: 70, critical: 85 }, W = 900, H = 290, ml = 46, mr = 12, mt = 16, mb = 46;
  const vals = rows.flatMap(r => [r[key], r[key + "_high"]]).filter(v => v != null), isOcc = key === "occupancy";
  const max = isOcc ? Math.max(100, niceMax(Math.max(0, ...vals))) : niceMax(Math.max(1, ...vals)), n = rows.length, gw = (W - ml - mr) / Math.max(n, 1), bw = Math.min(46, gw * .66);
  const Y = v => mt + (H - mt - mb) * (1 - v / max);
  let s = `<svg viewBox="0 0 ${W} ${H}" class="chart dc-svg" role="img"><defs><pattern id="dchatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="var(--warn)" opacity=".28"/><rect width="3" height="7" fill="var(--warn)" opacity=".85"/></pattern></defs>`;
  for (let i = 0; i <= 4; i++) { const v = max * i / 4; s += `<line x1="${ml}" x2="${W - mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${ml - 6}" y="${Y(v) + 4}" text-anchor="end" class="ax">${esc(num(Math.round(v)))}${isOcc ? "%" : ""}</text>`; }
  if (isOcc) for (const [v, c] of [[th.elevated, "var(--warn)"], [th.critical, "var(--bad)"]]) s += `<line x1="${ml}" x2="${W - mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${c}" stroke-dasharray="5 4" opacity=".8"/><text x="${ml + 4}" y="${Y(v) - 3}" class="ax" fill="${c}">${v}%</text>`;
  rows.forEach((r, i) => {
    const v = r[key], x = ml + gw * i + (gw - bw) / 2, cx = x + bw / 2;
    if (v != null) {
      const y = Y(Math.min(v, max)), col = isOcc ? ({ normal: "var(--ok)", elevated: "var(--warn)", critical: "var(--bad)", none: "var(--pri)" })[decState(v)] : "var(--pri)";
      s += `<g class="bar3" style="--d:${i * 30}ms"><title>${esc(decMonthTitle(r))}, ${esc(decDays(r))}: ${esc(num(v))}${isOcc ? "%" : ""}${r.forecast ? " · " + esc(T("прогноз")) : ""}${r[key + "_low"] != null ? ` (${esc(num(r[key + "_low"]))}–${esc(num(r[key + "_high"]))})` : ""}</title>
        <rect x="${x}" y="${y}" width="${bw}" height="${H - mb - y}" rx="5" fill="${r.forecast ? "url(#dchatch)" : col}" ${r.forecast ? `stroke="var(--warn)" stroke-dasharray="4 3"` : ""} ${!r.forecast && !r.complete ? 'opacity=".55"' : ""}/></g>`;
      if (r[key + "_low"] != null) s += `<g stroke="var(--ink)" opacity=".6"><line x1="${cx}" x2="${cx}" y1="${Y(r[key + "_low"])}" y2="${Y(Math.min(r[key + "_high"], max))}"/><line x1="${cx - 5}" x2="${cx + 5}" y1="${Y(r[key + "_low"])}" y2="${Y(r[key + "_low"])}"/><line x1="${cx - 5}" x2="${cx + 5}" y1="${Y(Math.min(r[key + "_high"], max))}" y2="${Y(Math.min(r[key + "_high"], max))}"/></g>`;
      s += `<text x="${cx}" y="${y - (r[key + "_high"] != null ? Y(r[key]) - Y(Math.min(r[key + "_high"], max)) + 5 : 5)}" text-anchor="middle" class="bv">${esc(num(Math.round(v)))}${isOcc ? "%" : ""}</text>`;
    }
    s += `<text x="${cx}" y="${H - 26}" text-anchor="middle" class="ax">${esc(decDays(r))}</text><text x="${cx}" y="${H - 13}" text-anchor="middle" class="ax">${esc(decMon(r).slice(0, 3))}</text>`;
  });
  return s + `</svg><div class="legend"><span><i style="background:var(--pri)"></i>${T("факт")}</span><span><i class="hatch"></i>${T("прогноз")}</span><span class="muted">┬ ${T("интервал 90%")}</span></div>${fits && fits[key] && !fits[key].ok ? `<div class="dc-nd">${T("Не хватает данных для прогноза этого показателя")}</div>` : ""}`;
}

function decTable(rows) {
  const cell = (r, k) => r[k] == null ? "—" : num(r[k]) + (r[k + "_low"] != null ? `<div class="muted sm">${num(r[k + "_low"])}–${num(r[k + "_high"])}</div>` : "");
  return `<div class="scroll-x"><table class="dc-tab"><tr><th>${T("Декада")}</th><th>${T("Статус")}</th><th class="n">${T("Обращения")}</th><th class="n">${decIn(rows)}</th><th class="n">${decBeds(rows)}</th><th class="n">${T("Занято")}</th><th class="n">${T("Загрузка")}</th><th class="n">${T("Охват, %")}</th></tr>
    ${rows.map(r => { const st = decState(r.occupancy); return `<tr class="${r.forecast ? "fc" : ""}"><td><b>${esc(decMonthTitle(r))}</b><div class="muted sm">${esc(decDays(r))}</div></td>
      <td><span class="dc-badge ${r.forecast ? "fc" : r.complete ? "fact" : "part"}">${r.forecast ? T("прогноз") : r.complete ? T("факт") : T("идёт")}</span></td>
      <td class="n">${cell(r, "visits_flu")}</td><td class="n">${cell(r, decAdm(rows))}</td><td class="n">${num(r.beds_flu)}</td><td class="n">${num(r.beds_occupied)}</td>
      <td class="n">${r.occupancy == null ? "—" : `<span class="pill ${st === "none" ? "" : st}">${num(r.occupancy)}%</span>`}${r.occupancy_low != null ? `<div class="muted sm">${num(r.occupancy_low)}–${num(r.occupancy_high)}%</div>` : ""}</td>
      <td class="n">${r.coverage == null ? "—" : num(r.coverage)}</td></tr>`; }).join("")}</table></div>`;
}

// the decades before the questionnaire was changed keep their visits, but not their load: it was counted from other beds and other patients
const decClean = rows => decKids(rows) ? rows.map(r => r.basis === "flu" ? { ...r, occupancy: null, beds_flu: null, beds_occupied: null } : r) : rows;
function decadesCard(fc, xlsxHref) {
  fc.rows = decClean(fc.rows || []);
  const head = `<div class="dc-hero"><div><h2>🔮 ${T("Прогноз по декадам")}</h2><p class="muted sm" style="margin:2px 0 0">${T("Декада — 10 дней месяца: 1–10, 11–20 и 21–конец.")}</p></div>
    <div class="dc-side">${fc.ok ? `<div class="dc-rel ${fc.reliability}" title="${esc(T("Надёжность зависит от числа дней с данными и от того, насколько ровно идёт тренд"))}"><span>${T("Надёжность прогноза")}</span><b>${decRelText(fc.reliability)}</b><i><u></u><u></u><u></u></i></div>` : ""}
    <a class="btn" href="${xlsxHref}">📊 ${T("Скачать в Excel")}</a></div></div>`;
  if (!fc.ok) return `<div class="dc">${head}<div class="dc-empty"><div class="dc-ic">🔮</div><b>${T("Не хватает данных для прогноза")}</b></div></div>`;
  const acts = fc.rows.filter(r => !r.forecast), chartRows = acts.slice(-9).concat(fc.rows.filter(r => r.forecast));
  const body = `${decTiles(fc.rows, fc.fits)}<h3 class="dc-h">${T("Декады: факт и прогноз")}</h3>${decMonthCards(fc.rows)}
      <div class="row dc-sw"><h3 class="dc-h" style="margin:0">${T("Все декады")}</h3><div class="seg" id="dc-k"><button data-k="visits_flu" class="on">${T("Обращения")}</button><button data-k="${decAdm(fc.rows)}">${decIn(fc.rows)}</button><button data-k="occupancy">${T("Загрузка, %")}</button></div></div>
      <div id="dc-chart">${decChart(chartRows, "visits_flu", fc.fits)}</div>`;
  return `<div class="dc">${head}${body}<h3 class="dc-h">${T("Таблица по декадам")}</h3>${decTable(fc.rows)}
    <div class="infobox note dc-note"><b>${T("Как читать")}.</b> ${T("Обращения и госпитализации — суммы по дням декады по сданным отчётам; койки — на последний день декады; загрузка — среднее по дням.")} ${T("Прогноз — прямая линия по последним 14 дням, приведённым к одинаковой доле сдавших учреждений и возвращённым к сегодняшнему охвату ({c}%), продолженная на дни следующих декад. Декада, которая идёт сейчас, — это факт за прошедшие дни плюс прогноз остальных. Число коек в прогнозе не меняется. Показатель, по которому меньше 5 дней данных, не прогнозируется.", { c: num(fc.coverage_now) })}
    ${decKids(fc.rows) && fc.rows.some(r => r.basis === "flu") ? T("Загрузка прежних декад не показана: по старой анкете она считалась от других коек и других больных.") + " " : ""}${T("Это инструмент планирования, а не эпидемиологический вывод.")}</div></div>`;
}
function decadesWire(root, fc) {
  const box = root.querySelector("#dc-chart"); if (!box) return;
  root.querySelectorAll("#dc-k button").forEach(b => b.onclick = () => { root.querySelectorAll("#dc-k button").forEach(x => x.classList.toggle("on", x === b)); box.innerHTML = decChart(fc.rows.filter(r => !r.forecast).slice(-9).concat(fc.rows.filter(r => r.forecast)), b.dataset.k, fc.fits); });
}
