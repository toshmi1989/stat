// The forecast by decades (the first ten days of a month, the second, the rest): the figures, the forecast of the next ones and how to read them.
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

function decTiles(rows) {
  const next = rows.find(r => r.forecast), acts = rows.filter(r => !r.forecast), lastFull = [...acts].reverse().find(r => r.complete) || acts[acts.length - 1];
  if (!next) return "";
  const perDay = (r, k) => r[k] == null ? null : r[k] / Math.max(r.forecast ? r.len : r.days, 1);
  const tile = (icon, title, key) => {
    const v = next[key], lo = next[key + "_low"], hi = next[key + "_high"], p = decPct(perDay(next, key), perDay(lastFull, key));
    return `<div class="dc-tile"><div class="dc-ic">${icon}</div><div class="dc-t">${title}</div>
      <div class="dc-v">${v == null ? "—" : num(v)}</div><div class="dc-s">${esc(decLabel(next))} · ${T("прогноз")}${lo != null ? ` · ${num(lo)}–${num(hi)}` : ""}</div>
      <div class="dc-c">${decArrow(p)} <span class="muted sm">${T("к последней полной декаде, в среднем за день")}</span></div>${decSpark(rows, key)}</div>`;
  };
  const o = next.occupancy, dp = o != null && lastFull && lastFull.occupancy != null ? Math.round((o - lastFull.occupancy) * 10) / 10 : null;
  return `<div class="dc-tiles">${tile("🩺", T("Обращения: грипп и ОРВИ"), "visits_flu")}${tile("🏥", T("Госпитализации: грипп и ОРВИ"), "visits_flu_inp")}
    <div class="dc-tile"><div class="dc-ic">🛏</div><div class="dc-t">${T("Загрузка коек")}</div>
      <div class="dc-ringrow">${decRing(o, true)}<div><div class="dc-s">${esc(decLabel(next))} · ${T("прогноз")}${next.occupancy_low != null ? ` · ${num(next.occupancy_low)}–${num(next.occupancy_high)}%` : ""}</div>
      <div class="dc-c">${dp != null ? `<span class="dc-d ${dp > 3 ? "up" : dp < -3 ? "down" : "flat"}">${dp > 0 ? "▲ +" : dp < 0 ? "▼ " : "● "}${num(dp)} ${T("п.п.")}</span>` : ""}</div>
      <div class="muted sm">${next.beds_occupied != null ? T("занято ≈ {a} из {b} коек для гриппа и ОРВИ", { a: num(next.beds_occupied), b: num(next.beds_flu) }) : ""}</div></div></div></div></div>`;
}

function decMonthCards(first) {                            // the first decade of every month: the facts, then the forecast
  if (!first.length) return "";
  return `<div class="dc-months">${first.map((r, i) => {
    const prev = first[i - 1], st = decState(r.occupancy), chg = prev ? decPct(r.visits_flu, prev.visits_flu) : null;
    const line = (l, v, cls) => v == null ? "" : `<div class="dc-ml"><span>${l}</span><b class="${cls || ""}">${num(v)}</b></div>`;
    return `<div class="dc-m ${r.forecast ? "fc" : r.complete ? "" : "part"}"><div class="dc-mh"><b>${esc(decMonthTitle(r))}</b><span class="dc-badge ${r.forecast ? "fc" : r.complete ? "fact" : "part"}">${r.forecast ? T("прогноз") : r.complete ? T("факт") : T("идёт")}</span></div>
      <div class="muted sm">${T("1-я декада")} · ${esc(decDays(r))}</div>
      <div class="dc-mv"><span>${T("Обращения")}</span><b>${num(r.visits_flu)}</b>${decArrow(chg)}</div>
      ${line(T("Госпитализации"), r.visits_flu_inp)}${line(T("Коек для гриппа и ОРВИ"), r.beds_flu)}
      <div class="dc-mo">${decRing(r.occupancy)}<div><div class="muted sm">${T("Загрузка")}</div><span class="pill ${st === "none" ? "" : st}">${st === "none" ? "—" : STATE[st]}</span></div></div></div>`;
  }).join('<div class="dc-arrow">›</div>')}</div>`;
}

