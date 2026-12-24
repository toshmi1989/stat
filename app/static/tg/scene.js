/* «The living hospital»: a building in section above the form. The camera goes to the room the question is about; before the number is typed a short scene shows WHO is counted (✓) and who is not (✕),
   after it the room fills with as many people or beds as were typed. The rooms keep the earlier answers, so «of them severe» recolours the same children who were put to bed a question ago.
   No library, no picture files: about a hundred small SVG groups moved by CSS transitions. Everything that moves is off for people who asked their phone for less motion (see tg.css). */
const Scene = (() => {
  "use strict";
  const calm = matchMedia("(prefers-reduced-motion:reduce)").matches;
  const NUM = v => typeof v === "number" && !isNaN(v);
  const pct = (a, b) => (b > 0 ? Math.round(1000 * a / b) / 10 : 0);
  let L = "ru", box = null, svg = null, story = null, V = {}, cur = "", mode = "", wide = false, trip = 0, cam = [0, 440, 360, 200], raf = 0;
  const t = (ru, uz) => (L === "uz" ? uz : ru);

  // ---------- the rooms of the building: 360 x 200 each, two by three, under the roof
  const ROOMS = {
    icu: { x: 0, y: 40, n: ["Детская реанимация", "Bolalar reanimatsiyasi", "Реанимация", "Reanimatsiya"] }, pregnant: { x: 360, y: 40, n: ["Беременные: грипп, ОРВИ", "Homiladorlar: gripp, ORVI", "Беременные", "Homiladorlar"] },
    som: { x: 0, y: 240, n: ["Соматические дети", "Somatik bolalar", "Соматика", "Somatika"] }, surg: { x: 360, y: 240, n: ["Детская хирургия", "Bolalar xirurgiyasi", "Хирургия", "Xirurgiya"] },
    visits: { x: 0, y: 440, n: ["Обращения за день", "Kun davomidagi murojaatlar", "Обращения", "Murojaatlar"] }, yard: { x: 360, y: 440, n: ["", ""] },
  };
  const WHERE = { beds_total: "all", beds_som: "som", beds_surg: "surg", beds_icu: "icu", beds_icu_ch: "icu", visits: "visits", visits_flu: "visits", visits_som: "visits", beds_reserve: "som", som_new: "som", som_now: "som",
    som_severe: "som", som_extreme: "som", surg_now: "surg", icu_now: "icu", icu_som: "icu", preg_new: "pregnant", preg_now: "pregnant", preg_severe: "pregnant", preg_extreme: "pregnant" };

  // ---------- the figures: a standing person (the feet at 0,0) and a bed (32 x 20), the details are switched on by classes
  const person = `<ellipse class="sh" cy=".6" rx="8.5" ry="2.1"/><path class="bd" d="M-7.5 0v-11a7.5 7.5 0 0 1 15 0V0z"/><ellipse class="bump" cx="4.6" cy="-7.6" rx="6.4" ry="5.8"/><path class="lh" d="M-7-17v-7a7 7 0 0 1 14 0v7z"/>
    <circle class="hd" cy="-23.6" r="6.2"/><path class="hr" d="M-6.3-23.4a6.3 6.5 0 0 1 12.6 0c-3-2.6-9.4-2.6-12.6 0z"/><path class="mask" d="M-5-22.8h10v2.2a5 4.4 0 0 1-10 0z"/>
    <g class="band"><rect x="-6.3" y="-27.6" width="12.6" height="3.4" rx="1.2"/><path d="M-1.6-25.9h3.2M0-27.4v3.2"/></g><path class="heart" d="M0-6c-4-2.6-4-6 -1.8-6 1.2 0 1.8 1.2 1.8 1.2s.6-1.2 1.8-1.2C4-12 4-8.600 0-6z"/>`;
  const bed = `<rect class="fr" y="1" width="2.5" height="18" rx="1.1"/><rect class="fr" x="29.500" y="7" width="2.5" height="12" rx="1.1"/><rect class="mt" x="1.500" y="11" width="29" height="4.600" rx="1.600"/><rect class="pl" x="3" y="8" width="7.500" height="3.600" rx="1.600"/>
    <g class="pt"><path class="bl" d="M11 11.500V8.600a3 3 0 0 1 3-3h11a4.500 4.500 0 0 1 4.500 4.500v1.400z"/><ellipse class="bump" cx="20" cy="6.400" rx="5" ry="3.600"/><circle class="hd" cx="7.600" cy="6.500" r="3.700"/><path class="hr" d="M3.900 6.400a3.700 3.800 0 0 1 5.500-3.300c-2 .4-3.900 1.600-5.500 3.300z"/><rect class="band2" x="4.300" y="3.600" width="6.600" height="2" rx="1"/></g>
    <g class="wh"><circle cx="4" cy="20" r="1.700"/><circle cx="28" cy="20" r="1.700"/></g>`;
  const monitor = `<g class="mon"><rect x="18" y="-9.500" width="14" height="9.500" rx="1.800"/><polyline points="19,-4.500 22,-4.500 23.500,-7.500 25.500,-1.800 27,-4.500 31,-4.500"/></g>`;

  const GRID = { bed: [[8, 4, 2, 1.8], [15, 5, 3, 1.4], [18, 6, 3, 1.26], [32, 8, 4, 1]], man: [[5, 5, 1, 2.3], [10, 5, 2, 1.55], [16, 8, 2, 1.45], [30, 10, 3, 1.08]] };
  // while the keyboard is open the hospital is half as high: the upper half of the room, its people and beds in one or two rows
  const LOW = { bed: [[8, 8, 1, 1.15], [16, 8, 2, .92], [24, 12, 2, .76], [32, 16, 2, .57]], man: [[8, 8, 1, 1.4], [15, 15, 1, 1.15], [30, 15, 2, .78]] };
  let low = false;
  const CAP = { bed: 32, man: 30 };
  // where the unit i of n stands in its room
  function spot(kind, i, n) {
    const G = (low ? LOW : GRID)[kind], [, cols, rows, k] = G.find(g => n <= g[0]) || G[G.length - 1], c = i % cols, r = (i / cols) | 0, used = Math.max(1, Math.ceil(Math.min(n, cols * rows) / cols));
    const w = 328 / cols, H = low ? 47 : 136, h = Math.min(H / used, 74), top = (low ? 50 : 54) + (H - h * used) / 2, x0 = 16 + c * w, y0 = top + r * h;
    return kind === "bed" ? [x0 + (w - 32 * k) / 2, y0 + (h - 20 * k) / 2 + 3, k] : [x0 + w / 2, y0 + h - 2, k];
  }
  const pools = {};
  function pool(room, kind) {                                          // the units of a room are made once and only change their classes and places
    const key = room + ":" + kind;
    if (!pools[key]) {
      const g = svg.querySelector(`[data-room="${room}"] .${kind === "bed" ? "beds" : "men"}`), extra = room === "icu" && kind === "bed" ? monitor : "";
      g.innerHTML = Array.from({ length: CAP[kind] }, (_, i) => `<g class="u" style="--i:${i}"><g class="in">${kind === "bed" ? bed + extra : person}</g></g>`).join("");
      pools[key] = [...g.children];
    }
    return pools[key];
  }
  // cls(i) -> the classes of the unit i or null when there is no such unit
  function lay(room, kind, n, cls) {
    const us = pool(room, kind);
    us.forEach((u, i) => {
      const c = i < n ? cls(i) : null, was = u.classList.contains("on");
      if (c != null) { const [x, y, k] = spot(kind, i, n); u.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) scale(${k * (c.includes("kid") ? .8 : 1)})`; }
      const full = "u" + (c != null ? " on " + c : "") + (c != null && !was ? " new" : "");
      if (u.getAttribute("class") !== full) u.setAttribute("class", full);
    });
  }
  const unit = (n, cap) => Math.max(1, Math.ceil(n / cap));             // how many people or beds one figure stands for
  const part = (v, k) => (!NUM(v) || v <= 0 ? 0 : Math.max(1, Math.round(v / k)));

  // ---------- the rooms with the answers in them; f — the question that is open (its people are bright, the others pale)
  const label = (room, big, sub, k, what) => {
    const g = svg.querySelector(`[data-room="${room}"]`);
    g.querySelector(".nm").textContent = t(ROOMS[room].n[wide ? 2 : 0], ROOMS[room].n[wide ? 3 : 1]); g.querySelector(".big").textContent = big; g.querySelector(".sub").textContent = sub || ""; g.querySelector(".key").textContent = k > 1 ? `1 ${what} = ${k}` : "";
  };
  const n0 = c => (NUM(V[c]) ? V[c] : 0), show = c => (NUM(V[c]) ? V[c].toLocaleString("ru-RU") : "—");
  const FOCUS = { som_severe: "sev", som_extreme: "ext", icu_som: "som", preg_severe: "sev", preg_extreme: "ext" };
  const draw = {
    visits(f) {
      const all = n0("visits"), flu = n0("visits_flu"), kids = n0("visits_som"), k = unit(all, CAP.man), n = Math.min(CAP.man, part(all, k)), a = Math.min(n, part(flu, k)), b = Math.min(n, part(kids, k));
      const mix = ["", "kid", "heart", "", "kid tr", "tr", "kid", "", "heart kid", ""];
      lay("visits", "man", n, i => (f === "visits_flu" ? (i < a ? (i % 3 === 1 ? "kid flu" : "flu") : mix[i % 10] + " dim") : f === "visits_som" ? (i < b ? "kid somk" : (i % 2 ? "tr" : "") + " dim") : i < a ? (i % 3 === 1 ? "kid flu" : "flu") : mix[i % 10]));
      const big = f === "visits_flu" ? "visits_flu" : f === "visits_som" ? "visits_som" : "visits";
      label("visits", show(big), big !== "visits" && all && NUM(V[big]) ? t(`${pct(V[big], all)}% от всех ${all}`, `barcha ${all} tadan ${pct(V[big], all)}%`) : NUM(V.visits) && mode === "all" && NUM(V.visits_flu) ? t(`грипп и ОРВИ: ${V.visits_flu}`, `gripp va ORVI: ${V.visits_flu}`) : t("все диагнозы", "barcha tashxislar"), k, "🧍");
    },
    som(f) {
      if (f === "beds_reserve") {                                       // only the beds that were rolled in, large: they are what the question is about
        const q = n0(f), kr = unit(q, CAP.bed);
        lay("som", "man", 0, () => null); lay("som", "bed", Math.min(CAP.bed, part(q, kr)), () => "res");
        return label("som", show(f), t(`резервных; всего коек с ними ${n0("beds_som") + q}`, `zaxira; ular bilan jami ${n0("beds_som") + q} o‘rin`), kr, "🛏");
      }
      const perm = n0("beds_som"), res = n0("beds_reserve"), beds = perm + res, now = n0("som_now"), top = Math.max(beds, now), k = unit(top, CAP.bed), p = part(perm, k), r = part(res, k), here = part(now, k);
      const n = Math.min(CAP.bed, Math.max(p + r, here)), x = Math.min(here, part(n0("som_extreme"), k)), s = Math.min(here - x, part(n0("som_severe"), k)), arr = f === "som_new", only = FOCUS[f];
      lay("som", "bed", arr ? 0 : n, i => (i >= p + r ? "over " : i >= p ? "res " : "") + (i < here && f !== "beds_som" ? "full " + (i < x ? "ext" : i < x + s ? "sev" : "") : "") + ((only && !(only === "ext" ? i < x : i >= x && i < x + s)) ? " dim" : ""));
      const nw = n0("som_new"), kn = unit(nw, CAP.man);
      lay("som", "man", arr ? Math.min(CAP.man, part(nw, kn)) : 0, () => "kid somk walk");
      if (arr) return label("som", show("som_new"), t("поступили за сутки", "kun davomida yotqizildi"), kn, "🧒");
      if (f === "beds_som") return label("som", show("beds_som"), t("постоянных коек", "doimiy o‘rin"), k, "🛏");
      if (only) return label("som", show(f), now ? t(`${pct(n0(f), now)}% из ${now} детей`, `${now} boladan ${pct(n0(f), now)}%`) : "", k, "🛏");
      label("som", show("som_now"), beds && NUM(V.som_now) ? t(`занято ${pct(now, beds)}% из ${beds} коек`, `${beds} o‘rindan ${pct(now, beds)}% band`) : t("лежат в 24:00", "soat 24:00 da yotibdi"), k, "🛏");
    },
    surg(f) {
      const beds = n0("beds_surg"), now = n0("surg_now"), k = unit(Math.max(beds, now), CAP.bed), b = part(beds, k), here = f === "beds_surg" ? 0 : part(now, k);
      lay("surg", "bed", Math.min(CAP.bed, Math.max(b, here)), i => (i >= b ? "over " : "") + (i < here ? "full tr" : ""));
      if (f === "beds_surg") return label("surg", show("beds_surg"), t("хирургических коек", "xirurgiya o‘rni"), k, "🛏");
      label("surg", show("surg_now"), beds && NUM(V.surg_now) ? t(`занято ${pct(now, beds)}% из ${beds} коек`, `${beds} o‘rindan ${pct(now, beds)}% band`) : t("лежат в 24:00", "soat 24:00 da yotibdi"), k, "🛏");
    },
    icu(f) {
      const pass = f === "beds_icu" || f === "beds_icu_ch", ch = n0("beds_icu_ch"), beds = pass ? n0("beds_icu") : ch, now = pass ? 0 : n0("icu_now"), k = unit(Math.max(beds, now), CAP.bed), b = part(beds, k), here = part(now, k), sm = Math.min(here, part(n0("icu_som"), k)), cb = part(ch, k);
      lay("icu", "bed", Math.min(CAP.bed, Math.max(b, here)), i => (i >= b ? "over " : "") + (i < here ? "full " + (NUM(V.icu_som) && i >= sm ? "tr" : "") + (f === "icu_som" && i >= sm ? " dim" : "") : f === "beds_icu_ch" ? (i < cb ? "mine" : "dim") : ""));
      if (pass) return label("icu", show(f), f === "beds_icu_ch" ? t(`детских из ${beds}`, `${beds} tadan bolalarniki`) : t("реанимационных коек", "reanimatsiya o‘rni"), k, "🛏");
      if (f === "icu_som") return label("icu", show("icu_som"), now ? t(`${pct(n0("icu_som"), now)}% из ${now} детей`, `${now} boladan ${pct(n0("icu_som"), now)}%`) : "", k, "🛏");
      label("icu", show("icu_now"), beds && NUM(V.icu_now) ? t(`занято ${pct(now, beds)}% из ${beds} коек`, `${beds} o‘rindan ${pct(now, beds)}% band`) : t("лежат в 24:00", "soat 24:00 da yotibdi"), k, "🛏");
    },
    pregnant(f) {
      const now = n0("preg_now"), arr = f === "preg_new", k = unit(now, CAP.bed), here = Math.min(CAP.bed, part(now, k)), x = Math.min(here, part(n0("preg_extreme"), k)), s = Math.min(here - x, part(n0("preg_severe"), k)), only = FOCUS[f];
      lay("pregnant", "bed", arr ? 0 : here, i => "full pg " + (i < x ? "ext" : i < x + s ? "sev" : "") + ((only && !(only === "ext" ? i < x : i >= x && i < x + s)) ? " dim" : ""));
      const nw = n0("preg_new"), kn = unit(nw, CAP.man);
      lay("pregnant", "man", arr ? Math.min(CAP.man, part(nw, kn)) : 0, () => "pg flu walk");
      if (arr) return label("pregnant", show("preg_new"), t("поступили за сутки", "kun davomida yotqizildi"), kn, "🤰");
      if (only) return label("pregnant", show(f), now ? t(`${pct(n0(f), now)}% из ${now}`, `${now} tadan ${pct(n0(f), now)}%`) : "", k, "🛏");
      label("pregnant", show("preg_now"), t("лежат в 24:00", "soat 24:00 da yotibdi"), k, "🛏");
    },
  };

  // ---------- who is counted: [the figure, its caption, counted]; the captions are the words of the hint of the question
  const WHO = {
    beds_total: [["bed", "взрослые", "kattalar", 1], ["bed kid full", "дети", "bolalar", 1], ["bed icu", "реанимация", "reanimatsiya", 1]],
    beds_som: [["bed", "постоянные соматические", "doimiy somatik", 1], ["bed res", "резервные", "zaxira", 0], ["bed tr full", "хирургия", "xirurgiya", 0], ["bed icu", "реанимация", "reanimatsiya", 0]],
    beds_surg: [["bed tr full", "детская хирургия", "bolalar xirurgiyasi", 1], ["bed res", "резервные", "zaxira", 0], ["bed icu", "реанимация", "reanimatsiya", 0]],
    beds_icu: [["bed icu", "взрослая реанимация", "kattalar reanimatsiyasi", 1], ["bed icu mine", "детская реанимация", "bolalar reanimatsiyasi", 1]],
    beds_icu_ch: [["bed icu mine", "детская реанимация", "bolalar reanimatsiyasi", 1], ["bed icu", "взрослая реанимация", "kattalar reanimatsiyasi", 0]],
    visits: [["man flu", "грипп, ОРВИ", "gripp, ORVI", 1], ["man tr", "травма", "travma", 1], ["man heart", "сердце", "yurak", 1], ["man kid", "дети", "bolalar", 1]],
    visits_flu: [["man flu", "взрослый: грипп", "katta: gripp", 1], ["man kid flu", "ребёнок: ОРВИ", "bola: ORVI", 1], ["man tr", "травма", "travma", 0], ["man heart", "сердце", "yurak", 0]],
    visits_som: [["man kid somk", "ребёнок: пневмония", "bola: pnevmoniya", 1], ["man kid flu", "ребёнок: грипп", "bola: gripp", 1], ["man kid tr", "ребёнок: травма", "bola: travma", 0], ["man", "взрослый", "katta yoshli", 0]],
    beds_reserve: [["bed res roll", "взяли у другого отделения", "boshqa bo‘limdan olindi", 1], ["bed", "постоянная детская", "doimiy bolalar o‘rni", 0]],
    som_new: [["man kid somk walk", "через приёмное отделение", "qabul bo‘limi orqali", 1], ["bed icu full", "сразу в реанимацию", "to‘g‘ri reanimatsiyaga", 1], ["man kid", "из другого отделения", "boshqa bo‘limdan", 0], ["man kid", "из другой больницы", "boshqa shifoxonadan", 0]],
    som_now: [["bed full", "на постоянной койке", "doimiy o‘rinda", 1], ["bed res full", "на резервной койке", "zaxira o‘rinda", 1], ["bed icu full", "в реанимации", "reanimatsiyada", 0]],
    som_severe: [["bed full sev", "тяжёлый", "og‘ir", 1], ["bed full ext", "крайне тяжёлый", "o‘ta og‘ir", 0], ["bed full", "лёгкий и средний", "yengil va o‘rta", 0]],
    som_extreme: [["bed full ext", "крайне тяжёлый в отделении", "bo‘limdagi o‘ta og‘ir", 1], ["bed icu full ext", "в реанимации", "reanimatsiyada", 0], ["bed full sev", "тяжёлый", "og‘ir", 0]],
    surg_now: [["bed full tr", "хирургическая болезнь", "xirurgik kasallik", 1], ["bed res full", "соматический ребёнок на резервной", "zaxiradagi somatik bola", 0]],
    icu_now: [["bed icu full", "пневмония, грипп", "pnevmoniya, gripp", 1], ["bed icu full tr", "травма", "travma", 1], ["bed icu full tr", "после операции", "operatsiyadan keyin", 1]],
    icu_som: [["bed icu full", "пневмония", "pnevmoniya", 1], ["bed icu full", "грипп, ОРВИ", "gripp, ORVI", 1], ["bed icu full tr", "травма", "travma", 0], ["bed icu full tr", "после операции", "operatsiyadan keyin", 0]],
    preg_new: [["man pg flu walk", "грипп или ОРВИ, через приёмное", "gripp yoki ORVI, qabul orqali", 1], ["man pg", "поступила на роды", "tug‘ish uchun yotgan", 0], ["man pg flu", "переведена", "o‘tkazilgan", 0]],
    preg_now: [["bed full pg", "грипп, ОРВИ: в отделении", "gripp, ORVI: bo‘limda", 1], ["bed icu full pg", "грипп, ОРВИ: в реанимации", "gripp, ORVI: reanimatsiyada", 1], ["man pg", "без гриппа и ОРВИ", "gripp va ORVIsiz", 0]],
    preg_severe: [["bed full pg sev", "тяжёлая", "og‘ir", 1], ["bed full pg ext", "крайне тяжёлая", "o‘ta og‘ir", 0]],
    preg_extreme: [["bed full pg ext", "крайне тяжёлая в отделении", "bo‘limdagi o‘ta og‘ir", 1], ["bed icu full pg ext", "крайне тяжёлая в реанимации", "reanimatsiyadagi o‘ta og‘ir", 1], ["bed full pg sev", "тяжёлая", "og‘ir", 0]],
  };
  const lines = (s, max) => { const out = [""]; for (const w of s.split(" ")) { const l = out[out.length - 1]; if (l && (l + " " + w).length > max && out.length < 3) out.push(w); else out[out.length - 1] = l ? l + " " + w : w; } return out; };
  function storyHtml(code) {
    const who = WHO[code], n = who.length;
    const at = ROOMS[WHERE[code]], ttl = code.startsWith("beds") ? t("Что считать?", "Nima hisoblanadi?") : t("Кого считать?", "Kim hisoblanadi?");
    return who.map(([cls, ru, uz, ok], i) => {
      const isBed = cls.startsWith("bed"), k = low ? (isBed ? 1.35 : 1.3) : isBed ? 1.9 : 2.05, x = 360 * (i + .5) / n, y = low ? (isBed ? 20 : 50) : isBed ? 74 : 122;
      return `<g class="tok ${ok ? "yes" : "no"}" style="--i:${i}"><g style="transform:translate(${x.toFixed(0)}px,0)"><g class="act"><rect class="card" x="${(-164 / n).toFixed(1)}" y="${low ? 2 : 38}" width="${(328 / n).toFixed(1)}" height="${low ? 96 : 152}" rx="${low ? 10 : 14}"/>
        <g class="u on ${cls}" style="transform:translate(${isBed ? -16 * k : 0}px,${y}px) scale(${k * (cls.includes("kid") && !isBed ? .82 : 1)})"><g class="in">${isBed ? bed + (cls.includes("icu") ? monitor : "") : person}</g></g>
        <text class="cap${n > 3 ? " sm" : ""}" text-anchor="middle">${lines(t(ru, uz), n > 3 ? 11 : 15).map((s, j) => `<tspan x="0" y="${low ? 64 + j * 12 : 146 + j * 14}">${s}</tspan>`).join("")}</text>
        <g class="stamp" style="--sx:${(164 / n - (low ? 12 : 15)).toFixed(1)}px;--sy:${low ? 14 : 53}px;--sk:${low ? .8 : 1}"><circle r="11"/>${ok ? `<path d="M-5 .5l3.500 3.500 6-7"/>` : `<path d="M-4-4l8 8M4-4l-8 8"/>`}</g></g></g></g>`;
    }).join("") + (low ? "" : `<text class="ttl" x="16" y="25">${at ? `<tspan class="at">${t(at.n[2], at.n[3])}</tspan> · ` : ""}${ttl}</text><g class="plan" transform="translate(318,7)">${Object.entries(ROOMS).filter(([id]) => id !== "yard").map(([id, r]) => `<rect class="${!at || at === r ? "on" : ""}" x="${r.x / 24}" y="${(r.y - 40) / 25}" width="13.5" height="6.800" rx="1.500"/>`).join("")}</g>`);
  }

  // ---------- the building
  function building() {
    const room = ([id, r]) => id === "yard" ? `<g transform="translate(${r.x},${r.y})"><rect class="out" width="360" height="200"/><rect class="grass" y="176" width="360" height="24"/>
        <g class="amb"><rect x="60" y="126" width="92" height="46" rx="7"/><path class="cab" d="M152 138h20l14 18v16h-34z"/><path class="cr" d="M98 149h18M107 140v18"/><circle class="wl" cx="84" cy="174" r="9"/><circle class="wl" cx="160" cy="174" r="9"/><rect class="lamp" x="96" y="119" width="20" height="7" rx="3"/></g>
        <g class="tree"><rect x="276" y="132" width="9" height="46"/><circle cx="280" cy="112" r="30"/><circle cx="262" cy="126" r="19"/><circle cx="300" cy="128" r="18"/></g></g>`
      : `<g data-room="${id}" transform="translate(${r.x},${r.y})"><rect class="${id === "visits" ? "out" : "wall"} w-${id}" width="360" height="200"/><rect class="${id === "visits" ? "grass" : "floor"}" y="190" width="360" height="10"/>
        <g class="dep"><g class="beds"></g><g class="men"></g></g><text class="nm" x="16" y="24">${t(r.n[0], r.n[1])}</text><text class="big" x="344" y="32" text-anchor="end"></text><text class="sub" x="16" y="41"></text><text class="key" x="344" y="46" text-anchor="end"></text><rect class="edge" width="360" height="200"/></g>`;
    return `<rect class="sky" x="-1400" y="-500" width="3520" height="1700"/><path class="roof" d="M-10 42L30 8h660l40 34z"/><g class="plus"><rect x="338" y="-4" width="44" height="34" rx="7"/><path d="M360 4v18M351 13h18"/></g>${Object.entries(ROOMS).map(room).join("")}<g class="pin"><g><path d="M0 0C-9-16-24-27-24-44a24 24 0 0 1 48 0C24-27 9-16 0 0z"/><circle cy="-44" r="15"/><path class="cr" d="M0-52v16M-8-44h16"/></g></g>`;
  }

  function camera(to, ms = 650) {
    cancelAnimationFrame(raf);
    const from = cam.slice(), t0 = performance.now(), set = v => { cam = v; svg.setAttribute("viewBox", v.map(x => x.toFixed(1)).join(" ")); };
    if (calm || from.every((x, i) => Math.abs(x - to[i]) < .5)) return set(to);
    const tick = now => { const k = Math.min(1, (now - t0) / ms), e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; set(from.map((x, i) => x + (to[i] - x) * e)); if (k < 1) raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick);
  }
  const BEDS = { som: "beds_som", surg: "beds_surg", icu: "beds_icu" };                    // while the beds themselves are asked every room shows its beds, not the patients
  const place = code => { const r = ROOMS[WHERE[code]]; return r ? [r.x, r.y, 360, low ? 100 : 200] : low ? [-846, -15, 2412, 670] : [-216, -20, 1152, 640]; };
  const look = ms => camera(place(cur), ms);
  const setWide = on => { if (wide === on) return; wide = on; box.classList.toggle("wide", on); };                   // far away the rooms carry short names in large letters
  // The way from one department to the next: the camera steps back until both rooms are seen, the pin goes over to the new one, which is lit, and only then the camera comes in.
  // `then` is called at the door; a number typed on the way ends the way at once.
  const pinAt = where => { const r = ROOMS[where]; svg.querySelector(".pin").style.transform = r ? `translate(${r.x + 180}px,${r.y + (low ? 90 : 128)}px)` : "translate(360px,8px)"; };
  let went = null;
  function go(from, then) {
    clearTimeout(trip); went = { from, then, at: performance.now() };
    const to = WHERE[cur], a = ROOMS[from], b = ROOMS[to], q = seen(cur) > 1 ? .65 : 1;                       // who already knows the way goes it faster
    svg.querySelectorAll("[data-room]").forEach(g => g.classList.toggle("goal", to === "all" || g.dataset.room === to));
    box.classList.add("trip"); play(false); drawAll(cur); setTimeout(() => { if (trip) { setWide(true); drawAll(cur); } }, a ? 220 * q : 0);
    let far = place("beds_total");
    if (a && b) { const top = Math.min(a.y, b.y); far = low ? (a.y === b.y ? [-18, top - 5, 756, 210] : [-396, top - 10, 1512, 420]) : [-36, Math.min(top - (a.y === b.y ? 110 : 20), 225), 792, 440]; }
    pinAt(from); camera(far, 500 * q);
    trip = setTimeout(() => {
      pinAt(to);
      trip = setTimeout(() => { setWide(!b); drawAll(cur); look(700 * q); trip = setTimeout(arrive, 1000 * q); }, 850 * q);
    }, 350 * q);
  }
  function arrive() {
    clearTimeout(trip); const w = went; trip = 0; went = null; if (!w) return;
    box.classList.remove("trip"); setWide(!ROOMS[WHERE[cur]]); look(300); drawAll(cur); w.then();
  }
  const drawAll = f => Object.keys(draw).forEach(r => draw[r](WHERE[f] === r ? f : f.startsWith("beds_") && f !== "beds_reserve" ? BEDS[r] || "" : ""));

  // how often the scene of a question has been played on this phone: twice is enough, then the person starts it himself
  const seen = code => { try { return +(localStorage.getItem("flu-seen:" + code) || 0); } catch (e) { return 9; } };
  const mark = code => { try { localStorage.setItem("flu-seen:" + code, seen(code) + 1); } catch (e) { /* private mode */ } };
  function play(on, fresh) {
    box.classList.toggle("telling", on);
    if (on) { story.innerHTML = storyHtml(cur); story.classList.toggle("still", !fresh); }
  }
  const api = {
    has: code => !!WHO[code],
    mount(el, lang) {
      L = lang; box = el; box.className = "stage"; for (const k of Object.keys(pools)) delete pools[k];
      box.innerHTML = `<svg class="world" viewBox="${cam.join(" ")}" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${building()}</svg><svg class="story" viewBox="0 0 360 200" preserveAspectRatio="xMidYMid meet" aria-hidden="true"></svg>`;
      svg = box.querySelector(".world"); story = box.querySelector(".story");
      box.onclick = () => api.tell();
    },
    // «who is counted?» again: a tap on the picture or on the words under it; a second tap brings the answers back
    tell() { if (trip) return arrive(); if (mode === "one" && WHO[cur]) play(!box.classList.contains("telling") || !NUM(V[cur]), true); },
    // the question that is open: the camera goes to its room; without an answer the scene «who is counted» is shown
    show(code, values) {
      const fresh = code !== cur || mode !== "one", from = mode === "one" ? WHERE[cur] : "";
      V = values; if (fresh) { clearTimeout(trip); trip = 0; went = null; box.classList.remove("trip"); }
      cur = code; mode = "one"; box.hidden = !WHO[code]; box.classList.remove("all");
      if (!WHO[code]) return;
      const scene = () => {
        if (NUM(V[code])) return play(false);
        if (fresh || !box.classList.contains("telling")) { const again = seen(code) < 2; play(true, again); if (again) mark(code); }
      };
      if (fresh && from !== WHERE[code] && !calm) return go(from, scene);                                    // another department: the way there is shown first
      if (trip) return drawAll(code);
      setWide(!ROOMS[WHERE[code]]); look(); drawAll(code); scene();
    },
    update(values) { V = values; if (mode === "all") return drawAll(""); if (!WHO[cur]) return; if (trip) { if (NUM(V[cur])) arrive(); else drawAll(cur); return; } drawAll(cur); if (NUM(V[cur]) === box.classList.contains("telling")) play(!NUM(V[cur]), false); },
    // the whole hospital with all the answers in it: the last screen
    all(values) { V = values; clearTimeout(trip); trip = 0; went = null; box.classList.remove("trip"); setWide(true); mode = "all"; cur = ""; box.hidden = false; box.classList.add("all"); play(false); camera([-6, -12, 732, 654]); drawAll(""); },
    // the keyboard is open or closed: the same picture, low or high
    compact(on) {
      if (on === low || !box) return;
      low = on; box.classList.toggle("low", on); story.setAttribute("viewBox", on ? "0 0 360 100" : "0 0 360 200");
      if (mode !== "one" || !WHO[cur]) return;
      if (trip) return on && performance.now() - went.at > 300 ? arrive() : go(went.from, went.then);                    // the keyboard came or went together with the question: the way is shown from the start, at the new height; a tap on the field later on ends it
      look(on ? 1 : 300); drawAll(cur); if (box.classList.contains("telling")) play(true, false);
    },
    hide() { if (box) box.hidden = true; clearTimeout(trip); trip = 0; went = null; mode = ""; },
  };
  return api;
})();
