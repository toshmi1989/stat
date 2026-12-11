// Infographics and effects without libraries. Everything animated respects "reduced motion".
const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;
let _uid = 0; const uid = p => p + (++_uid);

// numbers that count up
function countUp(root = document) {
  root.querySelectorAll("[data-count]").forEach(el => {
    const to = parseFloat(el.dataset.count), dec = +(el.dataset.dec || 0), suf = el.dataset.suf || "";
    const fmt = v => v.toLocaleString(LOCALE, { minimumFractionDigits: dec, maximumFractionDigits: dec }) + suf;
    if (RM || !isFinite(to)) { el.textContent = fmt(to); return; }
    const t0 = performance.now(), dur = 900;
    const step = now => { const k = Math.min((now - t0) / dur, 1), e = 1 - Math.pow(1 - k, 3); el.textContent = fmt(to * e); if (k < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  });
}
// 3D tilt with a moving glare
function tilt(root = document) {
  if (RM || matchMedia("(hover: none)").matches) return;
  root.querySelectorAll(".tilt").forEach(el => {
    el.onmousemove = e => { const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
      el.style.setProperty("--ry", ((x - .5) * 14).toFixed(1) + "deg"); el.style.setProperty("--rx", ((.5 - y) * 14).toFixed(1) + "deg");
      el.style.setProperty("--mx", (x * 100).toFixed(0) + "%"); el.style.setProperty("--my", (y * 100).toFixed(0) + "%"); };
    el.onmouseleave = () => { el.style.setProperty("--rx", "0deg"); el.style.setProperty("--ry", "0deg"); };
  });
}
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

// progress ring: part of whole
function ringChart(done, total, label) {
  const pct = total ? clamp(done / total * 100, 0, 100) : 0, r = 54, C = 2 * Math.PI * r, id = uid("rg");
  const col = pct >= 100 ? "var(--ok)" : pct >= 60 ? "var(--pri)" : "var(--warn)";
  return `<svg viewBox="0 0 140 140" class="viz-svg ring" role="img" aria-label="${esc(label)}"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".55"/><stop offset="1" stop-color="${col}"/></linearGradient></defs>
    <circle cx="70" cy="70" r="${r}" fill="none" stroke="var(--grey)" stroke-width="14"/>
    <circle class="ring-arc" cx="70" cy="70" r="${r}" fill="none" stroke="url(#${id})" stroke-width="14" stroke-linecap="round" transform="rotate(-90 70 70)" stroke-dasharray="${C.toFixed(1)}" style="--from:${C.toFixed(1)};--to:${(C * (1 - pct / 100)).toFixed(1)}" stroke-dashoffset="${(C * (1 - pct / 100)).toFixed(1)}"/>
    <text x="70" y="68" text-anchor="middle" class="ring-v">${Math.round(pct)}%</text><text x="70" y="88" text-anchor="middle" class="ring-s">${T("{a} из {b}", { a: done, b: total })}</text></svg>`;
}
// gauge with the threshold zones and a needle
function gaugeChart(pct, th) {
  const has = pct != null, v = has ? clamp(pct, 0, 100) : 0, R = 80, cx = 100, cy = 100;
  const pt = (p, r = R) => { const a = Math.PI * (1 - p / 100); return [cx + r * Math.cos(a), cy - r * Math.sin(a)]; };
  const arc = (a, b, col, w = 16) => { const [x1, y1] = pt(a), [x2, y2] = pt(b); return `<path d="M${x1.toFixed(1)} ${y1.toFixed(1)} A${R} ${R} 0 0 1 ${x2.toFixed(1)} ${y2.toFixed(1)}" fill="none" stroke="${col}" stroke-width="${w}" stroke-linecap="butt"/>`; };
  const state = !has ? "none" : v >= th.critical ? "critical" : v >= th.elevated ? "warning" : "normal";
  const col = { normal: "var(--ok)", warning: "var(--warn)", critical: "var(--bad)", none: "var(--mut)" }[state];
  return `<svg viewBox="0 0 200 128" class="viz-svg gauge" role="img" aria-label="${T("Загрузка коек {v}", { v: has ? Math.round(v) + '%' : T("нет данных") })}">
    <g opacity=".28">${arc(0, th.elevated, "var(--ok)")}${arc(th.elevated, th.critical, "var(--warn)")}${arc(th.critical, 100, "var(--bad)")}</g>
    ${has ? `<g class="gauge-fill" style="--pct:${v}">${arc(0, v, col, 16)}</g>` : ""}
    <g class="needle" style="--deg:${has ? (v / 100 * 180 - 90) : -90}deg"><line x1="100" y1="100" x2="100" y2="34" stroke="var(--ink)" stroke-width="3" stroke-linecap="round"/><circle cx="100" cy="100" r="7" fill="var(--ink)"/><circle cx="100" cy="100" r="3" fill="var(--card)"/></g>
    <text x="100" y="124" text-anchor="middle" class="gauge-v" fill="${col}">${has ? Math.round(v * 10) / 10 + "%" : "—"}</text>
    <text x="14" y="116" class="gauge-s">0</text><text x="186" y="116" text-anchor="end" class="gauge-s">100</text></svg>`;
}
// the note of a tile: from which figures the percentage is made (lines are separated by a line break, the first one is the heading)
function tileTip(r, th) {
  const v = r.values, o = v.occupancy, nz = x => x == null ? "—" : num(x), L = [];
  L.push(rname(r.name) + ": " + (o == null ? T("нет данных") : num(o) + "%"));
  L.push(T("Всего коек: {a}, из них для гриппа и ОРВИ: {b}", { a: nz(v.beds_total), b: nz(v.beds_flu) }));
  L.push(T("Госпитализировано за период: {a}, из них с гриппом и ОРВИ: {b}", { a: nz(v.hosp), b: nz(v.hosp_flu) }));
  if (o != null) {
    if (!v.occ_estimated) L.push(T("Занято коек для гриппа и ОРВИ: {a}", { a: nz(v.beds_occupied) }));       // an estimate is the admissions of the line above: nothing to repeat
    L.push(T("Загрузка = {a} ÷ {b} = {p}%", { a: nz(v.beds_occupied), b: nz(v.beds_flu), p: num(o) }));
    if (o > 100) L.push(T("Больше 100%: за выбранный период поступило больше больных, чем выделено коек для гриппа и ОРВИ."));
  }
  L.push(T("Учреждений сдали отчёт: {a} из {b}", { a: r.reported, b: r.facilities }));
  return L.join("\n");
}
// one floating note for every element with data-tip (hover or keyboard focus; the lines are escaped text)
(function () {
  let box = null;
  const show = el => {
    if (!box) { box = document.createElement("div"); box.className = "tipbox"; box.setAttribute("role", "tooltip"); document.body.appendChild(box); }
    const lines = el.dataset.tip.split("\n");
    box.innerHTML = `<b>${esc(lines[0])}</b>` + lines.slice(1).map(x => `<div>${esc(x)}</div>`).join("");
    box.style.display = "block";
    const a = el.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
    let x = Math.min(Math.max(8, a.left + a.width / 2 - w / 2), innerWidth - w - 8), y = a.top - h - 8;
    if (y < 8) y = a.bottom + 8;
    box.style.left = x + "px"; box.style.top = y + "px";
  };
  const hide = () => { if (box) box.style.display = "none"; };
  const at = e => e.target.closest && e.target.closest("[data-tip]");
  document.addEventListener("mouseover", e => { const el = at(e); if (el) show(el); });
  document.addEventListener("mouseout", e => { if (at(e)) hide(); });
  document.addEventListener("focusin", e => { const el = at(e); if (el) show(el); });
  document.addEventListener("focusout", hide);
  document.addEventListener("scroll", hide, true);
})();
// tiles of regions coloured by the load of beds; hover lifts a tile
function heatTiles(rows, th) {
  const short = n => LANG === "uz" ? uzShort(n) : n.replace("Республика ", "").replace("Каракалпакстан", "Каракалп.").replace(" область", "").replace("город ", "г. ");
  return `<div class="tiles">${rows.map((r, i) => {
    const o = r.values.occupancy, st = o == null ? "none" : o >= th.critical ? "critical" : o >= th.elevated ? "warning" : "normal";
    return `<button class="tile t-${st}" style="--i:${i}" data-rid="${r.id}" data-tip="${esc(tileTip(r, th))}" aria-label="${esc(rname(r.name))}: ${o == null ? T("нет данных") : o + "%"}"><span class="tn">${esc(short(r.name))}</span><span class="tv">${o == null ? "—" : Math.round(o) + "%"}</span><span class="tb"><i style="width:${o == null ? 0 : clamp(o, 0, 100)}%"></i></span></button>`;
  }).join("")}</div>`;
}
// ranking with extruded (pseudo-3D) bars
function rankBars(rows, key, unit = "") {
  const list = rows.map(r => ({ id: r.id, name: r.name, v: r.values[key] || 0 })).sort((a, b) => b.v - a.v).slice(0, 8), max = Math.max(1, ...list.map(x => x.v));
  return `<div class="rank">${list.map((x, i) => `<button class="rk" style="--i:${i}" data-rid="${x.id}"><span class="rn">${esc(LANG === "uz" ? uzShort(x.name) : x.name.replace(" область", "").replace("Республика ", ""))}</span><span class="rb"><i style="--w:${(x.v / max * 100).toFixed(1)}%"></i></span><span class="rv">${x.v.toLocaleString(LOCALE)}${unit}</span></button>`).join("")}</div>`;
}
// admitted vs discharged: a balance bar
function flowCard(h, d) {
  const hh = h || 0, dd = d || 0, tot = hh + dd || 1, diff = hh - dd;
  return `<div class="flow"><div class="fl-row"><span class="fl-i up">▲</span><div><div class="fl-l">${T("Поступили")}</div><div class="fl-v" data-count="${hh}">${hh}</div></div></div>
    <div class="fl-row"><span class="fl-i down">▼</span><div><div class="fl-l">${T("Выписаны")}</div><div class="fl-v" data-count="${dd}">${dd}</div></div></div>
    <div class="fl-bar"><i class="a" style="--w:${(hh / tot * 100).toFixed(1)}%"></i><i class="b" style="--w:${(dd / tot * 100).toFixed(1)}%"></i></div>
    <div class="fl-s ${diff > 0 ? "bad" : "ok"}">${diff > 0 ? T("Нагрузка растёт: +{n}", { n: diff }) : diff < 0 ? T("Нагрузка снижается: {n}", { n: diff }) : T("Баланс нулевой")}</div></div>`;
}

// The window of a region: how the load of its beds is made, in figures and bars (opened by a click on a tile)
async function occWindow(row, d1, d2) {
  const th = ME.thresholds, v = row.values, o = v.occupancy, est = !!v.occ_estimated, nz = x => x == null ? "—" : num(x);
  const dm = s => s.split("-").reverse().join(".");
  const st = o == null ? "none" : o >= th.critical ? "critical" : o >= th.elevated ? "elevated" : "normal";
  const flu = v.beds_flu || 0, occ = v.beds_occupied || 0, tot = v.beds_total || 0, hosp = v.hosp || 0, hf = v.hosp_flu || 0;
  const pc = (a, b) => b ? Math.round(1000 * a / b) / 10 : 0, w = x => clamp(x, 0, 100) + "%";
  const scale = Math.max(flu, occ, 1) * 1.08, adm = v.occ_adm || 0, rep = Math.max(occ - adm, 0), skipped = est ? Math.max(hf - adm, 0) : 0;
  const over = Math.max(occ - flu, 0);
  const html = (fac) => `<div class="ow">
    <div class="ow-head"><div><h2>${esc(rname(row.name))}</h2><div class="muted sm">${T("Загрузка коек")}${est ? " " + T(" (расч.)") : ""} · ${d1 === d2 ? dm(d1) : dm(d1) + " — " + dm(d2)}</div></div>
      <div class="ow-big ${st}"><b>${o == null ? "—" : num(o) + "%"}</b><span>${st === "none" ? "" : STATE[st]}</span></div></div>
    <h3>${T("Как получен процент")}</h3>
    <div class="ow-eq"><div class="ow-box"><b>${nz(occ)}</b><span>${est ? T("Госпитализировано с гриппом и ОРВИ за период") : T("Занято коек для гриппа и ОРВИ")}</span></div><i>÷</i>
      <div class="ow-box"><b>${nz(flu)}</b><span>${T("Койки для гриппа и ОРВИ")}</span></div><i>=</i><div class="ow-box res ${st}"><b>${o == null ? "—" : num(o) + "%"}</b><span>${T("Загрузка")}</span></div></div>
    <h3>${T("Койки и нагрузка")}</h3>
    <div class="ow-bars">
      <div class="ow-row"><span>${T("Койки для гриппа и ОРВИ")}</span><div class="ow-track"><i class="b-pri" style="width:${w(100 * flu / scale)}"></i><s class="ow-mark" style="left:${w(100 * flu / scale)}"></s></div><b>${nz(flu)}</b></div>
      <div class="ow-row"><span>${est ? T("Госпитализировано") : T("Занято")}</span><div class="ow-track"><i class="b-${st}" style="width:${w(100 * Math.min(occ, flu) / scale)}"></i>${over ? `<i class="b-over" style="left:${w(100 * flu / scale)};width:${w(100 * over / scale)}"></i>` : ""}<s class="ow-mark" style="left:${w(100 * flu / scale)}"></s></div><b>${nz(occ)}</b></div>
    </div>
    ${over ? `<p class="ow-warn">⚠ ${T("Выше лимита коек на {n}: за выбранный период поступило больше больных, чем выделено коек для гриппа и ОРВИ.", { n: num(over) })}</p>` : `<p class="muted sm">${T("Черта — лимит: столько коек выделено для гриппа и ОРВИ.")}</p>`}
    <h3>${T("Какую часть составляют койки и госпитализации для гриппа и ОРВИ")}</h3>
    <div class="ow-bars">
      <div class="ow-row"><span>${T("Все койки")}</span><div class="ow-track"><i class="b-grey" style="width:100%"></i><i class="b-pri" style="width:${w(pc(flu, tot))}"></i></div><b>${nz(tot)}</b></div>
      <div class="muted sm ow-cap">${T("из них для гриппа и ОРВИ: {a} ({p}%)", { a: nz(flu), p: num(pc(flu, tot)) })}</div>
      <div class="ow-row"><span>${T("Госпитализации")}</span><div class="ow-track"><i class="b-grey" style="width:100%"></i><i class="b-pri" style="width:${w(pc(hf, hosp))}"></i></div><b>${nz(hosp)}</b></div>
      <div class="muted sm ow-cap">${T("из них с гриппом и ОРВИ: {a} ({p}%)", { a: nz(hf), p: num(pc(hf, hosp)) })}</div>
    </div>
    <p class="muted sm">${T("Всего коек и все госпитализации в процент не входят: в расчёте только койки и больные с гриппом и ОРВИ.")}</p>
    ${est ? `<h3>${T("Из чего сложилась цифра «занято»")}</h3>
      <div class="ow-stack"><i class="b-pri" style="width:${w(pc(rep, occ))}"></i><i class="b-warn2" style="width:${w(pc(adm, occ))}"></i></div>
      <div class="ow-leg"><span><s class="b-pri"></s>${T("по данным учреждений: {a}", { a: nz(rep) })}</span><span><s class="b-warn2"></s>${T("посчитано по поступившим с гриппом и ОРВИ: {a} ({n} учр.)", { a: nz(adm), n: v.occ_est_n || 0 })}</span></div>
      ${skipped ? `<p class="muted sm">${T("Не вошло в расчёт: {n} поступивших — в учреждениях, которые сами сообщают занятые койки, или у которых не указаны койки для гриппа и ОРВИ.", { n: num(skipped) })}</p>` : ""}` : ""}
    <h3>${T("Учреждения региона по загрузке")}</h3>${fac}
    <div class="ow-foot"><div class="legend-dots"><span><i style="background:var(--ok)"></i>${T("норма до {n}%", { n: th.elevated })}</span><span><i style="background:var(--warn)"></i>${T("повышенная до {n}%", { n: th.critical })}</span><span><i style="background:var(--bad)"></i>${T("критическая от {n}%", { n: th.critical })}</span></div>
      <div class="muted sm">${T("Учреждений сдали отчёт: {a} из {b}", { a: row.reported, b: row.facilities })}${est ? " · " + T("Предупреждения по расчётной загрузке не рассылаются.") : ""}</div></div>
    <div class="row mt"><button class="btn pri" id="ow-go">${T("Открыть регион на панели")}</button><button class="btn" id="ow-x">${T("Закрыть")}</button></div></div>`;
  modal(html(`<p class="muted">…</p>`), true);
  const wire = () => { $("#ow-x").onclick = closeModal; $("#ow-go").onclick = () => { closeModal(); F.region_id = String(row.id); F.district_id = F.facility_id = ""; dashboard(); }; };
  wire();
  try {                                                   // the facilities of the region with the same figures
    const r = await api("/api/regions-table?" + qs({ d1, d2, level: "rfac", parent_id: row.id }));
    const items = r.rows.filter(x => x.values.beds_flu && x.values.occupancy != null).sort((a, b) => b.values.occupancy - a.values.occupancy);
    const show = items.slice(0, 8);
    const fac = show.length ? `<div class="ow-bars">${show.map(x => { const q = x.values.occupancy, s = q >= th.critical ? "critical" : q >= th.elevated ? "elevated" : "normal";
      return `<div class="ow-row f"><span title="${esc(x.name)}">${esc(x.name)}</span><div class="ow-track"><i class="b-${s}" style="width:${w(q)}"></i></div><b>${num(q)}%</b><em>${nz(x.values.beds_occupied)} / ${nz(x.values.beds_flu)}</em></div>`; }).join("")}</div>
      <p class="muted sm">${T("Показано {a} из {b} учреждений. Справа: занято / койки для гриппа и ОРВИ.", { a: show.length, b: items.length })}</p>` : `<p class="muted">${T("Нет учреждений с койками для гриппа и ОРВИ")}</p>`;
    if (!$("#ow-x")) return;                                // closed while loading
    modal(html(fac), true); wire();
  } catch (e) { /* the window stays without the list */ }
}
