// The figures of the questionnaire «yesterday, by 24:00»: all the visits, the children in the somatic wards and in intensive care, the pregnant women with flu.
// The days reported by the previous questionnaire (patients with flu on the beds given to them) stay as they were; `basis` of the totals tells the two apart ("ch" — the new one, "flu" — the previous one),
// and one figure is never made of both.
let BASIS = "";                                              // the questionnaire of the days the dashboard shows
const OLD_ORDER = "beds_total beds_icu beds_flu beds_children visits visits_flu visits_flu_amb visits_flu_inp visits_inp_pregnant visits_inp_children beds_occupied extreme extreme_pregnant extreme_children severe severe_pregnant severe_children moderate moderate_pregnant moderate_children disch beds_vacant".split(" ");      // the previous questionnaire in its order: the switched-off questions have no order of their own any more
const kidsOn = v => (v && v.basis ? v.basis : BASIS || (typeof ME !== "undefined" && ME && ME.basis)) === "ch";
const basisOf = rows => { const b = rows.filter(x => x.reported).map(x => x.values.basis); return b.includes("ch") ? "ch" : b.length ? "flu" : ME.basis; };

const KIDS_KPI = [["reported", T("Сдали отчёт"), "✅", "ok"], ["visits_flu", T("Обращения: грипп и ОРВИ"), "🚶", "pri"], ["som_new", T("Поступили дети за сутки"), "🏥", "pur"],
  ["som_total", T("Соматические дети в больницах"), "🧒", "warn"], ["som_extreme", T("Крайне тяжёлые вне реанимации"), "🚨", "bad"], ["preg_now", T("Беременные с гриппом и ОРВИ"), "🤰", "warn"]];
function kidsKpi(key, k) {                                   // the value of a card and the figure that explains it
  const t = k.totals, n = (v, s) => v == null ? "—" : `<span data-count="${v}">${num(v)}</span>${s ? `<small class="muted kd-s">${s}</small>` : ""}`;
  if (key === "som_total") return n(t.som_total, t.icu_som == null ? "" : T("из них в реанимации {n}", { n: num(t.icu_som) }));
  if (key === "som_extreme") return n(t.som_extreme, t.som_severe == null ? "" : T("тяжёлых {n}", { n: num(t.som_severe) }));
  if (key === "preg_now") return n(t.preg_now, t.preg_heavy == null ? "" : T("тяжёлых {n}", { n: num(t.preg_heavy) }));
  return "";
}
const kidsRule = t => `<b>${T("Загрузка = дети на соматических койках ÷ постоянные и резервные соматические койки")}</b><br>` +
  T("Дети — все, кто лежал на соматических койках в 24:00, с любой нехирургической болезнью, а не только с гриппом. Дети в реанимации и в хирургии сюда не входят: у них свои койки и своя загрузка.") +
  (t && t.load_beds ? `<br>${T("Сейчас: {a} ÷ {b} = {p}%", { a: num(t.load_now), b: num(t.load_beds), p: num(t.occupancy) })}` : "") +
  (t && t.som_load_perm != null && t.beds_reserve ? `<br><span class="muted">${T("Без резервных коек загрузка была бы {p}%.", { p: num(t.som_load_perm) })}</span>` : "");