function decChart(rows, key) {
  const th = (typeof ME !== "undefined" && ME.thresholds) || { elevated: 70, critical: 85 }, W = 900, H = 290, ml = 46, mr = 12, mt = 16, mb = 46;
  const vals = rows.flatMap(r => [r[key], r[key + "_high"]]).filter(v => v != null), isOcc = key === "occupancy";
  const max = isOcc ? Math.max(100, niceMax(Math.max(0, ...vals))) : niceMax(Math.max(1, ...vals)), n = rows.length, gw = (W - ml - mr) / Math.max(n, 1), bw = Math.min(46, gw * .66);
  const Y = v => mt + (H - mt - mb) * (1 - v / max);
  let s = `<svg viewBox="0 0 ${W} ${H}" class="chart dc-svg" role="img"><defs><pattern id="dchatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="var(--warn)" opacity=".28"/><rect width="3" height="7" fill="var(--warn)" opacity=".85"/></pattern></defs>`;
  for (let i = 0; i <= 4; i++) { const v = max * i / 4; s += `<line x1="${ml}" x2="${W - mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${ml - 6}" y="${Y(v) + 4}" text-anchor="end" class="ax">${esc(num(Math.round(v)))}${isOcc ? "%" : ""}</text>`; }
  if (isOcc) for (const [v, c] of [[th.elevated, "var(--warn)"], [th.critical, "var(--bad)"]]) s += `<line x1="${ml}" x2="${W - mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${c}" stroke-dasharray="5 4" opacity=".8"/><text x="${ml + 4}" y="${Y(v) - 3}" class="ax" fill="${c}">${v}%</text>`;
  rows.forEach((r, i) => {
    const v = r[key], x = ml + gw * i + (gw - bw) / 2, cx = x + bw / 2, first = r.dec === 1;
    if (v != null) {
      const y = Y(Math.min(v, max)), col = isOcc ? ({ normal: "var(--ok)", elevated: "var(--warn)", critical: "var(--bad)", none: "var(--pri)" })[decState(v)] : "var(--pri)";
      s += `<g class="bar3" style="--d:${i * 30}ms"><title>${esc(decMonthTitle(r))}, ${esc(decDays(r))}: ${esc(num(v))}${isOcc ? "%" : ""}${r.forecast ? " · " + esc(T("прогноз")) : ""}${r[key + "_low"] != null ? ` (${esc(num(r[key + "_low"]))}–${esc(num(r[key + "_high"]))})` : ""}</title>
        <rect x="${x}" y="${y}" width="${bw}" height="${H - mb - y}" rx="5" fill="${r.forecast ? "url(#dchatch)" : col}" ${r.forecast ? `stroke="var(--warn)" stroke-dasharray="4 3"` : ""} ${!r.forecast && !r.complete ? 'opacity=".55"' : ""}/></g>`;
      if (r[key + "_low"] != null) s += `<g stroke="var(--ink)" opacity=".6"><line x1="${cx}" x2="${cx}" y1="${Y(r[key + "_low"])}" y2="${Y(Math.min(r[key + "_high"], max))}"/><line x1="${cx - 5}" x2="${cx + 5}" y1="${Y(r[key + "_low"])}" y2="${Y(r[key + "_low"])}"/><line x1="${cx - 5}" x2="${cx + 5}" y1="${Y(Math.min(r[key + "_high"], max))}" y2="${Y(Math.min(r[key + "_high"], max))}"/></g>`;
      s += `<text x="${cx}" y="${y - (r[key + "_high"] != null ? Y(r[key]) - Y(Math.min(r[key + "_high"], max)) + 5 : 5)}" text-anchor="middle" class="bv">${esc(num(Math.round(v)))}${isOcc ? "%" : ""}</text>`;
    }
    s += `<text x="${cx}" y="${H - 26}" text-anchor="middle" class="ax ${first ? "first" : ""}">${esc(decDays(r))}</text><text x="${cx}" y="${H - 13}" text-anchor="middle" class="ax ${first ? "first" : ""}">${esc(decMon(r).slice(0, 3))}${first ? " ★" : ""}</text>`;
  });
  return s + `</svg><div class="legend"><span><i style="background:var(--pri)"></i>${T("факт")}</span><span><i class="hatch"></i>${T("прогноз")}</span><span class="muted">┬ ${T("интервал 90%")}</span><span class="muted">★ ${T("1-я декада месяца")}</span></div>`;
}

