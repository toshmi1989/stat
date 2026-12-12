// The Web App of the daily report (opens inside Telegram). One question group per screen, the «of them» questions under their parent, the figures that follow from others are counted by the page,
// the server checks everything again (the same rules as the chat of the bot). The facility the person reports for is remembered by the server: the page opens it at once, the person may change it.
// Texts: Russian and Uzbek (Latin); the language is the person's language in the bot.
(() => {
  "use strict";
  const W = window.Telegram && window.Telegram.WebApp;
  const INIT = (W && W.initData) || "";
  if (W) {
    try { W.ready(); W.expand(); W.disableVerticalSwipes && W.disableVerticalSwipes(); if (W.themeParams && Object.keys(W.themeParams).length) document.documentElement.dataset.tg = "1"; } catch (e) { /* an old client */ }
  }
  const $ = id => document.getElementById(id);
  const headEl = $("head"), view = $("app"), dockEl = $("dock"), layer = $("layer"), toastEl = $("toast");
  const calm = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  const TX = {
    ru: {
      outside: "Откройте эту страницу из бота: кнопка «Отправить сводку».", noFac: "За вашим номером не закреплено ни одного учреждения. Обратитесь к администратору.", retry: "Повторить",
      hello: "Здравствуйте, {n}", pickHint: "Выберите учреждение. Оно закрепится за вами: в следующий раз страница откроется сразу на нём, а напоминания придут только по нему.", search: "Найти учреждение",
      pickFac: "Учреждение", changeFac: "Сменить учреждение", pickDate: "Отчёт за", today: "сегодня", next: "Далее", back: "Назад", check: "Проверить", send: "Отправить", sending: "Отправляем…", more: "ещё {n}",
      step: "Шаг {a} из {b}", summary: "Проверьте и отправьте", tapEdit: "Нажмите на раздел, чтобы исправить", edit: "Исправить", fixing: "Отчёт за {d} уже отправлен ({t}). Можно исправить числа и отправить снова.",
      locked: "Отчёт за {d} уже отправлен ({t}), исправить его самостоятельно нельзя. Обратитесь к администратору.", returned: "Отчёт возвращён на исправление: {w}",
      prefill: "Койки подставлены из отчёта за {d}. Если что-то изменилось — поправьте.", auto: "считается само", zero: "нет — пропущено", yday: "вчера", sameAsY: "без изменений", zeroQ: "Нет (0)",
      errs: "Проверьте числа", warns: "Обратите внимание", saved: "Отчёт отправлен", savedFix: "Исправления отправлены", thanks: "Спасибо! Данные учтены.", late: "Отчёт принят с опозданием.", close: "Закрыть", again: "Отправить за другой день или учреждение",
      note: "Сообщение для Министерства", noteHint: "Необязательно. Конфиденциально: видит только Министерство.", noteAdd: "Добавить сообщение", noteSent: "Сообщение для Министерства отправлено.",
      pinned: "Учреждение закреплено за вами", pinnedSub: "Напоминания о сводке придут только по нему.", pinnedCard: "Это учреждение закреплено за вами", pinnedCardSub: "В следующий раз страница откроется на нём сразу, а напоминания о несданной сводке придут только по нему. Сменить можно вверху страницы.",
      fill: "Заполните все поля", ver: "версия {n}", net: "Нет связи. Проверьте интернет и повторите.", ambOver: "Амбулаторных ({a}) больше, чем обращений с гриппом и ОРВИ ({f}). Амбулаторные — часть именно этих {f}, а не всех обращений. Уменьшите амбулаторных или проверьте число обращений с гриппом и ОРВИ выше.", ambHint: "Только из больных гриппом и ОРВИ (выше: {f}), а не из всех обращений",
      vzFlu: "Койки для гриппа и ОРВИ", vzFluOf: "{a} из {b} ({p}%)", vzShare: "Грипп и ОРВИ среди всех обращений", vzAmb: "Амбулаторно", vzInp: "В стационар", vzLoad: "Загрузка стационара", vzLoadNote: "{a} больных на {b} коек для гриппа",
      vzNoBeds: "Койки для гриппа не указаны", sevExtreme: "Крайне тяжёлые", sevSevere: "Тяжёлые", sevModerate: "Средней тяжести", sevRest: "Не распределено", vzOver: "по тяжести указано больше, чем лежит в стационаре",
      vzOut: "Занято {a} + свободно {b} = {c} из {d}", kVisits: "Обращения (грипп, ОРВИ)", kIn: "В стационаре", kLoad: "Загрузка",
      grp_beds: "Койки", grp_visits: "Обращения за день", grp_inpatients: "Сейчас в стационаре", grp_outcome: "Итог дня", grp_other: "Дополнительно",
      sub_beds: "Состояние на конец отчётного дня.", sub_visits: "Только за отчётный день.", sub_inpatients: "Все, кто лежит в стационаре сейчас, а не только поступившие сегодня.", sub_outcome: "Выписанные за день и свободные койки для гриппа и ОРВИ.", sub_other: "",
    },
    uz: {
      outside: "Bu sahifani botdan oching: «Hisobot yuborish» tugmasi.", noFac: "Raqamingizga birorta ham muassasa biriktirilmagan. Administratorga murojaat qiling.", retry: "Qayta urinish",
      hello: "Assalomu alaykum, {n}", pickHint: "Muassasani tanlang. U sizga biriktiriladi: keyingi safar sahifa darhol shu muassasada ochiladi, eslatmalar ham faqat shu muassasa bo‘yicha keladi.", search: "Muassasani qidirish",
      pickFac: "Muassasa", changeFac: "Muassasani almashtirish", pickDate: "Hisobot sanasi", today: "bugun", next: "Keyingisi", back: "Orqaga", check: "Tekshirish", send: "Yuborish", sending: "Yuborilmoqda…", more: "yana {n} ta",
      step: "{a}-qadam / {b}", summary: "Tekshiring va yuboring", tapEdit: "Tuzatish uchun bo‘limni bosing", edit: "Tuzatish", fixing: "{d} uchun hisobot allaqachon yuborilgan ({t}). Sonlarni tuzatib, qayta yuborishingiz mumkin.",
      locked: "{d} uchun hisobot allaqachon yuborilgan ({t}), uni o‘zingiz tuzata olmaysiz. Administratorga murojaat qiling.", returned: "Hisobot tuzatish uchun qaytarilgan: {w}",
      prefill: "O‘rinlar {d} dagi hisobotdan qo‘yildi. Biror narsa o‘zgargan bo‘lsa, tuzating.", auto: "o‘zi hisoblanadi", zero: "yo‘q — o‘tkazib yuborildi", yday: "kecha", sameAsY: "o‘zgarmagan", zeroQ: "Yo‘q (0)",
      errs: "Sonlarni tekshiring", warns: "Diqqat qiling", saved: "Hisobot yuborildi", savedFix: "Tuzatishlar yuborildi", thanks: "Rahmat! Ma’lumotlar hisobga olindi.", late: "Hisobot kechikib qabul qilindi.", close: "Yopish", again: "Boshqa kun yoki muassasa uchun yuborish",
      note: "Vazirlikka xabar", noteHint: "Majburiy emas. Maxfiy: faqat Vazirlik ko‘radi.", noteAdd: "Xabar qo‘shish", noteSent: "Vazirlikka xabar yuborildi.",
      pinned: "Muassasa sizga biriktirildi", pinnedSub: "Hisobot haqidagi eslatmalar faqat shu muassasa bo‘yicha keladi.", pinnedCard: "Bu muassasa sizga biriktirildi", pinnedCardSub: "Keyingi safar sahifa darhol shu muassasada ochiladi, topshirilmagan hisobot haqidagi eslatmalar ham faqat shu muassasa bo‘yicha keladi. Sahifaning yuqorisidan almashtirish mumkin.",
      fill: "Barcha maydonlarni to‘ldiring", ver: "{n}-versiya", net: "Aloqa yo‘q. Internetni tekshirib, qayta urining.", ambOver: "Ambulatoriya ({a}) gripp va ORVI bilan murojaatlardan ({f}) ko‘p. Ambulatoriya — aynan shu {f} tadan bir qismi, barcha murojaatlardan emas. Ambulatoriyani kamaytiring yoki yuqoridagi gripp va ORVI bilan murojaatlar sonini tekshiring.", ambHint: "Faqat gripp va ORVI bilan murojaat qilganlardan (yuqorida: {f}), barcha murojaatlardan emas",
      vzFlu: "Gripp va ORVI uchun o‘rinlar", vzFluOf: "{b} tadan {a} ({p}%)", vzShare: "Barcha murojaatlar ichida gripp va ORVI", vzAmb: "Ambulatoriya", vzInp: "Statsionarga", vzLoad: "Statsionar bandligi", vzLoadNote: "gripp uchun {b} ta o‘ringa {a} bemor",
      vzNoBeds: "Gripp uchun o‘rinlar ko‘rsatilmagan", sevExtreme: "O‘ta og‘ir", sevSevere: "Og‘ir", sevModerate: "O‘rta og‘irlikda", sevRest: "Taqsimlanmagan", vzOver: "og‘irlik bo‘yicha statsionarda yotganlardan ko‘p ko‘rsatilgan",
      vzOut: "Band {a} + bo‘sh {b} = {c} / {d}", kVisits: "Murojaatlar (gripp, ORVI)", kIn: "Statsionarda", kLoad: "Bandlik",
      grp_beds: "O‘rinlar", grp_visits: "Kun davomidagi murojaatlar", grp_inpatients: "Hozir statsionarda", grp_outcome: "Kun yakuni", grp_other: "Qo‘shimcha",
      sub_beds: "Hisobot kuni oxiridagi holat.", sub_visits: "Faqat hisobot kuni uchun.", sub_inpatients: "Hozir statsionarda yotgan barcha bemorlar, faqat bugun yotqizilganlar emas.", sub_outcome: "Kun davomida chiqarilganlar va gripp hamda ORVI uchun bo‘sh o‘rinlar.", sub_other: "",
    },
  };
  let L = "ru";
  const T = (k, o) => String((TX[L][k] ?? TX.ru[k] ?? k)).replace(/\{(\w+)\}/g, (_, n) => (o && o[n] != null ? o[n] : ""));
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const dmy = d => d ? d.split("-").reverse().join(".") : "";
  const ICON = { beds: "🛏", visits: "🩺", inpatients: "🏥", outcome: "📋", other: "➕" };
  const SEV = [["extreme", "sevExtreme", "#e0443e"], ["severe", "sevSevere", "#f08a24"], ["moderate", "sevModerate", "#e5b700"]];

  const S = { start: null, fid: 0, date: "", form: null, values: {}, steps: [], step: 0, reach: 0, errors: [], warnings: [], prefilled: "", note: "", sending: false, screen: "load", pinVia: false };

  // ---------- small helpers: vibration, motion, messages
  const hap = k => {
    try {
      const H = W && W.HapticFeedback; if (!H) return;
      if (k === "select") H.selectionChanged(); else if (k === "ok" || k === "err" || k === "warn") H.notificationOccurred({ ok: "success", err: "error", warn: "warning" }[k]); else H.impactOccurred("light");
    } catch (e) { /* an old client */ }
  };
  let toastT = 0;
  function toast(text, sub, icon) {
    toastEl.innerHTML = `<span>${icon || "📌"}</span><div>${esc(text)}${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
    toastEl.classList.add("on"); clearTimeout(toastT); toastT = setTimeout(() => toastEl.classList.remove("on"), 4200);
  }
  function roll(el, to, ms = 800) {                                  // a number that counts up to its value
    if (!el) return;
    const put = x => { if (el.matches && el.matches("input,textarea")) el.value = String(x); else el.textContent = String(x); };   // an input keeps its text in value, not in textContent
    if (calm || !isFinite(to)) { put(to); return; }
    const t0 = performance.now();
    const tick = t => { const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 3); put(k < 1 ? Math.round(to * e) : to); if (k < 1) requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  }
  function confetti() {
    if (calm) return;
    const box = document.createElement("div"), colors = ["#3b82f6", "#16a36a", "#f59e0b", "#e0443e", "#8b5cf6", "#10b9a6"];
    box.className = "conf";
    box.innerHTML = Array.from({ length: 42 }, () => `<i style="--x:${Math.random() * 100}%;--c:${colors[(Math.random() * colors.length) | 0]};--dx:${(Math.random() * 120 - 60) | 0}px;--rot:${(Math.random() * 900 - 450) | 0}deg;--d:${(2 + Math.random() * 1.6).toFixed(2)}s;--w:${(Math.random() * .5).toFixed(2)}s"></i>`).join("");
    document.body.appendChild(box); setTimeout(() => box.remove(), 4200);
  }
  document.addEventListener("pointerdown", e => {                    // the ripple of the buttons
    const b = e.target.closest && e.target.closest(".btn"); if (!b || b.disabled || calm) return;
    const r = b.getBoundingClientRect(), s = Math.max(r.width, r.height) * 1.6, d = document.createElement("span");
    d.className = "rp"; d.style.cssText = `width:${s}px;height:${s}px;left:${e.clientX - r.left - s / 2}px;top:${e.clientY - r.top - s / 2}px`;
    b.appendChild(d); setTimeout(() => d.remove(), 650);
  });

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
  const V = c => S.values[c];

  function recalc() {
    for (const q of Q()) {
      if (isAuto(q)) { const f = V("visits_flu"), a = V("visits_flu_amb"); S.values[q.code] = isNum(f) && isNum(a) && f >= a ? f - a : null; }
      else if (forcedZero(q)) S.values[q.code] = 0;
    }
  }
  function buildSteps() {
    const order = [], by = {};
    for (const q of Q()) { const g = ICON[q.grp] ? q.grp : "other"; if (!by[g]) { by[g] = []; order.push(g); } by[g].push(q); }
    S.steps = order.map(g => ({ grp: g, qs: by[g] }));
  }
  const stepMissing = st => st.qs.filter(q => !isNum(V(q.code))).length;
  // what counts at this moment: the answers of this screen and of the earlier ones (a draft or a figure of a later screen must not block the person who cannot correct it here)
  const scoped = () => {
    const codes = new Set(); S.steps.slice(0, S.screen === "summary" ? S.steps.length : S.step + 1).forEach(st => st.qs.forEach(q => codes.add(q.code)));
    const o = {}; for (const [k, v] of Object.entries(S.values)) if (isNum(v) && codes.has(k)) o[k] = v; return o;
  };
  const localErrors = () => {
    const sv = scoped(), e = [], f = sv.visits_flu, a = sv.visits_flu_amb;
    if (isNum(f) && isNum(a) && a > f) e.push(T("ambOver", { a, f }));
    return e;
  };
  function calcReach() { let i = 0; while (i < S.steps.length && !stepMissing(S.steps[i])) i++; S.reach = Math.max(S.reach, i); }

  // ---------- validation by the server (debounced): the rules are data on the site, so the page does not repeat them
  let vt = 0, vseq = 0;
  function scheduleValidate() {
    clearTimeout(vt);
    vt = setTimeout(async () => {
      const seq = ++vseq, vals = scoped();
      const r = await api("validate", { facility_id: S.fid, date: S.date, values: vals });
      if (seq !== vseq || !r.ok) return;
      S.errors = r.data.errors || []; S.warnings = r.data.warnings || [];
      paintMessages(); paintDock();
    }, 350);
  }

  // ---------- frame: screens, header, dock, sheets
  const facName = () => (S.start.facilities.find(f => f.id === S.fid) || {}).name || "";
  const set = (html, dir, grp) => {
    document.body.className = "g-" + (grp || "hello");
    view.innerHTML = `<div class="view ${dir === "back" ? "back" : dir === "fade" ? "fade" : ""}">${html}</div>`; window.scrollTo(0, 0);
  };
  const setDock = html => { dockEl.innerHTML = html ? `<div class="in">${html}</div>` : ""; };

  function paintHead(withProgress) {
    if (!S.start || !S.fid) { headEl.innerHTML = ""; return; }
    const facs = S.start.facilities.length > 1, dts = S.start.dates.length > 1;
    headEl.innerHTML = `<div class="in"><div class="ctx"><button class="pill fac ${facs ? "" : "fix"}" id="pf"><span>🏥</span><b>${esc(facName())}</b>${facs ? `<span class="chev">▼</span>` : ""}</button>
      <button class="pill ${dts ? "" : "fix"}" id="pd"><span>📅</span><b>${S.date === S.start.today ? T("today") : dmy(S.date).slice(0, 5)}</b>${dts ? `<span class="chev">▼</span>` : ""}</button></div>
      ${withProgress ? `<div class="prog" id="pg">${Array.from({ length: S.steps.length + 1 }, (_, i) => `<i data-i="${i}"></i>`).join("")}</div>` : ""}</div>`;
    if (facs) $("pf").onclick = openFacSheet;
    if (dts) $("pd").onclick = openDateSheet;
    const pg = $("pg"); if (pg) pg.onclick = e => { const i = e.target.closest("i[data-i]"); if (i && i.classList.contains("on")) goStep(+i.dataset.i, +i.dataset.i < S.step ? "back" : "fwd"); };
    paintProg();
  }
  function paintProg() {
    const pg = $("pg"); if (!pg) return;
    const cur = S.screen === "summary" ? S.steps.length : S.step;
    [...pg.children].forEach((el, i) => { el.classList.toggle("cur", i === cur); el.classList.toggle("on", i < cur || (i !== cur && i <= S.reach)); });
  }

  let sheetOpen = false;
  function openSheet(html, mount) {
    layer.innerHTML = `<div class="back" id="sb"></div><div class="sheet" id="sh"><div class="in"><div class="grab"></div>${html}</div></div>`;
    sheetOpen = true; requestAnimationFrame(() => requestAnimationFrame(() => { const b = $("sb"), s = $("sh"); b && b.classList.add("on"); s && s.classList.add("on"); }));
    $("sb").onclick = closeSheet; if (mount) mount($("sh")); applyBack();
  }
  function closeSheet() {
    if (!sheetOpen) return;
    sheetOpen = false; const b = $("sb"), s = $("sh"); b && b.classList.remove("on"); s && s.classList.remove("on");
    setTimeout(() => { if (!sheetOpen) layer.innerHTML = ""; }, 450); applyBack();
  }
  // the list of facilities with a search field: on the first screen and in the sheet «change»
  function facsHtml(many) { return `${many ? `<input class="search" id="q" placeholder="${esc(T("search"))}" autocomplete="off">` : ""}<div class="list" id="facs"></div>`; }
  function bindFacs(onPick) {
    const facs = S.start.facilities, box = $("facs"), qi = $("q");
    const draw = () => {
      const q = ((qi || {}).value || "").toLowerCase();
      box.innerHTML = facs.filter(f => !q || (f.name + " " + f.district + " " + f.region).toLowerCase().includes(q)).slice(0, 80)
        .map((f, i) => `<button class="item ${f.id === S.fid ? "on" : ""}" style="--i:${Math.min(i, 12)}" data-id="${f.id}"><span class="em">🏥</span><span class="tx"><b>${esc(f.name)}</b><small>${esc([f.region, f.district].filter(Boolean).join(" · "))}</small></span>${f.id === S.fid ? `<span class="ok">✓</span>` : ""}</button>`).join("");
      box.querySelectorAll(".item").forEach(b => b.onclick = () => { hap("select"); onPick(+b.dataset.id); });
    };
    draw(); if (qi) qi.oninput = draw;
  }
  function openFacSheet() {
    hap("select");
    openSheet(`<h2 style="margin-top:4px">${T("changeFac")}</h2>${facsHtml(S.start.facilities.length > 6)}`, () => bindFacs(id => { closeSheet(); if (id !== S.fid) { S.fid = id; openForm("fade"); } }));
  }
  function openDateSheet() {
    hap("select");
    openSheet(`<h2 style="margin-top:4px">${T("pickDate")}</h2><div class="chips" id="dates">${S.start.dates.map(d => `<button class="chip ${d === S.date ? "on" : ""}" data-d="${d}">${d === S.start.today ? T("today") + " · " : ""}${dmy(d).slice(0, 5)}</button>`).join("")}</div>`,
      () => document.querySelectorAll("#dates .chip").forEach(b => b.onclick = () => { closeSheet(); if (b.dataset.d !== S.date) { S.date = b.dataset.d; openForm("fade"); } }));
  }

  let backFn = null, backReady = false;
  function backBtn(fn) { backFn = fn; applyBack(); }
  function applyBack() {
    if (!W || !W.BackButton) return;
    if (!backReady) { backReady = true; try { W.BackButton.onClick(() => (sheetOpen ? closeSheet() : backFn && backFn())); } catch (e) { /* nothing */ } }
    try { if (sheetOpen || backFn) W.BackButton.show(); else W.BackButton.hide(); } catch (e) { /* nothing */ }
  }

  function showMessage(text, retry) {
    S.screen = "msg"; backBtn(null); headEl.innerHTML = "";
    set(`<div class="card" style="margin-top:24px"><p>${esc(text)}</p></div>`, "fade");
    setDock(retry ? `<button class="btn go" id="go">${T("retry")}</button>` : "");
    if (retry) $("go").onclick = retry;
  }

  // ---------- the first screen: the facility is not chosen yet
  function pickScreen(first) {
    S.screen = "pick"; backBtn(null); headEl.innerHTML = ""; setDock("");
    const facs = S.start.facilities, many = facs.length > 1;
    set(`<div class="rise"><div class="hero"><span class="ic">${first ? "👋" : "🏥"}</span><h1>${first ? T("hello", { n: esc(S.start.name) }) : T("changeFac")}</h1><p>${T("pickHint")}</p></div>
      <div>${facsHtml(many && facs.length > 6)}</div></div>`, first ? "fade" : "back", "hello");
    bindFacs(id => { S.fid = id; openForm("fwd"); });
  }

  async function openForm(dir) {
    S.screen = "load"; backBtn(null); setDock(""); paintHead(false);
    view.innerHTML = `<div class="skel"><i></i><i></i><i></i></div>`;
    const r = await api("form", { facility_id: S.fid, date: S.date });
    if (!r.ok) { if (S.start.facilities.length > 1) { toast(r.error, "", "⚠️"); S.fid = 0; return pickScreen(false); } return showMessage(r.error, () => openForm(dir)); }
    S.form = r.data; S.errors = []; S.warnings = []; S.prefilled = ""; S.note = ""; S.reach = 0;
    if (S.form.exists && !S.form.can_edit) return showMessage(T("locked", { d: dmy(S.date), t: S.form.sent }), () => (S.start.facilities.length > 1 ? pickScreen(false) : location.reload()));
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
    recalc(); buildSteps(); S.step = 0; calcReach(); S.pinVia = !!(S.form.pin && S.form.pin.via_region);
    if (S.form.pin && S.form.pin.changed && S.form.pin.via_region) { toast(T("pinned"), T("pinnedSub"), "📌"); hap("ok"); }
    if (W) { try { W.enableClosingConfirmation(); } catch (e) { /* old client */ } }
    stepScreen(dir === "fade" ? "fade" : "fwd"); scheduleValidate();
  }
  function goStep(i, dir) { S.step = i; S.errors = []; S.warnings = []; if (i >= S.steps.length) summaryScreen(); else stepScreen(dir || "fwd"); scheduleValidate(); }

  // ---------- one field
  const depthOf = (q, codes) => { let d = 0, p = q.parent; while (p && codes.has(p)) { d++; p = (byCode(p) || {}).parent; } return d; };
  // the text under a question; for the ambulatory visits it names the figure they are a part of (people took them for a part of ALL visits)
  const hintOf = q => q.code === "visits_flu_amb" && has("visits_flu") ? T("ambHint", { f: isNum(V("visits_flu")) ? V("visits_flu") : "—" }) : (q.hint || "");
  function fieldHtml(q, depth) {
    const auto = isAuto(q), off = forcedZero(q), v = V(q.code), pv = S.form.prev[q.code], hasPrev = isNum(pv) && !!S.form.prev_date, fixed = auto || off;
    const chips = fixed ? "" : `<div class="qc">${hasPrev ? `<button type="button" data-q="${pv}">${T("yday")}: ${pv}</button>` : ""}${hasPrev && pv === 0 ? "" : `<button type="button" data-q="0">${T("zeroQ")}</button>`}</div>`;
    return `<div class="field ${depth ? "sub" : ""} ${auto ? "auto" : ""} ${off ? "off" : ""} ${isNum(v) ? "filled" : "empty"}" id="f-${q.code}"><div class="fl"><label for="i-${q.code}">${esc(q.name)}</label><span class="tick">✓</span></div>
      <div class="fi">${fixed ? "" : `<button type="button" class="stp" data-s="-1" data-c="${q.code}" tabindex="-1" aria-label="−1">−</button>`}<input id="i-${q.code}" data-c="${q.code}" type="text" inputmode="numeric" pattern="[0-9]*" autocomplete="off" enterkeyhint="next" ${fixed ? "readonly" : ""} value="${isNum(v) ? v : ""}" placeholder="${fixed ? "—" : "0"}">${fixed ? "" : `<button type="button" class="stp" data-s="1" data-c="${q.code}" tabindex="-1" aria-label="+1">+</button>`}</div>
      ${chips}<div class="delta" id="d-${q.code}"></div>${auto ? `<div class="hint">${T("auto")}</div>` : off ? `<div class="hint">${T("zero")}</div>` : hintOf(q) ? `<div class="hint">${esc(hintOf(q))}</div>` : ""}</div>`;
  }
  // the questions of a screen: «of them» questions are indented under their parent; a block with its own «of them» questions (the severity of the patients) is a card of its own
  function fieldsHtml(qs) {
    const codes = new Set(qs.map(q => q.code)); let html = "", open = false;
    for (const q of qs) {
      const d = depthOf(q, codes), block = d === 1 && SEV.some(s => s[0] === q.code) && qs.some(x => x.parent === q.code);
      if (open && d <= 1) { html += "</div>"; open = false; }
      if (block) { html += `<div class="blk tone-${q.code}">`; open = true; }
      html += fieldHtml(q, block ? 0 : d > 1 ? d - 1 : d);
    }
    return html + (open ? "</div>" : "");
  }

  function stepScreen(dir) {
    S.screen = "step";
    const st = S.steps[S.step], total = S.steps.length;
    backBtn(S.step > 0 ? () => goStep(S.step - 1, "back") : null);
    const banner = S.form.returned ? `<div class="msg warn">${T("returned", { w: esc(S.form.returned) })}</div>` : S.form.exists ? `<div class="msg info">${T("fixing", { d: dmy(S.date), t: esc(S.form.sent) })}</div>` : "";
    set(`<div class="hero"><span class="stp-no">${T("step", { a: S.step + 1, b: total })}</span><span class="ic">${ICON[st.grp]}</span><h1>${T("grp_" + st.grp)}</h1><p>${T("sub_" + st.grp)}</p></div>
      ${S.step === 0 ? banner + (S.prefilled ? `<div class="msg info">${T("prefill", { d: dmy(S.prefilled) })}</div>` : "") : ""}
      <div id="msgs"></div><div class="viz" id="viz"></div><div class="rise">${fieldsHtml(st.qs)}</div>`, dir, st.grp);
    setDock(`${S.step > 0 ? `<button class="btn ghost" id="bk">${T("back")}</button>` : ""}<button class="btn" id="nx"></button>`);
    paintHead(true);
    const bk = $("bk"); if (bk) bk.onclick = () => goStep(S.step - 1, "back");
    $("nx").onclick = next;
    st.qs.forEach(q => paintField(q.code));
    paintMessages(); paintDock(); paintViz();
    const first = view.querySelector(".field input:not([readonly])"); if (first && !isNum(V(first.dataset.c)) && !calm) setTimeout(() => first.focus({ preventScroll: true }), 420);
  }

  // events of the fields (one listener for the whole screen)
  view.addEventListener("input", e => {
    const i = e.target; if (!i.matches || !i.matches(".field input")) return;
    const code = i.dataset.c, digits = i.value.replace(/\D/g, "").slice(0, 7);
    S.values[code] = digits === "" ? null : parseInt(digits, 10);
    if (i.value !== digits) i.value = digits === "" ? "" : String(S.values[code]);
    changed();
  });
  view.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.matches && e.target.matches(".field input")) { e.preventDefault(); focusNext(e.target); } });
  view.addEventListener("focusin", e => { if (e.target.matches && e.target.matches(".field input")) setTimeout(() => { try { e.target.closest(".field").scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" }); } catch (x) { /* nothing */ } }, 280); });
  view.addEventListener("click", e => {
    const q = e.target.closest && e.target.closest(".qc button");
    if (q) { hap("select"); setValue(q.closest(".field").id.slice(2), +q.dataset.q); }
    const g = e.target.closest && e.target.closest(".sg"); if (g) { hap("select"); goStep(+g.dataset.s, "back"); }
  });
  let holdT = 0, holdI = 0;                                          // «+» and «−»: a tap changes by one, holding the button runs faster
  view.addEventListener("pointerdown", e => {
    const b = e.target.closest && e.target.closest(".stp"); if (!b) return;
    const code = b.dataset.c, d = +b.dataset.s; let n = 0;
    const once = () => { n++; bump(code, d * (n > 14 ? 5 : 1)); };
    hap("light"); once(); clearTimeout(holdT); clearInterval(holdI);
    holdT = setTimeout(() => { holdI = setInterval(once, 85); }, 420);
  });
  ["pointerup", "pointercancel", "pointerleave", "contextmenu"].forEach(ev => view.addEventListener(ev, () => { clearTimeout(holdT); clearInterval(holdI); }));
  function bump(code, d) { const cur = V(code); setValue(code, Math.max(0, Math.min(9999999, (isNum(cur) ? cur : 0) + d)), true); }
  function setValue(code, v, quiet) {
    S.values[code] = v; const el = $("i-" + code); if (el) el.value = String(v);
    const box = $("f-" + code); if (box && !calm && !quiet) { box.classList.remove("bump"); void box.offsetWidth; box.classList.add("bump"); }
    changed();
  }
  function changed() {
    recalc(); calcReach(); syncFields(); saveDraft(); S.steps[S.step].qs.forEach(q => paintField(q.code)); paintMessages(); paintDock(); paintViz(); paintProg(); scheduleValidate();
  }
  function focusNext(cur) {
    const all = [...view.querySelectorAll(".field input:not([readonly])")], i = all.indexOf(cur);
    if (i >= 0 && i < all.length - 1) all[i + 1].focus(); else { cur.blur(); const nx = $("nx"); if (nx) nx.click(); }
  }
  // the fields that depend on others (zero by the parent, counted by the page) follow without redrawing the screen
  function syncFields() {
    for (const q of S.steps[S.step].qs) {
      const el = $("i-" + q.code), box = $("f-" + q.code); if (!el || el === document.activeElement) continue;
      const v = V(q.code), off = forcedZero(q), nv = isNum(v) ? String(v) : "";
      if (el.value !== nv) { if (isAuto(q) && isNum(v)) roll(el, v, 450); else el.value = nv; }
      el.readOnly = isAuto(q) || off; box.classList.toggle("off", off);
      const h = box.querySelector(".hint");
      if (!isAuto(q)) { if (off) { if (h) h.textContent = T("zero"); else box.insertAdjacentHTML("beforeend", `<div class="hint">${T("zero")}</div>`); } else if (h) h.textContent = hintOf(q); else if (hintOf(q)) box.insertAdjacentHTML("beforeend", `<div class="hint">${esc(hintOf(q))}</div>`); }
    }
  }
  function paintField(code) {
    const box = $("f-" + code); if (!box) return;
    const v = V(code), pv = S.form.prev[code], d = $("d-" + code);
    box.classList.toggle("filled", isNum(v)); box.classList.toggle("empty", !isNum(v));
    box.classList.toggle("bad", (code === "visits_flu_amb" || code === "visits_flu") && localErrors().length > 0);
    if (d) {
      if (isNum(v) && isNum(pv) && S.form.prev_date && !isAuto(byCode(code))) { const x = v - pv; d.innerHTML = `${T("yday")}: <b>${pv}</b> · ${x === 0 ? T("sameAsY") : `<b>${x > 0 ? "▲ +" : "▼ "}${x}</b>`}`; } else d.innerHTML = "";
    }
  }
  function paintMessages() {
    const m = $("msgs"); if (!m) return;
    const errs = [...localErrors(), ...S.errors], html = (errs.length ? `<div class="msg err"><b>${T("errs")}</b>${errs.map(esc).join("<br>")}</div>` : "") + (S.warnings.length ? `<div class="msg warn"><b>${T("warns")}</b>${S.warnings.map(esc).join("<br>")}</div>` : "");
    if (m.dataset.h !== html) { m.dataset.h = html; m.innerHTML = html; }
  }
  function paintDock() {
    const nx = $("nx"); if (!nx || S.screen !== "step") return;
    const st = S.steps[S.step], last = S.step === S.steps.length - 1, miss = stepMissing(st), bad = S.errors.length || localErrors().length;
    nx.textContent = (last ? T("check") : T("next")) + (miss ? ` · ${T("more", { n: miss })}` : "");
    nx.classList.toggle("soft", !!(miss || bad)); nx.classList.toggle("go", !miss && !bad);
  }
  function next() {
    const st = S.steps[S.step], miss = st.qs.find(q => !isNum(V(q.code)));
    if (miss || S.errors.length || localErrors().length) {            // not blocked: the page shows what is missing and shakes it
      hap("warn");
      const box = miss ? $("f-" + miss.code) : $("msgs"); if (box) { box.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" }); if (miss && !calm) { box.classList.remove("shake"); void box.offsetWidth; box.classList.add("shake"); } if (miss) { const i = box.querySelector("input"); if (i && !i.readOnly) setTimeout(() => i.focus({ preventScroll: true }), 300); } }
      return;
    }
    hap("select"); goStep(S.step + 1, "fwd");
  }

  // ---------- the pictures that follow the figures
  const pct = (a, b) => (b > 0 ? Math.round(100 * a / b) : 0);
  const vizBuild = {
    beds: () => ({ k: "beds", html: `<div class="vz-t"><span>${T("vzFlu")}</span><b id="vz-a"></b></div><div class="meter"><i class="c1" id="vz-m"></i></div>`, apply() {
      const f = V("beds_flu"), t = V("beds_total"), ok = isNum(f) && isNum(t) && t > 0;
      if (ok) { $("vz-a").textContent = T("vzFluOf", { a: f, b: t, p: pct(f, t) }); $("vz-m").style.width = Math.min(100, pct(f, t)) + "%"; }
      return ok;
    } }),
    visits: () => ({ k: "visits", html: `<div class="vz-t"><span>${T("vzShare")}</span><b id="vz-a"></b></div><div class="meter"><i class="c1" id="vz-m"></i></div>
      <div id="vz-s" style="margin-top:14px"><div class="meter"><i class="c1" id="vz-m1"></i><i id="vz-m2" style="background:#f59e0b"></i></div><div class="legend"><span style="--c:var(--g1)">${T("vzAmb")}: <b id="vz-l1"></b></span><span style="--c:#f59e0b">${T("vzInp")}: <b id="vz-l2"></b></span></div></div>`, apply() {
      const v = V("visits"), f = V("visits_flu"), a = V("visits_flu_amb"), ok = isNum(v) && isNum(f) && v > 0;
      if (ok) { $("vz-a").textContent = T("vzFluOf", { a: f, b: v, p: pct(f, v) }); $("vz-m").style.width = Math.min(100, pct(f, v)) + "%"; }
      const sp = isNum(f) && isNum(a) && f > 0 && a <= f; $("vz-s").style.display = sp ? "" : "none";
      if (sp) { $("vz-m1").style.width = pct(a, f) + "%"; $("vz-m2").style.width = (100 - pct(a, f)) + "%"; $("vz-l1").textContent = a; $("vz-l2").textContent = f - a; }
      return ok || sp;
    } }),
    inpatients: () => ({ k: "inp", html: `<div class="gauge"><div class="ring"><svg viewBox="0 0 100 100" width="96" height="96"><circle class="bg" cx="50" cy="50" r="42"/><circle class="fg" id="vz-r" cx="50" cy="50" r="42"/></svg><div class="num" id="vz-p">—</div></div>
      <div class="txt"><b>${T("vzLoad")}</b><span id="vz-n"></span></div></div>
      <div id="vz-sv" style="margin-top:14px"><div class="meter" id="vz-sm"></div><div class="legend" id="vz-sl"></div></div>`, apply() {
      const L0 = V("beds_occupied"), fl = V("beds_flu"), okL = isNum(L0), okF = isNum(fl) && fl > 0;
      const p = okL && okF ? Math.round(100 * L0 / fl) : null, r = $("vz-r");
      r.style.strokeDashoffset = String(263.9 * (1 - Math.min(100, p || 0) / 100)); r.style.setProperty("--rc", p == null ? "var(--line)" : p > 100 ? "var(--bad)" : p >= 80 ? "var(--warn)" : "var(--g1)");
      $("vz-p").textContent = p == null ? "—" : p + "%"; $("vz-n").textContent = okL && okF ? T("vzLoadNote", { a: L0, b: fl }) : okL ? T("vzNoBeds") : "";
      const sev = SEV.filter(s => has(s[0])).map(s => [s[1], s[2], V(s[0]) || 0]), sum = sev.reduce((a, s) => a + s[2], 0), base = Math.max(okL ? L0 : 0, sum);
      $("vz-sv").style.display = okL && base > 0 ? "" : "none";
      if (okL && base > 0) {
        const rest = Math.max(0, L0 - sum), parts = [...sev, ["sevRest", "var(--line)", rest]];
        const m = $("vz-sm"); if (m.children.length !== parts.length) m.innerHTML = parts.map(() => `<i></i>`).join("");
        parts.forEach((s, i) => { m.children[i].style.background = s[1]; m.children[i].style.width = (100 * s[2] / base) + "%"; });
        $("vz-sl").innerHTML = parts.filter(s => s[2] > 0 || s[0] !== "sevRest").map(s => `<span style="--c:${s[1]}">${T(s[0])}: <b>${s[2]}</b></span>`).join("") + (sum > L0 ? `<span style="--c:var(--bad);color:var(--bad)">⚠ ${T("vzOver")}</span>` : "");
      }
      return okL || p != null;
    } }),
    outcome: () => ({ k: "out", html: `<div class="vz-t"><span id="vz-a"></span></div><div class="meter"><i class="c1" id="vz-m1"></i><i id="vz-m2" style="background:#16a36a"></i></div>`, apply() {
      const o = V("beds_occupied"), f = V("beds_vacant"), fl = V("beds_flu"), ok = isNum(o) && isNum(f) && isNum(fl) && Math.max(fl, o + f) > 0;
      if (ok) { const base = Math.max(fl, o + f); $("vz-a").textContent = T("vzOut", { a: o, b: f, c: o + f, d: fl }); $("vz-m1").style.width = (100 * o / base) + "%"; $("vz-m2").style.width = (100 * f / base) + "%"; }
      return ok;
    } }),
  };
  function paintViz() {
    const el = $("viz"); if (!el) return;
    const mk = vizBuild[S.steps[S.step].grp]; if (!mk) { el.style.display = "none"; return; }
    const b = mk();
    if (el.dataset.k !== b.k) { el.dataset.k = b.k; el.innerHTML = b.html; el.style.display = "none"; }
    const ok = b.apply();
    if (ok && el.style.display === "none") { el.style.display = ""; requestAnimationFrame(() => requestAnimationFrame(() => b.apply())); }    // the first draw grows from nothing
    else if (!ok) el.style.display = "none";
  }

  // ---------- the check before sending
  function summaryScreen() {
    S.screen = "summary"; S.step = S.steps.length - 1; backBtn(() => goStep(S.steps.length - 1, "back"));
    const f = V("visits_flu"), o = V("beds_occupied"), fl = V("beds_flu"), p = isNum(o) && isNum(fl) && fl > 0 ? Math.round(100 * o / fl) : null;
    const kp = [[has("visits_flu") && isNum(f) ? f : null, "kVisits", ""], [has("beds_occupied") && isNum(o) ? o : null, "kIn", ""], [p, "kLoad", "%"]].filter(k => k[0] != null);
    const sums = S.steps.map((st, i) => `<div class="sg g-${st.grp}" data-s="${i}"><div class="gh"><span>${ICON[st.grp]}</span>${T("grp_" + st.grp)}<span class="ed">✎ ${T("edit")}</span></div>
      ${st.qs.map(q => `<div class="r ${q.parent && has(q.parent) ? "s" : ""}"><span>${esc(q.name)}</span><b>${isNum(V(q.code)) ? V(q.code) : "—"}</b></div>`).join("")}</div>`).join("");
    const noteOn = S.start.note.enabled;
    set(`<div class="rise"><div class="hero"><span class="ic">📝</span><h1>${T("summary")}</h1><p>${esc(facName())} · ${dmy(S.date)}</p></div>
      ${kp.length ? `<div class="kpis">${kp.map(k => `<div class="kpi"><b data-to="${k[0]}" data-u="${k[2]}">0${k[2]}</b><small>${T(k[1])}</small></div>`).join("")}</div>` : `<div></div>`}
      <div id="msgs"></div><div>${sums}</div><p class="hint" style="text-align:center">${T("tapEdit")}</p>
      ${noteOn ? `<div class="card"><h3 style="margin:0 0 6px">${T("note")}</h3><p class="hint">${T("noteHint")}</p><textarea id="note" maxlength="${S.start.note.max}" placeholder="${esc(T("noteAdd"))}">${esc(S.note)}</textarea></div>` : ""}</div>`, "fwd", "sum");
    setDock(`<button class="btn ghost" id="bk">${T("edit")}</button><button class="btn go" id="nx">${T("send")}</button>`);
    paintHead(true);
    $("bk").onclick = () => goStep(0, "back");
    $("nx").onclick = submit;
    const n = $("note"); if (n) n.oninput = () => { S.note = n.value; };
    view.querySelectorAll(".kpi b").forEach(b => { const u = b.dataset.u || ""; if (calm) { b.textContent = b.dataset.to + u; return; } const to = +b.dataset.to, t0 = performance.now(); const tick = t => { const k = Math.min(1, (t - t0) / 900); b.textContent = Math.round(to * (1 - Math.pow(1 - k, 3))) + u; if (k < 1) requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
    S.errors = []; paintMessages();
  }

  async function submit() {
    if (S.sending) return;
    S.sending = true; const nx = $("nx"); nx.disabled = true; nx.textContent = T("sending");
    const vals = {}; for (const [k, v] of Object.entries(S.values)) if (isNum(v)) vals[k] = v;
    const r = await api("submit", { facility_id: S.fid, date: S.date, values: vals, note: S.note });
    S.sending = false;
    if (!r.ok) { hap("err"); S.errors = (r.details && r.details.errors) || [r.error]; S.warnings = []; nx.disabled = false; nx.textContent = T("send"); paintMessages(); window.scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }); return; }
    dropDraft(); doneScreen(r.data);
  }

  function doneScreen(d) {
    S.screen = "done"; backBtn(null); headEl.innerHTML = "";
    if (W) { try { W.disableClosingConfirmation(); } catch (e) { /* old client */ } }
    hap("ok"); confetti();
    const more = S.start.dates.length > 1 || S.start.facilities.length > 1;
    set(`<div class="done"><svg class="checkc" viewBox="0 0 112 112"><circle cx="56" cy="56" r="48"/><path d="M34 58l16 16 29-33"/></svg><h1>${T(d.created ? "saved" : "savedFix")}</h1><p>${esc(d.facility)} · ${dmy(d.date)}</p><p class="hint">${T("thanks")} · ${T("ver", { n: d.version })}</p>
      ${d.late ? `<div class="msg warn">${T("late")}</div>` : ""}${d.note_sent ? `<div class="msg info">${T("noteSent")}</div>` : ""}
      ${S.pinVia ? `<div class="pinned"><span class="em">📌</span><div><b>${T("pinnedCard")}</b><span class="hint">${T("pinnedCardSub")}</span></div></div>` : ""}</div>`, "fade", "done");
    setDock(`${more ? `<button class="btn ghost" id="ag" style="flex:0 0 46%;font-size:14px">${T("again")}</button>` : ""}<button class="btn" id="cl">${T("close")}</button>`);
    $("cl").onclick = () => (W ? W.close() : location.reload());
    const ag = $("ag"); if (ag) ag.onclick = () => { hap("select"); S.start.facilities.length > 1 ? pickScreen(false) : openDateSheet(); };
  }

  async function boot() {
    if (!INIT) return showMessage(T("outside"));
    const r = await api("start", {});
    if (!r.ok) return showMessage(r.error, boot);
    S.start = r.data; L = S.start.lang === "uz" ? "uz" : "ru"; document.documentElement.lang = L;
    S.date = S.start.today;
    if (!S.start.facilities.length) return showMessage(T("noFac"));
    S.fid = S.start.facilities.some(f => f.id === S.start.current) ? S.start.current : 0;      // the facility of the person is opened at once
    if (S.fid) return openForm("fade");
    pickScreen(true);
  }
  boot();
})();
