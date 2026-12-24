// The Web App of the daily report (opens inside Telegram). A block of questions per screen, one question open at a time; above them the living hospital (scene.js) shows what the question is about.
// A question that has nothing to ask (no beds — nobody lies on them) is 0 by itself; the server checks everything again (the same rules as the chat of the bot).
// The facility the person reports for is remembered by the server: the page opens it at once, the person may change it.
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
  const topEl = $("top"), stripEl = $("strip");
  const dark = () => (W && W.colorScheme && W.initData ? W.colorScheme === "dark" : matchMedia("(prefers-color-scheme:dark)").matches);
  const calm = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  const TX = {
    ru: {
      outside: "Откройте эту страницу из бота: кнопка «Отправить сводку».", noFac: "За вашим номером не закреплено ни одного учреждения. Обратитесь к администратору.", retry: "Повторить",
      hello: "Здравствуйте, {n}", pickHint: "Выберите учреждение. Оно закрепится за вами: в следующий раз страница откроется сразу на нём, а напоминания придут только по нему.", search: "Найти учреждение",
      pickFac: "Учреждение", changeFac: "Сменить учреждение", pickDate: "Отчёт за", next: "Далее", back: "Назад", check: "Проверить", send: "Отправить", sending: "Отправляем…", more: "ещё {n}",
      summary: "Проверьте и отправьте", edit: "Исправить", fixing: "Отчёт за {d} уже отправлен ({t}). Можно исправить числа и отправить снова.",
      locked: "Отчёт за {d} уже отправлен ({t}), исправить его самостоятельно нельзя. Обратитесь к администратору.", returned: "Отчёт возвращён на исправление: {w}",
      sameAsY: "без изменений", zeroQ: "Нет (0)",
      errs: "Проверьте числа", warns: "Обратите внимание", saved: "Отчёт отправлен", savedFix: "Исправления отправлены", thanks: "Спасибо! Данные учтены.", late: "Отчёт принят с опозданием.", close: "Закрыть", again: "Отправить за другой день или учреждение",
      note: "Сообщение для Министерства", noteHint: "Необязательно. Конфиденциально: видит только Министерство.", noteAdd: "Добавить сообщение", noteSent: "Сообщение для Министерства отправлено.",
      pinned: "Учреждение закреплено за вами", pinnedSub: "Напоминания о сводке придут только по нему.", pinnedCard: "Это учреждение закреплено за вами", pinnedCardSub: "В следующий раз страница откроется на нём сразу, а напоминания о несданной сводке придут только по нему. Сменить можно вверху страницы.",
      fill: "Заполните все поля", ver: "версия {n}", net: "Нет связи. Проверьте интернет и повторите.",
     
     
     
      grp_other: "Дополнительно",
     
      today: "сегодня", yesterday: "вчера", step: "Блок {a} из {b}", zero: "0, спрашивать нечего", tapEdit: "Нажмите на раздел, чтобы исправить",
      grp_beds: "Койки больницы", grp_visits: "Обращения за день", grp_children: "Детские отделения", grp_icu: "Детская реанимация", grp_pregnant: "Беременные: только грипп и ОРВИ",
      flow: "{d}, <b>весь день 00:00–24:00</b>", stock: "{d}, <b>ровно в 24:00</b>", fixed: "Койки спрашиваем один раз, потом они подставляются сами",
      kept: "Койки взяты из отчёта за {d}. Если что-то изменилось, откройте первый блок.", month: "Новый месяц: проверьте, не изменилось ли число коек.", partKept: "Часть коек подставлена из отчёта за {d}. Проверьте их.",
      whoCount: "Кого считать?", whatCount: "Что считать?", before: "в прошлом отчёте", up: "больше на {n}", down: "меньше на {n}", same: "столько же",
      fLoad: "Соматические койки заняты", fIcu: "Детская реанимация занята", fFlu: "Грипп и ОРВИ среди обращений", fHeavy: "Тяжёлые, крайне тяжёлые и в реанимации", fLeft: "Выбыло соматических детей за сутки", fExt: "Крайне тяжёлые вне реанимации", of: "{a} из {b}",
    },
    uz: {
      outside: "Bu sahifani botdan oching: «Hisobot yuborish» tugmasi.", noFac: "Raqamingizga birorta ham muassasa biriktirilmagan. Administratorga murojaat qiling.", retry: "Qayta urinish",
      hello: "Assalomu alaykum, {n}", pickHint: "Muassasani tanlang. U sizga biriktiriladi: keyingi safar sahifa darhol shu muassasada ochiladi, eslatmalar ham faqat shu muassasa bo‘yicha keladi.", search: "Muassasani qidirish",
      pickFac: "Muassasa", changeFac: "Muassasani almashtirish", pickDate: "Hisobot sanasi", next: "Keyingisi", back: "Orqaga", check: "Tekshirish", send: "Yuborish", sending: "Yuborilmoqda…", more: "yana {n} ta",
      summary: "Tekshiring va yuboring", edit: "Tuzatish", fixing: "{d} uchun hisobot allaqachon yuborilgan ({t}). Sonlarni tuzatib, qayta yuborishingiz mumkin.",
      locked: "{d} uchun hisobot allaqachon yuborilgan ({t}), uni o‘zingiz tuzata olmaysiz. Administratorga murojaat qiling.", returned: "Hisobot tuzatish uchun qaytarilgan: {w}",
      sameAsY: "o‘zgarmagan", zeroQ: "Yo‘q (0)",
      errs: "Sonlarni tekshiring", warns: "Diqqat qiling", saved: "Hisobot yuborildi", savedFix: "Tuzatishlar yuborildi", thanks: "Rahmat! Ma’lumotlar hisobga olindi.", late: "Hisobot kechikib qabul qilindi.", close: "Yopish", again: "Boshqa kun yoki muassasa uchun yuborish",
      note: "Vazirlikka xabar", noteHint: "Majburiy emas. Maxfiy: faqat Vazirlik ko‘radi.", noteAdd: "Xabar qo‘shish", noteSent: "Vazirlikka xabar yuborildi.",
      pinned: "Muassasa sizga biriktirildi", pinnedSub: "Hisobot haqidagi eslatmalar faqat shu muassasa bo‘yicha keladi.", pinnedCard: "Bu muassasa sizga biriktirildi", pinnedCardSub: "Keyingi safar sahifa darhol shu muassasada ochiladi, topshirilmagan hisobot haqidagi eslatmalar ham faqat shu muassasa bo‘yicha keladi. Sahifaning yuqorisidan almashtirish mumkin.",
      fill: "Barcha maydonlarni to‘ldiring", ver: "{n}-versiya", net: "Aloqa yo‘q. Internetni tekshirib, qayta urining.",
     
     
     
      grp_other: "Qo‘shimcha",
     
      today: "bugun", yesterday: "kecha", step: "{a}-blok / {b}", zero: "0, so‘raladigan narsa yo‘q", tapEdit: "Tuzatish uchun bo‘limni bosing",
      grp_beds: "Shifoxona o‘rinlari", grp_visits: "Kun davomidagi murojaatlar", grp_children: "Bolalar bo‘limlari", grp_icu: "Bolalar reanimatsiyasi", grp_pregnant: "Homiladorlar: faqat gripp va ORVI",
      flow: "{d}, <b>butun kun 00:00–24:00</b>", stock: "{d}, <b>soat 24:00 da</b>", fixed: "O‘rinlar bir marta so‘raladi, keyin o‘zi qo‘yiladi",
      kept: "O‘rinlar {d} dagi hisobotdan olindi. Biror narsa o‘zgargan bo‘lsa, birinchi blokni oching.", month: "Yangi oy: o‘rinlar soni o‘zgarmaganini tekshiring.", partKept: "O‘rinlarning bir qismi {d} dagi hisobotdan qo‘yildi. Ularni tekshiring.",
      whoCount: "Kim hisoblanadi?", whatCount: "Nima hisoblanadi?", before: "oldingi hisobotda", up: "{n} ta ko‘p", down: "{n} ta kam", same: "o‘zgarmagan",
      fLoad: "Somatik o‘rinlar bandligi", fIcu: "Bolalar reanimatsiyasi bandligi", fFlu: "Murojaatlar ichida gripp va ORVI", fHeavy: "Og‘ir, o‘ta og‘ir va reanimatsiyadagilar", fLeft: "Bir kunda chiqib ketgan somatik bolalar", fExt: "O‘ta og‘ir, reanimatsiyadan tashqarida", of: "{b} tadan {a}",
    },
  };
  let L = "ru";
  const T = (k, o) => String((TX[L][k] ?? TX.ru[k] ?? k)).replace(/\{(\w+)\}/g, (_, n) => (o && o[n] != null ? o[n] : ""));
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const dmy = d => d ? d.split("-").reverse().join(".") : "";
  const ICON = { beds: "🛏", visits: "🩺", children: "🧒", icu: "🫀", pregnant: "🤰", other: "➕" };

  const S = { start: null, fid: 0, date: "", form: null, values: {}, steps: [], step: 0, act: "", reach: 0, errors: [], warnings: [], prefilled: "", zeroed: {}, note: "", sending: false, screen: "load", pinVia: false };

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
  const V = c => S.values[c];
  // nothing to ask: every answer it depends on is 0 (the list comes from the server, the chat of the bot follows the same one)
  const isZero = q => q.zero.length > 0 && q.zero.every(c => V(c) === 0);
  // the questions speak about «yesterday»; for an earlier day the date itself stands there
  const when = text => (S.date === S.start.yesterday ? text : text.replace(L === "uz" ? /\bkecha\b/i : /(^|[^а-яё])вчера(?![а-яё])/i, (m, p) => (L === "uz" ? "" : p) + dmy(S.date).slice(0, 5)));
  const dayName = () => (S.date === S.start.yesterday ? T("yesterday") : S.date === S.start.today ? T("today") : dmy(S.date).slice(0, 5));

  function recalc() {
    for (const q of Q()) {
      if (isZero(q)) { S.values[q.code] = 0; S.zeroed[q.code] = true; }
      else if (S.zeroed[q.code]) { S.zeroed[q.code] = false; S.values[q.code] = null; }      // it was 0 only because of another answer, which has been corrected: asked again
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
  function calcReach() { let i = 0; while (i < S.steps.length && !stepMissing(S.steps[i])) i++; S.reach = Math.max(S.reach, i); }

  // ---------- validation by the server (debounced): the rules are data on the site, so the page does not repeat them
  let vt = 0, vseq = 0, stale = false;                                // stale: a number has changed since the last answer
  function scheduleValidate() { clearTimeout(vt); stale = true; vt = setTimeout(validateNow, 350); }
  async function validateNow() {
    clearTimeout(vt); const seq = ++vseq, r = await api("validate", { facility_id: S.fid, date: S.date, values: scoped() });
    if (seq !== vseq) return;
    stale = false; S.errors = r.ok ? r.data.errors || [] : []; S.warnings = r.ok ? r.data.warnings || [] : [];      // no connection: an old error must not hold the person, the server checks everything again when the report is sent
    paintMessages(); paintDock();
  }

  // ---------- frame: screens, header, dock, sheets
  const facName = () => (S.start.facilities.find(f => f.id === S.fid) || {}).name || "";
  const set = (html, dir, grp) => {
    document.body.className = "g-" + (grp || "hello") + (dark() ? " dark" : ""); if (S.screen !== "step" && S.screen !== "summary") { topEl.hidden = true; Scene.hide(); }
    view.innerHTML = `<div class="view ${dir === "back" ? "back" : dir === "fade" ? "fade" : ""}">${html}</div>`; window.scrollTo(0, 0);
  };
  const setDock = html => { dockEl.innerHTML = html ? `<div class="in">${html}</div>` : ""; };

  function paintHead(withProgress) {
    if (!S.start || !S.fid) { headEl.innerHTML = ""; return; }
    const facs = S.start.facilities.length > 1, dts = S.start.dates.length > 1;
    headEl.innerHTML = `<div class="in"><div class="ctx"><button class="pill fac ${facs ? "" : "fix"}" id="pf"><span>🏥</span><b>${esc(facName())}</b>${facs ? `<span class="chev">▼</span>` : ""}</button>
      <button class="pill ${dts ? "" : "fix"}" id="pd"><span>📅</span><b>${dayName()}${S.date === S.start.yesterday ? ", " + dmy(S.date).slice(0, 5) : ""}</b>${dts ? `<span class="chev">▼</span>` : ""}</button></div>
      ${withProgress ? `<div class="prog" id="pg">${Array.from({ length: S.steps.length + 1 }, (_, i) => `<i data-i="${i}"></i>`).join("")}</div>` : ""}</div>`;
    if (facs) $("pf").onclick = openFacSheet;
    if (dts) $("pd").onclick = openDateSheet;
    const pg = $("pg"); if (pg) pg.onclick = e => { const i = e.target.closest("i[data-i]"); if (i && i.classList.contains("on")) goStep(+i.dataset.i, +i.dataset.i < S.step ? "back" : "fwd"); };
    paintProg(); document.documentElement.style.setProperty("--hh", headEl.offsetHeight + "px");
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
    openSheet(`<h2 style="margin-top:4px">${T("pickDate")}</h2><div class="chips" id="dates">${S.start.dates.map(d => `<button class="chip ${d === S.date ? "on" : ""}" data-d="${d}">${d === S.start.yesterday ? T("yesterday") + " · " : d === S.start.today ? T("today") + " · " : ""}${dmy(d).slice(0, 5)}</button>`).join("")}</div>`,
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
    S.form = r.data; S.errors = []; S.warnings = []; S.prefilled = ""; S.note = ""; S.reach = 0; S.zeroed = {};
    if (S.form.exists && !S.form.can_edit) return showMessage(T("locked", { d: dmy(S.date), t: S.form.sent }), () => (S.start.facilities.length > 1 ? pickScreen(false) : location.reload()));
    S.values = {};
    for (const q of Q()) S.values[q.code] = null;
    if (S.form.exists) Object.assign(S.values, S.form.values);
    else {
      const draft = loadDraft();
      if (draft) Object.assign(S.values, draft);
      else for (const c of S.start.passport) if (has(c) && isNum((S.form.beds_date ? S.form.beds : S.form.prev)[c])) S.values[c] = (S.form.beds_date ? S.form.beds : S.form.prev)[c];      // the beds are asked once
    }
    const beds = S.start.passport.filter(has), full = beds.length > 0 && beds.every(c => isNum(S.values[c]));
    recalc(); buildSteps(); calcReach();
    S.first0 = S.step = !S.form.exists && full && S.form.beds_date && !S.form.beds_check && S.steps[0].grp === "beds" ? 1 : 0;                  // the beds are known: straight to the questions of the day
    S.prefilled = S.form.exists ? "" : S.step ? T("kept", { d: dmy(S.form.beds_date) }) : S.form.beds_check ? T("month") : beds.some(c => isNum(S.values[c])) && S.form.prev_date ? T("partKept", { d: dmy(S.form.prev_date) }) : ""; S.pinVia = !!(S.form.pin && S.form.pin.via_region);
    if (S.form.pin && S.form.pin.changed && S.form.pin.via_region) { toast(T("pinned"), T("pinnedSub"), "📌"); hap("ok"); }
    if (W) { try { W.enableClosingConfirmation(); } catch (e) { /* old client */ } }
    stepScreen(dir === "fade" ? "fade" : "fwd"); scheduleValidate();
  }
  function goStep(i, dir) { S.step = i; S.act = ""; S.errors = []; S.warnings = []; if (i >= S.steps.length) summaryScreen(); else stepScreen(dir || "fwd"); scheduleValidate(); }

  // ---------- one question: a line with its answer; the open one has its full text, the field and the rule of who is counted
  const ruleHtml = q => (q.hint ? `<div class="rule">${q.hint.split("\n").map(l => { const y = l.startsWith("✅"), n = l.startsWith("❌"); return y || n ? `<div><span class="${y ? "y" : "n"}">${y ? "✓" : "✕"}</span><span>${esc(l.replace(/^(✅|❌)\s*/u, ""))}</span></div>` : `<div><span></span><span>${esc(l)}</span></div>`; }).join("")}</div>` : "");
  function qHtml(q, no) {
    const v = V(q.code);
    return `<section class="q ${q.parent && has(q.parent) ? "sub" : ""}" id="f-${q.code}"><button type="button" class="qh" data-open="${q.code}"><span class="no">${no}</span><span class="nm"></span><span class="val"></span></button>
      <div class="qb"><div class="fi"><button type="button" class="stp" data-s="-1" data-c="${q.code}" tabindex="-1" aria-label="−1">−</button><input id="i-${q.code}" data-c="${q.code}" type="text" inputmode="numeric" pattern="[0-9]*" autocomplete="off" enterkeyhint="next" aria-label="${esc(when(q.name))}" value="${isNum(v) ? v : ""}" placeholder="0"><button type="button" class="stp" data-s="1" data-c="${q.code}" tabindex="-1" aria-label="+1">+</button><button type="button" class="nx2">${T("next")} ›</button></div>
      <div class="qc"><button type="button" data-q="0">${T("zeroQ")}</button></div><div class="delta" id="d-${q.code}"></div>${ruleHtml(q)}</div></section>`;
  }

  function stepScreen(dir) {
    S.screen = "step";
    const st = S.steps[S.step], total = S.steps.length, first = Q().filter(q => !S.start.passport.includes(q.code));
    backBtn(S.step > 0 ? () => goStep(S.step - 1, "back") : null);
    const banner = S.form.returned ? `<div class="msg warn">${T("returned", { w: esc(S.form.returned) })}</div>` : S.form.exists ? `<div class="msg info">${T("fixing", { d: dmy(S.date), t: esc(S.form.sent) })}</div>` : "";
    const notes = S.step === S.first0 ? banner + (S.prefilled ? `<div class="msg info">${esc(S.prefilled)}</div>` : "") : "";
    set(`<div class="row-t"><h1>${T("grp_" + st.grp)}</h1><span class="hint">${T("step", { a: S.step + 1, b: total })}</span></div>${notes}<div id="msgs"></div><div>${st.qs.map((q, i) => qHtml(q, st.grp === "beds" ? i + 1 : first.indexOf(q) + 1)).join("")}</div>`, dir, st.grp);
    setDock(`${S.step > 0 ? `<button class="btn ghost" id="bk">${T("back")}</button>` : ""}<button class="btn" id="nx"></button>`);
    paintHead(true); topEl.hidden = false; topEl.classList.remove("free");
    const bk = $("bk"); if (bk) bk.onclick = () => goStep(S.step - 1, "back");
    $("nx").onclick = next;
    const ask = st.qs.filter(q => !isZero(q)), open = ask.find(q => !isNum(V(q.code))) || (dir === "back" ? ask[ask.length - 1] : ask[0]);
    paintMessages(); openQ(open ? open.code : "", false); paintDock();
  }
  // opens one question: its text and field, the camera of the hospital, the line about the time it asks about
  function openQ(code, focus) {
    S.act = code; const st = S.steps[S.step], q = byCode(code);
    st.qs.forEach(x => paintField(x.code));
    if (!q) { topEl.hidden = true; return; }
    placeMsgs();
    Scene.show(code, S.values); paintStrip(q);
    const i = $("i-" + code), f = $("f-" + code);
    if (focus && i) i.focus({ preventScroll: true });
    if (focus && f) setTimeout(() => reveal(f), 60);
  }
  // the keyboard takes half of the screen: while a number is typed on a phone the header and the dock are away and the hospital is low, so the question, the field and «next» are all seen
  const vv = window.visualViewport, seenH = () => (vv ? vv.height : window.innerHeight), touch = matchMedia("(pointer:coarse)");
  let fullH = seenH(), fullW = window.innerWidth, wasUp = false;
  function keyboard() {
    if (window.innerWidth !== fullW) { fullW = window.innerWidth; fullH = seenH(); }                       // turned on its side
    fullH = Math.max(fullH, seenH());
    const el = document.activeElement, typing = touch.matches && S.screen === "step" && !!el && el.matches(".q input");
    if (!typing) wasUp = false; else if (seenH() < fullH - 120) wasUp = true;
    const on = typing && !(wasUp && seenH() > fullH - 60);                                                 // closed by the «back» of the phone: the field is still active, but the whole screen is free again
    const root = document.documentElement; root.style.setProperty("--vt", (on && vv ? Math.max(0, Math.round(vv.offsetTop)) : 0) + "px");      // an iPhone moves the page under the keyboard instead of making it shorter
    if (root.classList.contains("kb") === on) return;
    root.classList.toggle("kb", on); root.style.setProperty("--hh", headEl.offsetHeight + "px"); Scene.compact(on);
    if (on) { const f = el.closest(".q"); requestAnimationFrame(() => reveal(f)); }
  }
  if (vv) { vv.addEventListener("resize", keyboard); vv.addEventListener("scroll", keyboard); } else window.addEventListener("resize", keyboard);
  const reveal = el => { const top = topEl.getBoundingClientRect().bottom, r = el.getBoundingClientRect(); if (r.top < top + 6 || r.top > top + (document.documentElement.classList.contains("kb") ? 16 : 90)) window.scrollBy({ top: r.top - top - 8, behavior: calm ? "auto" : "smooth" }); };   // right under the hospital: with the keyboard open there is no other room
  function paintStrip(q) {
    stripEl.classList.toggle("bad", S.errors.length > 0);
    if (S.errors.length) { stripEl.innerHTML = `<span>⚠️</span><span>${esc(S.errors[0])}</span>`; return; }              // with the keyboard open only this line and the field are seen
    const day = `<svg class="clock ${q.flow ? "day" : ""}" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M12 12V7"/><path class="m" d="M12 12V5"/></svg>`;
    stripEl.innerHTML = S.start.passport.includes(q.code) ? `<span>🛏</span><span>${T("fixed")}</span>` : ICON[q.grp] ? day + `<span>${T(q.flow ? "flow" : "stock", { d: dayName() })}</span>` : "";
    if (Scene.has(q.code)) { stripEl.insertAdjacentHTML("beforeend", `<button type="button" class="who">${T(q.grp === "beds" || q.code === "beds_reserve" ? "whatCount" : "whoCount")}</button>`); stripEl.querySelector(".who").onclick = () => { hap("select"); Scene.tell(); }; }
  }

  // events of the fields (one listener for the whole screen)
  view.addEventListener("input", e => {
    const i = e.target; if (!i.matches || !i.matches(".q input")) return;
    const code = i.dataset.c, digits = i.value.replace(/\D/g, "").slice(0, 7);
    S.values[code] = digits === "" ? null : parseInt(digits, 10);
    if (i.value !== digits) i.value = digits === "" ? "" : String(S.values[code]);
    changed();
  });
  view.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.matches && e.target.matches(".q input")) { e.preventDefault(); next(); } });
  view.addEventListener("focusout", () => setTimeout(keyboard, 120));
  view.addEventListener("pointerdown", e => { if (e.target.closest && e.target.closest(".nx2")) e.preventDefault(); });          // the field keeps the focus: the keyboard does not jump between two questions
  view.addEventListener("mousedown", e => { if (e.target.closest && e.target.closest(".nx2")) e.preventDefault(); });
  view.addEventListener("focusin", e => { if (e.target.matches && e.target.matches(".q input")) keyboard();      // not for a button: the page would move under the finger and the tap would be lost
    if (e.target.matches && e.target.matches(".q input") && e.target.value) { const i = e.target; setTimeout(() => { if (document.activeElement === i) i.setSelectionRange(0, i.value.length); }, 30); }      // a new number replaces the old one: 50 over 500 must not become 50050
    if (e.target.matches && e.target.matches(".q input")) setTimeout(() => { const f = e.target.closest(".q"); if (f) reveal(f); }, 320); });      // after the keyboard has come up
  view.addEventListener("click", e => {
    const q = e.target.closest && e.target.closest(".qc button");
    if (q) { hap("select"); setValue(q.closest(".q").id.slice(2), +q.dataset.q); }
    if (e.target.closest && e.target.closest(".nx2")) return next();
    const o = e.target.closest && e.target.closest("[data-open]"); if (o && o.dataset.open !== S.act && !isZero(byCode(o.dataset.open))) { hap("select"); openQ(o.dataset.open, true); }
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
    recalc(); calcReach(); saveDraft(); S.steps[S.step].qs.forEach(q => paintField(q.code)); paintMessages(); paintDock(); paintProg(); Scene.update(S.values); scheduleValidate();
  }
  function paintField(code) {
    const box = $("f-" + code), q = byCode(code); if (!box) return;
    const v = V(code), pv = S.form.prev[code], d = $("d-" + code), off = isZero(q), act = S.act === code, el = $("i-" + code);
    box.classList.toggle("filled", isNum(v)); box.classList.toggle("act", act); box.classList.toggle("off", off);
    box.querySelector(".nm").textContent = act || !q.short ? when(q.name) : q.short;
    box.querySelector(".val").textContent = off ? T("zero") : isNum(v) ? v.toLocaleString("ru-RU") : ""; box.querySelector(".val").classList.toggle("hint", off);
    if (el !== document.activeElement && el.value !== (isNum(v) ? String(v) : "")) el.value = isNum(v) ? v : "";
    const x = isNum(v) && isNum(pv) && S.form.prev_date ? v - pv : null;                 // compared only after the answer: a number offered in advance is copied, not counted
    d.innerHTML = x == null ? "" : `${T("before")}: <b>${pv}</b> · ${x === 0 ? T("same") : T(x > 0 ? "up" : "down", { n: Math.abs(x) })}`;
  }
  // an error stands right under the number that was typed; a mere remark (often about an earlier question) after the rule, so it does not push away who is counted
  function placeMsgs() {
    const m = $("msgs"), d = $("d-" + S.act); if (!m || !d) return;
    if (S.errors.length) { if (d.nextElementSibling !== m) d.after(m); } else if (d.parentNode.lastElementChild !== m) d.parentNode.append(m);
  }
  function paintMessages() {
    const m = $("msgs"); if (!m) return;
    const errs = S.errors, html = (errs.length ? `<div class="msg err"><b>${T("errs")}</b>${errs.map(esc).join("<br>")}</div>` : "") + (S.warnings.length ? `<div class="msg warn"><b>${T("warns")}</b>${S.warnings.map(esc).join("<br>")}</div>` : "");
    if (m.dataset.h !== html) { m.dataset.h = html; m.innerHTML = html; }
    const q = S.screen === "step" && byCode(S.act); if (q) { placeMsgs(); paintStrip(q); }
  }
  // the question to go to after the open one: the next empty one, else the first empty one of the block, else null (the block is done)
  function after() {
    const qs = S.steps[S.step].qs.filter(q => !isZero(q)), i = qs.findIndex(q => q.code === S.act), empty = q => !isNum(V(q.code));
    return qs.slice(i + 1).find(empty) || qs.slice(0, Math.max(i, 0)).find(empty) || null;
  }
  function paintDock() {
    const nx = $("nx"); if (!nx || S.screen !== "step") return;
    const st = S.steps[S.step], last = S.step === S.steps.length - 1, miss = stepMissing(st), here = !isNum(V(S.act)), bad = S.errors.length > 0;
    nx.textContent = !miss && last ? T("check") : T("next") + (miss ? ` · ${T("more", { n: miss })}` : "");
    nx.classList.toggle("soft", here || bad); nx.classList.toggle("go", !miss && !bad);
  }
  const shake = el => { if (!el || calm) return; el.classList.remove("shake"); void el.offsetWidth; el.classList.add("shake"); };
  let asking = false;
  async function next() {
    if (asking) return;
    if (S.errors.length && stale) {                                    // the number has just been corrected: ask again before stopping at the old error
      const act = S.act, step = S.step; asking = true; try { await validateNow(); } finally { asking = false; }
      if (S.act !== act || S.step !== step || S.screen !== "step") return;
    }
    if (!isNum(V(S.act)) && S.act) { hap("warn"); const i = $("i-" + S.act); shake($("f-" + S.act)); if (i) i.focus({ preventScroll: true }); return; }
    if (S.errors.length) { hap("warn"); if (document.documentElement.classList.contains("kb")) { shake(stripEl); const i = $("i-" + S.act); if (i) i.setSelectionRange(0, i.value.length); } else { $("msgs").scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" }); shake($("msgs")); } return; }        // a contradiction is stopped at the question where it appeared, not at the end of the block
    const q = after();
    if (q) { hap("light"); return openQ(q.code, true); }
    hap("select"); if (document.activeElement) document.activeElement.blur(); goStep(S.step + 1, "fwd");
  }

  // the figures the hospital does not have to count: shown to the person at the end, so a wrong number is seen at once
  function factsHtml() {
    const n = c => V(c) || 0, p = (a, b) => (b > 0 ? Math.round(100 * a / b) : null), beds = n("beds_som") + n("beds_reserve"), kids = n("som_now") + n("icu_som"), pv = S.form.prev, prevDay = S.form.prev_date && Date.parse(S.date) - Date.parse(S.form.prev_date) === 864e5;
    const row = (label, val, share, col, bad) => `<div class="fact ${bad ? "bad" : ""}"><div class="t"><span>${label}</span><b>${val}</b></div>${share == null ? "" : `<div class="meter"><i style="width:${Math.min(100, share)}%;--mc:${col}"></i></div>`}</div>`;
    const load = x => (x > 100 ? "var(--bad)" : x >= 85 ? "var(--warn)" : "var(--ok)"), out = [];
    const f = p(n("visits_flu"), n("visits")), a = p(n("som_now"), beds), b = p(n("icu_now"), n("beds_icu_ch")), h = n("som_severe") + n("som_extreme") + n("icu_som");
    if (has("visits_flu") && f != null) out.push(row(T("fFlu"), f + "%", f, "#f59e0b"));
    if (has("som_now") && a != null) out.push(row(T("fLoad"), `${a}% · ${T("of", { a: n("som_now"), b: beds })}`, a, load(a)));
    if (has("icu_now") && b != null) out.push(row(T("fIcu"), `${b}% · ${T("of", { a: n("icu_now"), b: n("beds_icu_ch") })}`, b, load(b)));
    if (has("som_now") && kids) out.push(row(T("fHeavy"), T("of", { a: h, b: kids })));
    if (prevDay && isNum(pv.som_now) && isNum(pv.icu_som) && isNum(V("som_new"))) { const left = pv.som_now + pv.icu_som + n("som_new") - kids; out.push(row(T("fLeft"), left, null, "", left < 0)); }
    if (n("som_extreme")) out.push(row(T("fExt"), n("som_extreme"), null, "", true));
    return out.length ? `<div class="facts">${out.join("")}</div>` : "";
  }

  // ---------- the check before sending
  function summaryScreen() {
    S.screen = "summary"; S.step = S.steps.length - 1; backBtn(() => goStep(S.steps.length - 1, "back"));
    const sums = S.steps.map((st, i) => `<div class="sg g-${st.grp}" data-s="${i}"><div class="gh"><span>${ICON[st.grp]}</span>${T("grp_" + st.grp)}<span class="ed">✎ ${T("edit")}</span></div>
      ${st.qs.map(q => `<div class="r ${q.parent && has(q.parent) ? "s" : ""}"><span>${esc(q.short || q.name)}</span><b>${isNum(V(q.code)) ? V(q.code) : "—"}</b></div>`).join("")}</div>`).join("");
    const noteOn = S.start.note.enabled;
    set(`<div class="rise"><div class="row-t"><h1>${T("summary")}</h1><span class="hint">${dayName()}</span></div><p class="hint">${esc(facName())} · ${dmy(S.date)}</p>
            <div id="msgs"></div>${factsHtml()}<div>${sums}</div><p class="hint" style="text-align:center">${T("tapEdit")}</p>
      ${noteOn ? `<div class="card"><h3 style="margin:0 0 6px">${T("note")}</h3><p class="hint">${T("noteHint")}</p><textarea id="note" maxlength="${S.start.note.max}" placeholder="${esc(T("noteAdd"))}">${esc(S.note)}</textarea></div>` : ""}</div>`, "fwd", "sum");
    setDock(`<button class="btn ghost" id="bk">${T("edit")}</button><button class="btn go" id="nx">${T("send")}</button>`);
    paintHead(true);
    $("bk").onclick = () => goStep(0, "back");
    $("nx").onclick = submit;
    const n = $("note"); if (n) n.oninput = () => { S.note = n.value; };
topEl.hidden = !has("som_now"); topEl.classList.add("free"); stripEl.innerHTML = ""; if (has("som_now")) Scene.all(S.values);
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
    S.date = S.start.dates[0]; document.body.classList.toggle("dark", dark()); Scene.mount($("stage"), L);
    if (!S.start.facilities.length) return showMessage(T("noFac"));
    S.fid = S.start.facilities.some(f => f.id === S.start.current) ? S.start.current : 0;      // the facility of the person is opened at once
    if (S.fid) return openForm("fade");
    pickScreen(true);
  }
  boot();
})();