function decTable(rows) {
  const cell = (r, k) => r[k] == null ? "—" : num(r[k]) + (r[k + "_low"] != null ? `<div class="muted sm">${num(r[k + "_low"])}–${num(r[k + "_high"])}</div>` : "");
  return `<div class="scroll-x"><table class="dc-tab"><tr><th>${T("Декада")}</th><th>${T("Статус")}</th><th class="n">${T("Обращения")}</th><th class="n">${T("Госпитализации")}</th><th class="n">${T("Коек для гриппа и ОРВИ")}</th><th class="n">${T("Занято")}</th><th class="n">${T("Загрузка")}</th><th class="n">${T("Охват, %")}</th></tr>
    ${rows.map(r => { const st = decState(r.occupancy); return `<tr class="${r.forecast ? "fc" : ""} ${r.dec === 1 ? "first" : ""}"><td><b>${esc(decMonthTitle(r))}</b><div class="muted sm">${r.dec === 1 ? "★ " : ""}${esc(decDays(r))}</div></td>
      <td><span class="dc-badge ${r.forecast ? "fc" : r.complete ? "fact" : "part"}">${r.forecast ? T("прогноз") : r.complete ? T("факт") : T("идёт")}</span></td>
      <td class="n">${cell(r, "visits_flu")}</td><td class="n">${cell(r, "visits_flu_inp")}</td><td class="n">${num(r.beds_flu)}</td><td class="n">${num(r.beds_occupied)}</td>
      <td class="n">${r.occupancy == null ? "—" : `<span class="pill ${st === "none" ? "" : st}">${num(r.occupancy)}%</span>`}${r.occupancy_low != null ? `<div class="muted sm">${num(r.occupancy_low)}–${num(r.occupancy_high)}%</div>` : ""}</td>
      <td class="n">${r.coverage == null ? "—" : num(r.coverage)}</td></tr>`; }).join("")}</table></div>`;
}

function decadesCard(fc, xlsxHref) {
  const head = `<div class="dc-hero"><div><h2>🔮 ${T("Прогноз по декадам")}</h2><p class="muted sm" style="margin:2px 0 0">${T("Декада — 10 дней месяца: 1–10, 11–20 и 21–конец. Звёздочка ★ — первая декада месяца.")}</p></div>
    <div class="dc-side">${fc.ok ? `<div class="dc-rel ${fc.reliability}" title="${esc(T("Надёжность зависит от числа декад с данными и от того, насколько ровно идёт тренд"))}"><span>${T("Надёжность прогноза")}</span><b>${decRelText(fc.reliability)}</b><i><u></u><u></u><u></u></i></div>` : ""}
    <a class="btn" href="${xlsxHref}">📊 ${T("Скачать в Excel")}</a></div></div>`;
  if (!fc.rows.length) return `<div class="dc">${head}<p class="muted">${T("Пока нет данных: прогноз по декадам появится, когда накопятся отчёты хотя бы за несколько недель.")}</p></div>`;
  const acts = fc.rows.filter(r => !r.forecast);
  const body = fc.ok ? `${decTiles(fc.rows)}<h3 class="dc-h">${T("1-я декада каждого месяца: факт и прогноз")}</h3>${decMonthCards(fc.first)}
      <div class="row dc-sw"><h3 class="dc-h" style="margin:0">${T("Все декады")}</h3><div class="seg" id="dc-k"><button data-k="visits_flu" class="on">${T("Обращения")}</button><button data-k="visits_flu_inp">${T("Госпитализации")}</button><button data-k="occupancy">${T("Загрузка, %")}</button></div></div>
      <div id="dc-chart">${decChart(fc.rows, "visits_flu")}</div>`
    : `<div class="infobox note"><b>${T("Прогноз пока не строится")}.</b> ${T("Нужно хотя бы 3 декады с данными (не меньше 3 дней в каждой) по каждому показателю.")}
      <ul class="dc-need">${[["visits_flu", T("Обращения")], ["visits_flu_inp", T("Госпитализации")], ["occupancy", T("Загрузка")]].map(([k, l]) => { const n = (fc.fits && fc.fits[k] ? fc.fits[k].n : 0); return `<li><span class="dc-badge ${n >= 3 ? "fact" : "part"}">${n >= 3 ? "✓" : n + " / 3"}</span> ${l}</li>`; }).join("")}</ul>
      <span class="muted sm">${T("Показатели новой анкеты (госпитализации, загрузка) копят историю с момента её введения; прогноз появится сам, когда накопится достаточно декад.")}</span></div>`;
  return `<div class="dc">${head}${body}<h3 class="dc-h">${T("Таблица по декадам")}</h3>${decTable(fc.rows)}
    <div class="infobox note dc-note"><b>${T("Как читать")}.</b> ${T("Обращения и госпитализации — суммы по дням декады по сданным отчётам; койки — на последний день декады; загрузка — среднее по дням.")} ${T("Прогноз — прямая линия по средним суткам прошлых декад (до 9 последних), приведённым к одинаковой доле сдавших учреждений и возвращённым к сегодняшнему охвату ({c}%). Число коек в прогнозе не меняется.", { c: num(fc.coverage_now) })}
    ${T("Это инструмент планирования, а не эпидемиологический вывод. Данных декад: {n}.", { n: acts.length })}</div></div>`;
}
function decadesWire(root, fc) {
  const box = root.querySelector("#dc-chart"); if (!box) return;
  root.querySelectorAll("#dc-k button").forEach(b => b.onclick = () => { root.querySelectorAll("#dc-k button").forEach(x => x.classList.toggle("on", x === b)); box.innerHTML = decChart(fc.rows, b.dataset.k); });
}