// The table of the regions by the template of the Ministry (new.xlsx, A–U): every column of the template, grouped by the ward, so that the beds, the children on them and the load stand side by side.
// [the figure, the head of the column, the group, 1 — also in the short view, the full meaning]; a percentage is counted from the two sums of KT_PCT, never from other percentages
const KT_GROUPS = { beds: T("Больница: койки"), visits: T("Обращения"), som: T("Соматические дети"), surg: T("Детская хирургия"), kids: T("Соматика и хирургия вместе"), icu: T("Детская реанимация"), preg: T("Беременные: грипп и ОРВИ") };
const KT_COLS = [
  ["beds_total", T("Всего"), "beds", 0, T("Все койки больницы: взрослые и дети, реанимация тоже")],
  ["beds_icu", T("Реанимация"), "beds", 0, T("Все реанимационные койки: взрослые и детские")],
  ["visits", T("Всего"), "visits", 1, T("Все обращения с любой болезнью, взрослые и дети")],
  ["visits_flu", T("Грипп и ОРВИ"), "visits", 1, T("Обращения с гриппом и ОРВИ, взрослые и дети")],
  ["visits_som", T("Дети, соматика"), "visits", 1, T("Обращения детей с любой нехирургической болезнью")],
  ["beds_som", T("Постоян. койки"), "som", 0, T("Постоянные соматические койки для детей")],
  ["beds_reserve", T("Резерв"), "som", 0, T("Койки других отделений, временно отданные соматическим детям")],
  ["som_beds", T("Койки"), "som", 1, T("Соматические койки: постоянные и резервные вместе")],
  ["som_new", T("Поступили"), "som", 1, T("Соматические дети, поступившие за сутки; за период — сумма")],
  ["som_now", T("Лежат"), "som", 1, T("Дети на соматических койках в 24:00")],
  ["som_severe", T("Тяжёлые"), "som", 1, T("Из лежащих на соматических койках")],
  ["som_extreme", T("Крайне тяжёлые"), "som", 1, T("Крайне тяжёлые вне реанимации")],
  ["som_load", T("Загрузка"), "som", 1, T("Лежат ÷ постоянные и резервные койки")],
  ["som_load_perm", T("Без резерва"), "som", 0, T("Лежат ÷ только постоянные койки, как в шаблоне Excel")],
  ["beds_surg", T("Койки"), "surg", 0, T("Койки детской хирургии")],
  ["surg_now", T("Лежат"), "surg", 0, T("Дети на койках хирургии в 24:00")],
  ["surg_load", T("Загрузка"), "surg", 0, T("Лежат ÷ койки детской хирургии")],
  ["kids_beds", T("Койки"), "kids", 0, T("Постоянные соматические и хирургические койки для детей")],
  ["kids_now", T("Лежат"), "kids", 0, T("Дети на соматических и хирургических койках в 24:00")],
  ["beds_icu_ch", T("Койки"), "icu", 1, T("Койки детской реанимации")],
  ["icu_now", T("Лежат"), "icu", 1, T("Все дети в реанимации в 24:00")],
  ["icu_som", T("Из них соматика"), "icu", 1, T("Дети с нехирургической болезнью в реанимации")],
  ["icu_load", T("Загрузка"), "icu", 1, T("Лежат ÷ койки детской реанимации")],
  ["preg_new", T("Поступили"), "preg", 1, T("Беременные с гриппом и ОРВИ, поступившие за сутки; за период — сумма")],
  ["preg_now", T("Лежат"), "preg", 1, T("Беременные с гриппом и ОРВИ в больнице в 24:00")],
  ["preg_severe", T("Тяжёлые"), "preg", 1, T("Из лежащих беременных")],
  ["preg_extreme", T("Крайне тяжёлые"), "preg", 1, T("Из лежащих беременных, реанимация тоже")],
];
const KT_PCT = { som_load: ["som_now", "som_beds"], som_load_perm: ["som_now", "beds_som"], surg_load: ["surg_now", "beds_surg"], icu_load: ["icu_now", "beds_icu_ch"], occupancy: ["beds_occupied", "beds_flu_occ"] };      // the last one: the load of the previous questionnaire
const KT_WARN = { som_severe: "warn-t", preg_severe: "warn-t", som_extreme: "bad-t", preg_extreme: "bad-t" };      // these figures are seen at once when they are not zero

