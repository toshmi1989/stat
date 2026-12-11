// The Web App of the daily report (opens inside Telegram). One question group per screen, the «of them» questions under their parent, the figures that follow from others are counted by the page,
// the server checks everything again (the same rules as the chat of the bot). Texts: Russian and Uzbek (Latin); the language is the person's language in the bot.
(() => {
  "use strict";
  const W = window.Telegram && window.Telegram.WebApp;
  const INIT = (W && W.initData) || "";
  if (W) { try { W.ready(); W.expand(); W.disableVerticalSwipes && W.disableVerticalSwipes(); } catch (e) { /* an old client */ } }
  const root = document.getElementById("app");

  const TX = {
    ru: {
      outside: "Откройте эту страницу из бота: кнопка «Отправить сводку».", noFac: "За вашим номером не закреплено ни одного учреждения. Обратитесь к администратору.", retry: "Повторить",
      pickFac: "Учреждение", search: "Найти учреждение", pickDate: "Отчёт за", today: "сегодня", cont: "Продолжить", next: "Далее", back: "Назад", check: "Проверить", send: "Отправить", sending: "Отправляем…",
      step: "Шаг {a} из {b}", summary: "Проверьте и отправьте", edit: "Исправить", fixing: "Отчёт за {d} уже отправлен ({t}). Можно исправить числа и отправить снова.",
      locked: "Отчёт за {d} уже отправлен ({t}), исправить его самостоятельно нельзя. Обратитесь к администратору.", returned: "Отчёт возвращён на исправление: {w}",
      prefill: "Койки подставлены из отчёта за {d}. Если что-то изменилось — поправьте.", auto: "считается само", zero: "нет — пропущено",
      errs: "Проверьте числа", warns: "Обратите внимание", saved: "Отчёт отправлен", savedFix: "Исправления отправлены", late: "Отчёт принят с опозданием.", close: "Закрыть", again: "Отправить за другой день",
      note: "Сообщение для Министерства", noteHint: "Необязательно. Конфиденциально: видит только Министерство.", noteAdd: "Добавить сообщение", noteSent: "Сообщение для Министерства отправлено.",
      remain: "Распределено по тяжести: {a} из {b}", over: "по тяжести указано больше, чем лежит в стационаре", fill: "Заполните все поля", ver: "версия {n}", net: "Нет связи. Проверьте интернет и повторите.",
      ambOver: "Амбулаторных больше, чем всех обращений с гриппом и ОРВИ", grp_beds: "Койки", grp_visits: "Обращения за день", grp_inpatients: "Сейчас в стационаре", grp_outcome: "Итог дня", grp_other: "Дополнительно",
      sub_beds: "Состояние на конец отчётного дня.", sub_visits: "Только за отчётный день.", sub_inpatients: "Все, кто лежит в стационаре сейчас, а не только поступившие сегодня.", sub_outcome: "Выписанные за день и свободные койки для гриппа и ОРВИ.", sub_other: "",
    },
    uz: {
      outside: "Bu sahifani botdan oching: «Hisobot yuborish» tugmasi.", noFac: "Raqamingizga birorta ham muassasa biriktirilmagan. Administratorga murojaat qiling.", retry: "Qayta urinish",
      pickFac: "Muassasa", search: "Muassasani qidirish", pickDate: "Hisobot sanasi", today: "bugun", cont: "Davom etish", next: "Keyingisi", back: "Orqaga", check: "Tekshirish", send: "Yuborish", sending: "Yuborilmoqda…",
      step: "{a}-qadam / {b}", summary: "Tekshiring va yuboring", edit: "Tuzatish", fixing: "{d} uchun hisobot allaqachon yuborilgan ({t}). Sonlarni tuzatib, qayta yuborishingiz mumkin.",
      locked: "{d} uchun hisobot allaqachon yuborilgan ({t}), uni o‘zingiz tuzata olmaysiz. Administratorga murojaat qiling.", returned: "Hisobot tuzatish uchun qaytarilgan: {w}",
      prefill: "O‘rinlar {d} dagi hisobotdan qo‘yildi. Biror narsa o‘zgargan bo‘lsa, tuzating.", auto: "o‘zi hisoblanadi", zero: "yo‘q — o‘tkazib yuborildi",
      errs: "Sonlarni tekshiring", warns: "Diqqat qiling", saved: "Hisobot yuborildi", savedFix: "Tuzatishlar yuborildi", late: "Hisobot kechikib qabul qilindi.", close: "Yopish", again: "Boshqa kun uchun yuborish",
      note: "Vazirlikka xabar", noteHint: "Majburiy emas. Maxfiy: faqat Vazirlik ko‘radi.", noteAdd: "Xabar qo‘shish", noteSent: "Vazirlikka xabar yuborildi.",
      remain: "Og‘irlik bo‘yicha taqsimlandi: {a} / {b}", over: "og‘irlik bo‘yicha statsionarda yotganlardan ko‘p ko‘rsatilgan", fill: "Barcha maydonlarni to‘ldiring", ver: "{n}-versiya", net: "Aloqa yo‘q. Internetni tekshirib, qayta urining.",
      ambOver: "Ambulatoriya gripp va ORVI bilan jami murojaatlardan ko‘p", grp_beds: "O‘rinlar", grp_visits: "Kun davomidagi murojaatlar", grp_inpatients: "Hozir statsionarda", grp_outcome: "Kun yakuni", grp_other: "Qo‘shimcha",
      sub_beds: "Hisobot kuni oxiridagi holat.", sub_visits: "Faqat hisobot kuni uchun.", sub_inpatients: "Hozir statsionarda yotgan barcha bemorlar, faqat bugun yotqizilganlar emas.", sub_outcome: "Kun davomida chiqarilganlar va gripp hamda ORVI uchun bo‘sh o‘rinlar.", sub_other: "",
    },
  };
  let L = "ru";
  const T = (k, o) => String((TX[L][k] ?? TX.ru[k] ?? k)).replace(/\{(\w+)\}/g, (_, n) => (o && o[n] != null ? o[n] : ""));
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const dmy = d => d ? d.split("-").reverse().join(".") : "";
  const ICON = { beds: "🛏", visits: "🩺", inpatients: "🏥", outcome: "📋", other: "➕" };

  const S = { start: null, fid: 0, date: "", form: null, values: {}, steps: [], step: 0, errors: [], warnings: [], prefilled: "", note: "", noteOpen: false, sending: false, screen: "load" };

  async function api(path, body) {
    let r;
    try { r = await fetch("/tg/api/" + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ init_data: INIT, ...body }) }); }
    catch (e) { return { ok: false, error: T("net") }; }
    let j = {}; try { j = await r.json(); } catch (e) { /* not JSON */ }
    return r.ok ? { ok: true, data: j } : { ok: false, error: j.error || ("HTTP " + r.status), details: j.details, status: r.status };
  }

  // ---------- drafts: what is typed survives an accidental close of the window
  const dkey = () => `flu-draft:${S.fid}:${S.date}`;
  const saveDraft = () => { try { localStorage.setItem(dkey(), JSON.stringify({ v: S.values, t: Date.now() })); } catch (e) { /* private mode */ } };
  const loadDraft = () => { try { const d = JSON.parse(localStorage.getItem(dkey()) || "null"); return d && Date.now() - d.t < 36e5 * 36 ? d.v : null; } catch (e) { return null; } };
  const dropDraft = () => { try { localStorage.removeItem(dkey()); } catch (e) { /* nothing */ } };

  // ---------- the questions
  const Q = () => S.start.questions;
  const byCode = code => Q().find(q => q.code === code);
  const has = code => !!byCode(code);
  const isNum = v => typeof v === "number" && !isNaN(v);
  // a figure that the page counts itself: the inpatient visits are all the visits with flu minus the ambulatory ones
  const isAuto = q => q.code === "visits_flu_inp" && has("visits_flu") && has("visits_flu_amb");
  const forcedZero = q => q.parent && has(q.parent) && S.values[q.parent] === 0;

  function recalc() {
    for (const q of Q()) {
      if (isAuto(q)) { const f = S.values.visits_flu, a = S.values.visits_flu_amb; S.values[q.code] = isNum(f) && isNum(a) && f >= a ? f - a : null; }
      else if (forcedZero(q)) S.values[q.code] = 0;
    }
  }
  function buildSteps() {
    const order = [], by = {};
    for (const q of Q()) { const g = ICON[q.grp] ? q.grp : "other"; if (!by[g]) { by[g] = []; order.push(g); } by[g].push(q); }
    S.steps = order.map(g => ({ grp: g, qs: by[g] }));
  }
  const stepDone = st => st.qs.every(q => isNum(S.values[q.code]));
  const localErrors = () => {
    const e = [], f = S.values.visits_flu, a = S.values.visits_flu_amb;
    if (isNum(f) && isNum(a) && a > f) e.push(T("ambOver"));
    return e;
  };

  // ---------- validation by the server (debounced): the rules are data on the site, so the page does not repeat them
  let vt = 0, vseq = 0;
  function scheduleValidate() {
    clearTimeout(vt);
    vt = setTimeout(async () => {
      const seq = ++vseq, vals = {};
      for (const [k, v] of Object.entries(S.values)) if (isNum(v)) vals[k] = v;
      const r = await api("validate", { facility_id: S.fid, date: S.date, values: vals });
      if (seq !== vseq || !r.ok) return;
      S.errors = r.data.errors || []; S.warnings = r.data.warnings || [];
      paintMessages(); paintDock();
    }, 350);
  }

  // ---------- screens
  const bar = (n, total) => `<div class="bar">${Array.from({ length: total }, (_, i) => `<i class="${i < n ? "on" : ""}"></i>`).join("")}</div>`;
  const top = () => `<div class="top"><div class="who">${esc(S.start.name)}</div></div>`;
  const dock = (html) => `<div class="dock"><div class="in">${html}</div></div>`;
  const set = html => { root.innerHTML = html; window.scrollTo(0, 0); };
  const facName = () => (S.start.facilities.find(f => f.id === S.fid) || {}).name || "";

  function showMessage(text, retry) {
    S.screen = "msg"; backBtn(null);
    set(`<div class="card"><p>${esc(text)}</p></div>${retry ? dock(`<button class="btn" id="go">${T("retry")}</button>`) : ""}`);
    if (retry) document.getElementById("go").onclick = retry;
  }

  function pickScreen() {
    S.screen = "pick"; backBtn(null);
    const facs = S.start.facilities, many = facs.length > 1, dates = S.start.dates;
    set(`${top()}<h1>${T(many ? "pickFac" : "pickDate")}</h1>
      ${many && facs.length > 6 ? `<input class="search" id="q" placeholder="${esc(T("search"))}" autocomplete="off">` : ""}
      ${many ? `<div class="list" id="facs"></div>` : `<div class="card"><b>${esc(facs[0].name)}</b><div class="hint">${esc([facs[0].region, facs[0].district].filter(Boolean).join(" · "))}</div></div>`}
      ${dates.length > 1 ? `${many ? `<h2>${T("pickDate")}</h2>` : ""}<div class="chips" id="dates">${dates.map(d => `<button class="chip ${d === S.date ? "on" : ""}" data-d="${d}">${d === S.start.today ? T("today") + " · " : ""}${dmy(d).slice(0, 5)}</button>`).join("")}</div>` : ""}
      ${dock(`<button class="btn" id="go" ${S.fid ? "" : "disabled"}>${T("cont")}</button>`)}`);
    const draw = () => {
      if (!many) return;
      const q = ((document.getElementById("q") || {}).value || "").toLowerCase();
      document.getElementById("facs").innerHTML = facs.filter(f => !q || (f.name + " " + f.district + " " + f.region).toLowerCase().includes(q)).slice(0, 80)
        .map(f => `<button class="item ${f.id === S.fid ? "on" : ""}" data-id="${f.id}">${esc(f.name)}<small>${esc([f.region, f.district].filter(Boolean).join(" · "))}</small></button>`).join("");
      document.querySelectorAll("#facs .item").forEach(b => b.onclick = () => { S.fid = +b.dataset.id; document.getElementById("go").disabled = false; draw(); });
    };
    draw();
    const qi = document.getElementById("q"); if (qi) qi.oninput = draw;
    document.querySelectorAll("#dates .chip").forEach(b => b.onclick = () => { S.date = b.dataset.d; document.querySelectorAll("#dates .chip").forEach(x => x.classList.toggle("on", x === b)); });
    document.getElementById("go").onclick = openForm;
  }

  async function openForm() {
    set(`<div class="center"><div class="spin"></div></div>`);
    const r = await api("form", { facility_id: S.fid, date: S.date });
    if (!r.ok) return showMessage(r.error, pickScreen);
    S.form = r.data; S.errors = []; S.warnings = []; S.prefilled = ""; S.note = ""; S.noteOpen = false;
    if (S.form.exists && !S.form.can_edit) return showMessage(T("locked", { d: dmy(S.date), t: S.form.sent }), pickScreen);
    S.values = {};
    for (const q of Q()) S.values[q.code] = null;
    if (S.form.exists) Object.assign(S.values, S.form.values);
    else {
      const draft = loadDraft();
      if (draft) Object.assign(S.values, draft);
      else if (S.form.prev_date) {                                   // the beds are the same as yesterday most of the time: offered, not forced
        for (const q of Q()) if (q.grp === "beds" && isNum(S.form.prev[q.code])) S.values[q.code] = S.form.prev[q.code];
        if (Q().some(q => q.grp === "beds" && isNum(S.values[q.code]))) S.prefilled = S.form.prev_date;
      }
    }
    recalc(); buildSteps(); S.step = 0;
    if (W) { try { W.enableClosingConfirmation(); } catch (e) { /* old client */ } }
    stepScreen(); scheduleValidate();
  }

  const depthOf = (q, codes) => { let d = 0, p = q.parent; while (p && codes.has(p)) { d++; p = (byCode(p) || {}).parent; } return d; };
  function fieldHtml(q, depth) {
    const auto = isAuto(q), off = forcedZero(q), v = S.values[q.code];
    return `<div class="field ${depth ? "sub d" + depth : ""} ${auto ? "auto" : ""} ${off ? "off" : ""}" id="f-${q.code}"><label for="i-${q.code}">${esc(q.name)}</label>
      <input id="i-${q.code}" data-c="${q.code}" type="text" inputmode="numeric" pattern="[0-9]*" autocomplete="off" enterkeyhint="next" ${auto || off ? "readonly" : ""} value="${isNum(v) ? v : ""}" placeholder="0">
      ${auto ? `<div class="hint">${T("auto")}</div>` : off ? `<div class="hint">${T("zero")}</div>` : q.hint ? `<div class="hint">${esc(q.hint)}</div>` : ""}</div>`;
  }
  // the questions of a screen: «of them» questions are indented under their parent; a block with its own «of them» questions (the severity of the patients) is a card of its own
  function fieldsHtml(qs) {
    const codes = new Set(qs.map(q => q.code)); let html = "", open = false;
    for (const q of qs) {
      const d = depthOf(q, codes), block = d === 1 && qs.some(x => x.parent === q.code);
      if (open && d <= 1) { html += "</div>"; open = false; }
      if (block) { html += `<div class="card blk">`; open = true; }
      html += fieldHtml(q, block ? 0 : d > 1 ? d - 1 : d);
    }
    return html + (open ? "</div>" : "");
  }

  function stepScreen() {
    S.screen = "step";
    const st = S.steps[S.step], total = S.steps.length;
    backBtn(S.step > 0 ? () => { S.step--; stepScreen(); } : S.fid && S.start.facilities.length + S.start.dates.length > 2 ? () => pickScreen() : null);
    const banner = S.form.returned ? `<div class="msg warn">${T("returned", { w: esc(S.form.returned) })}</div>` : S.form.exists ? `<div class="msg info">${T("fixing", { d: dmy(S.date), t: esc(S.form.sent) })}</div>` : "";
    set(`${top()}<div class="hint">${esc(facName())} · ${dmy(S.date)}</div>${bar(S.step + 1, total + 1)}
      <h1>${ICON[st.grp]} ${T("grp_" + st.grp)}</h1><p class="hint">${T("sub_" + st.grp)}</p>
      ${S.step === 0 ? banner + (S.prefilled ? `<div class="msg info">${T("prefill", { d: dmy(S.prefilled) })}</div>` : "") : ""}
      <div id="msgs"></div>${fieldsHtml(st.qs)}${st.grp === "inpatients" && has("beds_occupied") && has("extreme") ? `<div class="tally" id="tally"></div>` : ""}
      ${dock(`${S.step > 0 ? `<button class="btn ghost" id="bk">${T("back")}</button>` : ""}<button class="btn" id="nx"></button>`)}`);
    document.querySelectorAll(".field input").forEach(i => { i.oninput = onInput; i.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); focusNext(i); } }; });
    const bk = document.getElementById("bk"); if (bk) bk.onclick = () => { S.step--; stepScreen(); };
    document.getElementById("nx").onclick = next;
    paintMessages(); paintDock(); paintTally();
    const first = document.querySelector(".field input:not([readonly])"); if (first && !isNum(S.values[first.dataset.c])) setTimeout(() => first.focus(), 80);
  }

  function focusNext(cur) {
    const all = [...document.querySelectorAll(".field input:not([readonly])")], i = all.indexOf(cur);
    if (i >= 0 && i < all.length - 1) all[i + 1].focus(); else { cur.blur(); const nx = document.getElementById("nx"); if (nx && !nx.disabled) nx.click(); }
  }

  function onInput(e) {
    const i = e.target, code = i.dataset.c, digits = i.value.replace(/\D/g, "").slice(0, 7);
    S.values[code] = digits === "" ? null : parseInt(digits, 10);
    if (i.value !== digits) i.value = digits === "" ? "" : String(S.values[code]);
    recalc(); syncFields(); saveDraft(); paintMessages(); paintDock(); paintTally(); scheduleValidate();
  }
  // the fields that depend on others (zero by the parent, counted by the page) follow without redrawing the screen
  function syncFields() {
    for (const q of S.steps[S.step].qs) {
      const el = document.getElementById("i-" + q.code), box = document.getElementById("f-" + q.code); if (!el || el === document.activeElement) continue;
      const v = S.values[q.code], off = forcedZero(q);
      el.value = isNum(v) ? String(v) : ""; el.readOnly = isAuto(q) || off; box.classList.toggle("off", off);
      const h = box.querySelector(".hint");
      if (!isAuto(q)) { if (off) { if (h) h.textContent = T("zero"); else box.insertAdjacentHTML("beforeend", `<div class="hint">${T("zero")}</div>`); } else if (h) h.textContent = q.hint || ""; }
    }
  }
  function paintMessages() {
    const m = document.getElementById("msgs"); if (!m) return;
    const errs = [...localErrors(), ...S.errors];
    m.innerHTML = (errs.length ? `<div class="msg err"><b>${T("errs")}</b>${errs.map(esc).join("<br>")}</div>` : "") + (S.warnings.length ? `<div class="msg warn"><b>${T("warns")}</b>${S.warnings.map(esc).join("<br>")}</div>` : "");
  }
  function paintTally() {
    const el = document.getElementById("tally"); if (!el) return;
    const L0 = S.values.beds_occupied, sum = ["extreme", "severe", "moderate"].filter(has).reduce((a, c) => a + (S.values[c] || 0), 0);
    el.className = "tally" + (isNum(L0) && sum > L0 ? " bad" : "");
    el.innerHTML = isNum(L0) ? (sum > L0 ? `⚠ ${T("over")}: <b>${sum}</b> / <b>${L0}</b>` : T("remain", { a: `<b>${sum}</b>`, b: `<b>${L0}</b>` })) : "";
  }
  function paintDock() {
    const nx = document.getElementById("nx"); if (!nx) return;
    const st = S.steps[S.step], last = S.step === S.steps.length - 1, blocked = !stepDone(st) || S.errors.length || localErrors().length;
    nx.textContent = last ? T("check") : T("next"); nx.disabled = !!blocked;
  }
  function next() {
    if (S.step < S.steps.length - 1) { S.step++; stepScreen(); } else summaryScreen();
  }

  function summaryScreen() {
    S.screen = "summary"; backBtn(() => { S.step = S.steps.length - 1; stepScreen(); });
    const sums = S.steps.map(st => `<h3>${ICON[st.grp]} ${T("grp_" + st.grp)}</h3>${st.qs.map(q => `<div class="r ${q.parent && has(q.parent) ? "s" : ""}"><span>${esc(q.name)}</span><b>${isNum(S.values[q.code]) ? S.values[q.code] : "—"}</b></div>`).join("")}`).join("");
    const noteOn = S.start.note.enabled;
    set(`${top()}<div class="hint">${esc(facName())} · ${dmy(S.date)}</div>${bar(S.steps.length + 1, S.steps.length + 1)}<h1>${T("summary")}</h1>
      <div id="msgs"></div><div class="sum">${sums}</div>
      ${noteOn ? `<div class="card"><h3 style="margin:0 0 6px">${T("note")}</h3><p class="hint">${T("noteHint")}</p><textarea id="note" maxlength="${S.start.note.max}" placeholder="${esc(T("noteAdd"))}">${esc(S.note)}</textarea></div>` : ""}
      ${dock(`<button class="btn ghost" id="bk">${T("edit")}</button><button class="btn" id="nx">${T("send")}</button>`)}`);
    document.getElementById("bk").onclick = () => { S.step = 0; stepScreen(); };
    document.getElementById("nx").onclick = submit;
    const n = document.getElementById("note"); if (n) n.oninput = () => { S.note = n.value; };
    paintMessages();
  }

  async function submit() {
    if (S.sending) return;
    S.sending = true; const nx = document.getElementById("nx"); nx.disabled = true; nx.textContent = T("sending");
    const vals = {}; for (const [k, v] of Object.entries(S.values)) if (isNum(v)) vals[k] = v;
    const r = await api("submit", { facility_id: S.fid, date: S.date, values: vals, note: S.note });
    S.sending = false;
    if (!r.ok) { S.errors = (r.details && r.details.errors) || [r.error]; S.warnings = []; summaryScreen(); window.scrollTo(0, 0); return; }
    dropDraft(); doneScreen(r.data);
  }

  function doneScreen(d) {
    S.screen = "done"; backBtn(null);
    if (W) { try { W.disableClosingConfirmation(); W.HapticFeedback && W.HapticFeedback.notificationOccurred("success"); } catch (e) { /* old client */ } }
    set(`<div class="done"><div class="big">✅</div><h1>${T(d.created ? "saved" : "savedFix")}</h1><p>${esc(d.facility)} · ${dmy(d.date)}</p><p class="hint">${T("ver", { n: d.version })}</p>
      ${d.late ? `<div class="msg warn">${T("late")}</div>` : ""}${d.note_sent ? `<div class="msg info">${T("noteSent")}</div>` : ""}</div>
      ${dock(`${S.start.dates.length > 1 || S.start.facilities.length > 1 ? `<button class="btn ghost" id="ag">${T("again")}</button>` : ""}<button class="btn" id="cl">${T("close")}</button>`)}`);
    document.getElementById("cl").onclick = () => (W ? W.close() : location.reload());
    const ag = document.getElementById("ag"); if (ag) ag.onclick = pickScreen;
  }

  let backHandler = null;
  function backBtn(fn) {
    if (!W || !W.BackButton) return;
    if (backHandler) { try { W.BackButton.offClick(backHandler); } catch (e) { /* nothing */ } }
    backHandler = fn;
    if (fn) { W.BackButton.onClick(fn); W.BackButton.show(); } else W.BackButton.hide();
  }

  async function boot() {
    if (!INIT) return showMessage(T("outside"));
    const r = await api("start", {});
    if (!r.ok) return showMessage(r.error, boot);
    S.start = r.data; L = S.start.lang === "uz" ? "uz" : "ru"; document.documentElement.lang = L;
    S.date = S.start.today;
    if (!S.start.facilities.length) return showMessage(T("noFac"));
    if (S.start.facilities.length === 1) S.fid = S.start.facilities[0].id;
    if (S.start.facilities.length === 1 && S.start.dates.length === 1) return openForm();
    pickScreen();
  }
  boot();
})();