const kidsLevel = (p, th) => p == null ? "" : p >= th.critical ? "critical" : p >= th.elevated ? "elevated" : "normal";
const kidsPill = (p, th) => p == null ? "—" : `<span class="pill ${kidsLevel(p, th)}">${num(p)}%</span>`;
function kidsCards(t, th) {                                  // beside the map: the somatic beds and the children's intensive care
  const row = (l, v) => `<div class="kd-r"><span>${l}</span><b>${v}</b></div>`;
  return `<div class="card vcard"><h3>${T("Соматические койки")} ${infoBtn("ib-gauge")}</h3><div class="infobox" id="ib-gauge" hidden>${kidsRule(t)}</div>${gaugeChart(t.occupancy, th)}
      <div class="kd">${row(T("Лежат дети"), num(t.load_now))}${row(T("Коек, из них резервных"), `${num(t.load_beds)} / ${num(t.beds_reserve)}`)}${row(T("Свободно"), num(t.beds_free))}</div></div>
    <div class="card vcard"><h3>${T("Детская реанимация")}</h3>${gaugeChart(t.icu_load, th)}
      <div class="kd">${row(T("Лежат дети, из них соматических"), `${num(t.icu_now)} / ${num(t.icu_som)}`)}${row(T("Коек"), num(t.beds_icu_ch))}${row(T("Свободно"), num(t.icu_free))}</div></div>`;
}
function kidsTip(r) {                                        // the note of a tile of the load
  const v = r.values, o = v.occupancy, L = [rname(r.name) + ": " + (o == null ? T("нет данных") : num(o) + "%")];
  if (o != null) {
    L.push(T("Загрузка = {a} ÷ {b} = {p}%", { a: num(v.load_now), b: num(v.load_beds), p: num(o) }));
    L.push(T("Соматических коек: постоянных {a}, резервных {b}", { a: num(v.beds_som), b: num(v.beds_reserve) }));
    if (o > 100) L.push(T("Больше 100%: детей больше, чем соматических коек."));
  }
  if (v.icu_load != null) L.push(T("Детская реанимация: {a} из {b} коек, {p}%", { a: num(v.icu_now), b: num(v.beds_icu_ch), p: num(v.icu_load) }));
  L.push(T("Учреждений сдали отчёт: {a} из {b}", { a: r.reported, b: r.facilities }));
  return L.join("\n");
}
function kidsWindow(v, { card, bar, li, nz }) {              // the cards of the window of a region
  const kids = card("🧒", T("Дети в отделениях"), v.som_now, T("на соматических койках"), bar(v.som_severe, v.som_now, T("Тяжёлые")) + bar(v.som_extreme, v.som_now, T("Крайне тяжёлые вне реанимации")) + li("som_new", T("поступили за период")) + li("surg_now", T("лежат в хирургии")));
  const icu = card("🫀", T("Детская реанимация"), v.icu_now, T("детей в реанимации"), (v.beds_icu_ch ? bar(v.icu_now, v.beds_icu_ch, T("занято коек")) : "") + li("icu_som", T("из них соматические")) + li("beds_icu_ch", T("детских реанимационных коек")) + li("icu_free", T("свободно")));
  const visits = card("🩺", T("Обращения"), v.visits, T("всего, с любой болезнью"), bar(v.visits_flu, v.visits, T("с гриппом и ОРВИ")) + bar(v.visits_som, v.visits, T("соматические дети")));
  const preg = card("🤰", T("Беременные: грипп и ОРВИ"), v.preg_now, T("в больницах"), li("preg_new", T("поступили за период")) + li("preg_severe", T("Тяжёлые")) + li("preg_extreme", T("Крайне тяжёлые")));
  const beds = card("🛏", T("Койки"), v.beds_total, T("всего коек"), li("beds_som", T("соматические постоянные")) + li("beds_reserve", T("резервные")) + li("beds_surg", T("детские хирургические")) + li("beds_icu", T("реанимационные, взрослые и детские")));
  return kids + icu + visits + preg + beds;
}
function kidsBeds(r, th) {                                   // the balance of the beds: the somatic ones and the intensive care side by side
  return `<div class="infobox">${kidsRule(null)}</div><p class="muted sm">${T("Пороги: повышенная нагрузка ≥ {a}%, критическая ≥ {b}%, учреждение ≥ {c}%.", { a: th.elevated, b: th.critical, c: th.facility })}</p>
    <table><tr class="gh"><th></th><th class="gh" colspan="4">${T("Соматические койки")}</th><th class="gh" colspan="4">${T("Детская реанимация")}</th></tr><tr><th>${T("Регион")}</th>${[T("Коек"), T("Лежат дети"), T("Свободно"), T("Загрузка"), T("Коек"), T("Лежат дети"), T("Свободно"), T("Загрузка")].map(h => `<th class="n">${h}</th>`).join("")}</tr>
    ${r.rows.map(x => `<tr><td>${esc(rname(x.name))}</td>${x.basis !== "ch" ? `<td class="n muted" colspan="8">${T("нет отчёта за период")}</td>` : `<td class="n">${num(x.beds_flu)}</td><td class="n">${num(x.occupied)}</td><td class="n">${num(x.free)}</td><td class="n">${kidsPill(x.occupancy, th)}</td><td class="n">${num(x.icu_beds)}</td><td class="n">${num(x.icu_now)}</td><td class="n">${num(x.icu_free)}</td><td class="n">${kidsPill(x.icu_load, th)}</td>`}</tr>`).join("")}</table>` +
    (r.hot.length ? `<h3 class="mt">${T("Учреждения с высокой загрузкой")}</h3><table><tr><th>${T("Учреждение")}</th><th>${T("Регион")}</th><th class="n">${T("Загрузка")}</th><th class="n">${T("Свободно")}</th></tr>${r.hot.map(x => `<tr><td>${esc(x.name)}</td><td>${esc(rname(x.region))}${x.district === "Без района" ? "" : ", " + esc(x.district)}</td><td class="n"><span class="pill critical">${num(x.occupancy)}%</span></td><td class="n">${num(x.free)}</td></tr>`).join("")}</table>` : "");
}
