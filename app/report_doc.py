"""The report for the leadership in Word (Uzbek, Cyrillic): the text of a page or two built from the current figures, in the form of the monthly report of the Ministry:
the visits and the calls of the ambulance for the period, what has grown in the last 12 days, the patients in the hospitals, the regions and the hospitals that are overloaded, the very
severe patients. The figures that stand out are taken from the data (the highest values), so that the text is not about the same region every time. The document is made on the template
of the Ministry (app/assets/report_template.docx: the page, the margins, the font, the indent and the justification are those of the original); only the paragraphs are written here."""
import io
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from . import ems, forecast, stats
from .db import all_settings, today

TEMPLATE = Path(__file__).parent / "assets" / "report_template.docx"
NB = "\u00a0"
MONTH = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"]
# a region: (the name, the name with «in»); the Uzbek names are in the Cyrillic script of the report
REGION = {
    "Республика Каракалпакстан": ("Қорақалпоғистон", "Қорақалпоғистонда"), "Андижанская область": ("Андижон", "Андижонда"), "Бухарская область": ("Бухоро", "Бухорода"),
    "Джизакская область": ("Жиззах", "Жиззахда"), "Кашкадарьинская область": ("Қашқадарё", "Қашқадарёда"), "Навоийская область": ("Навоий", "Навоийда"),
    "Наманганская область": ("Наманган", "Наманганда"), "Самаркандская область": ("Самарқанд", "Самарқандда"), "Сурхандарьинская область": ("Сурхондарё", "Сурхондарёда"),
    "Сырдарьинская область": ("Сирдарё", "Сирдарёда"), "Ташкентская область": ("Тошкент вилояти", "Тошкент вилоятида"), "Ферганская область": ("Фарғона", "Фарғонада"),
    "Хорезмская область": ("Хоразм", "Хоразмда"), "город Ташкент": ("Тошкент шаҳри", "Тошкент шаҳрида"),
}
GROW_RATIO, GROW_MIN = 1.5, 10          # a region «has grown» when the daily figure is 1.5 times higher and not less than 10 a day
OVERLOAD = 2.0                           # a hospital is overloaded when it treats twice as many patients as the beds for flu
MIN_BEDS = 5                             # a hospital with fewer beds is not counted (a few beds make a ratio that says nothing)


class NoData(Exception):
    """There is nothing to write the report about."""


def num(x) -> str:
    return f"{int(round(x)):,}".replace(",", NB)


def dec(x: float) -> str:
    return (f"{x:.1f}".rstrip("0").rstrip(".")).replace(".", ",")


def day_txt(d: date) -> str:
    return f"{d.day} {MONTH[d.month - 1]}"


def count_base(n: int) -> str:
    """«437 мингта» / «120 та»: the count before the noun in the ablative («… чақириқдан»)."""
    return f"{num(n / 1000)}{NB}мингта" if n >= 1000 else f"{num(n)}{NB}та"


def count_poss(n: int) -> str:
    """«135 мингтаси» / «35 таси»: the share of the count."""
    return f"{num(n / 1000)}{NB}мингтаси" if n >= 1000 else f"{num(n)}{NB}таси"


def region_names(c) -> dict:
    out = {}
    for r in c.execute("SELECT id, name_ru FROM regions"):
        out[r["id"]] = REGION.get(r["name_ru"], (r["name_ru"], r["name_ru"]))
    return out


def _visits_growth(c, user, d1: date, end: date) -> float | None:
    """The change of the daily visits with flu against the same number of days before, % — over the facilities that reported on at least half of the days in both periods
    (the network grows: the plain totals would show the growth of the reporting, not of the disease). None without at least 3 such facilities."""
    n = (end - d1).days + 1
    p1, p2 = d1 - timedelta(days=n), d1 - timedelta(days=1)
    data = stats.load(c, user, p1.isoformat(), end.isoformat())["data"]
    cur = prev = 0.0
    k = 0
    for days in data.values():
        a = [v["visits_flu"] for d, v in days.items() if d1.isoformat() <= d <= end.isoformat() and "visits_flu" in v]
        b = [v["visits_flu"] for d, v in days.items() if p1.isoformat() <= d <= p2.isoformat() and "visits_flu" in v]
        if len(a) >= n / 2 and len(b) >= n / 2:
            cur, prev, k = cur + sum(a) / len(a), prev + sum(b) / len(b), k + 1
    if k < forecast.MIN_FAC or prev <= 0:
        return None
    return 100 * (cur - prev) / prev


def _ems_block(c, user, d1: date, end: date, rn: dict) -> dict:
    """The calls of the ambulance for the period and the growth of its daily hospitalisations over the last 12 days by regions."""
    data = ems.daily(c, user, min(d1, end - timedelta(days=11)).isoformat(), end.isoformat())          # the growth looks 12 days back, also when the period is shorter
    out: dict = {}
    sums = {"ems_calls": 0, "ems_orvi": 0, "ems_orvi_children": 0}
    last = ""
    for days in data.values():
        for d, v in days.items():
            last = max(last, d)
            if d >= d1.isoformat():
                for k in sums:
                    sums[k] += v.get(k, 0)
    if not last:
        return out
    out["sums"], out["last"] = sums, date.fromisoformat(last)
    e = out["last"]
    first_days = [(e - timedelta(days=11 - i)).isoformat() for i in range(3)]
    last_days = [(e - timedelta(days=2 - i)).isoformat() for i in range(3)]
    rows, nat_a, nat_b = [], 0.0, 0.0
    for rid, days in data.items():
        a = [days[d]["ems_hosp"] for d in first_days if d in days and "ems_hosp" in days[d]]
        b = [days[d]["ems_hosp"] for d in last_days if d in days and "ems_hosp" in days[d]]
        if len(a) < 2 or len(b) < 2:
            continue
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        nat_a, nat_b = nat_a + ma, nat_b + mb
        if ma > 0 and mb >= GROW_MIN and mb / ma >= GROW_RATIO:
            rows.append((mb - ma, rid, ma, mb))
    rows.sort(reverse=True)
    out["grown"] = [{"loc": rn[rid][1], "a": ma, "b": mb} for _, rid, ma, mb in rows[:3] if rid in rn]
    out["nat"] = (nat_a, nat_b) if nat_a > 0 and nat_b > 0 else None
    return out


def paragraphs(c, user, d1: str, d2: str) -> list[str]:
    """The paragraphs of the report in a light markup: **bold**. Raises NoData when the platform has nothing to write about."""
    st = all_settings(c)
    end_req = min(date.fromisoformat(d2), today())
    end = forecast.last_complete_day(end_req, st)
    start = min(date.fromisoformat(d1), end)
    n = (end - start).days + 1
    whole = user["regions"] is None
    rep = "республикада" if whole else "ҳудудда"
    rep_by = "республика бўйича" if whole else "ҳудуд бўйича"
    rn = region_names(c)
    period = f"Охирги **{n} кунда ({day_txt(start)}-{day_txt(end)})**"
    out: list[str] = []
    th = float(st.get("occ_elevated", 70))

    # the reports of the hospitals for the period
    tot = stats.aggregate(c, user, start.isoformat(), end.isoformat(), "all").get("all") or {}
    if tot.get("visits_flu"):
        v, inp = tot["visits_flu"], tot.get("visits_flu_inp")
        s = f"{period} шифохоналар ҳисоботига кўра грипп ва ЎРВИ билан **{num(v)}{NB}нафар** бемор мурожаат қилган"
        s += f", уларнинг **{num(inp)}{NB}нафари ({num(100 * inp / v)}{NB}фоизи)** шифохонага ётқизилган." if inp else "."
        g = _visits_growth(c, user, start, end)
        if g is not None:
            s += (f" Олдинги {n} кунга нисбатан мурожаатлар сони **{num(abs(g))}{NB}фоизга** {'ошган' if g > 0 else 'камайган'}." if abs(g) >= 1 else
                  f" Олдинги {n} кунга нисбатан мурожаатлар сони деярли ўзгармаган.")
        out.append(s)

    # the ambulance
    e = _ems_block(c, user, start, end, rn)
    ordinals = iter(["Биринчидан", "Иккинчидан", "Учинчидан"])
    if e:
        sm = e["sums"]
        if sm["ems_calls"] and sm["ems_orvi"]:
            s = (f"{'Шу даврда' if out else period} Тез тиббий ёрдамга {count_base(sm['ems_calls'])} чақириқдан {count_poss(sm['ems_orvi'])} (**{num(100 * sm['ems_orvi'] / sm['ems_calls'])}{NB}фоизи**) "
                 f"айнан грипп ва температура билан боғлиқ бўлган.")
            if sm["ems_orvi_children"]:
                s += f" Уларнинг {count_poss(sm['ems_orvi_children'])} (**{num(100 * sm['ems_orvi_children'] / sm['ems_orvi'])}{NB}фоизи**) ёш болаларда қайд этилди."
            out.append(s)
        if e.get("nat"):
            a, b = e["nat"]
            s = f"**{next(ordinals)}**, охирги 12 кунда тез ёрдам орқали кунлик госпитализация {rep_by} **{num(a)}{NB}нафардан {num(b)}{NB}нафарга** "
            s += f"{'ошган' if b > a else 'камайган'}"
            if e["grown"]:
                parts = []
                for r in e["grown"]:
                    ratio = r["b"] / r["a"]
                    how = f"{dec(ratio)}{NB}баробарга" if ratio >= 2 else f"{num(100 * (ratio - 1))}{NB}фоизга"
                    parts.append(f"**{r['loc']}** {how} ошган (**{num(r['a'])}{NB}нафардан {num(r['b'])}{NB}нафарга**)")
                s += ", шу жумладан " + ", ".join(parts)
            out.append(s + ".")

    # the patients in the hospitals on the last day
    today_txt = "бугунги кунда" if end == today() else f"{day_txt(end)} ҳолатига"
    ld = end.isoformat()
    now = stats.aggregate(c, user, ld, ld, "all").get("all") or {}
    reg = stats.aggregate(c, user, ld, ld, "region")
    if now.get("beds_occupied") is not None:
        s = f"**{next(ordinals)}**, {today_txt} шифохоналарда **{num(now['beds_occupied'])}{NB}нафар** бемор даволанаяпти."
        if now.get("occupancy") is not None:
            s += f" Ажратилган ўринларнинг банд бўлиши {rep_by} **{num(now['occupancy'])}{NB}фоизни** ташкил этади."
        out.append(s)
        hot = sorted(((v["occupancy"], rid) for rid, v in reg.items() if v.get("occupancy") is not None and v["occupancy"] >= th and rid in rn), reverse=True)[:5]
        if hot:
            out.append(", ".join(f"**{rn[rid][1]}** **{num(o)}{NB}фоиз**" for o, rid in hot) + " ажратилган ўринлар банд. Ушбу ҳудудларда яна қўшимча жойларни ташкил этиш чораларини кўриш зарур бўлади.")
        # the hospitals that treat many more patients than they have the beds for
        names = {r["id"]: (r["name_ru"], r["rid"]) for r in c.execute("SELECT f.id, f.name_ru, d.region_id AS rid FROM facilities f JOIN districts d ON d.id=f.district_id")}
        over = []
        for fid, days in stats.load(c, user, ld, ld)["data"].items():
            v = days.get(ld) or {}
            b, p = v.get("beds_flu"), v.get("beds_occupied")
            if b and p is not None and b >= MIN_BEDS and p >= OVERLOAD * b and fid in names:
                over.append((p / b, p - b, fid, b, p))
        if over:
            over.sort(key=lambda x: (-x[1], -x[0]))
            s = (f"Ажратилган ўринларни шифохоналар кесимида таҳлил қилсак, **{num(len(over))}{NB}та** шифохонада ажратилган ўринга нисбатан **{OVERLOAD:.0f}{NB}баробар ва ундан кўп** "
                 f"(энг юқориси **{dec(max(o[0] for o in over))}{NB}баробар**) беморлар даволанаётганлиги кузатилмоқда.")
            out.append(s)
            ex = [f"**«{names[fid][0]}»** ({rn[names[fid][1]][0] if names[fid][1] in rn else ''}) — **{num(b)}{NB}та** ўрин ажратилган, лекин **{num(p)}{NB}нафар** бемор" for _, _, fid, b, p in over[:5]]
            out.append("Мисол учун: " + "; ".join(ex) + " даволанмоқда.")
            out.append("Ушбу ҳудудларда зудлик билан грипп ўринларини ошириш, зарур дори-дармонлар заҳирасини шакллантириш керак бўлади.")
    # the very severe
    if now.get("extreme") is not None:
        ex_total = now["extreme"]
        if ex_total:
            top = sorted(((v["extreme"], rid) for rid, v in reg.items() if v.get("extreme") and rid in rn), reverse=True)[:3]
            rest = ex_total - sum(x for x, _ in top)
            parts = [f"{rn[rid][1]} **{num(x)}{NB}нафар**" for x, rid in top] + ([f"бошқа ҳудудларда **{num(rest)}{NB}нафар**"] if rest > 0 and top else [])
            s = f"**{next(ordinals)}**, {rep} **{num(ex_total)}{NB}нафар ўта оғир**" + (f" ({', '.join(parts)})" if parts else "") + " ҳолатдаги беморлар даволанаяпти."
        else:
            s = f"**{next(ordinals)}**, {rep} ўта оғир ҳолатдаги беморлар қайд этилмаган."
        if now.get("severe"):
            s += f" Оғир ҳолатдагилар сони — **{num(now['severe'])}{NB}нафар**."
        out.append(s)
    if not out:
        raise NoData()
    return out


def _runs(text: str) -> str:
    """«a **b** c» -> the runs of the paragraph with the bold fragments, the properties of the runs as in the template."""
    xml = []
    for i, part in enumerate(text.split("**")):
        if not part:
            continue
        b = "<w:b/><w:bCs/>" if i % 2 else ""
        xml.append(f'<w:r><w:rPr><w:rFonts w:eastAsia="Times New Roman" w:cstheme="minorHAnsi"/>{b}<w:color w:val="000000"/><w:sz w:val="32"/><w:szCs w:val="32"/>'
                   f'<w:lang w:val="uz-Cyrl-UZ" w:eastAsia="ru-RU"/></w:rPr><w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(xml)


def build(c, user, d1: str, d2: str) -> bytes:
    """The .docx of the report on the template of the Ministry."""
    body = "".join(f'<w:p><w:pPr><w:ind w:firstLine="567"/><w:jc w:val="both"/><w:rPr><w:sz w:val="32"/><w:szCs w:val="32"/><w:lang w:val="uz-Cyrl-UZ"/></w:rPr></w:pPr>{_runs(p)}</w:p>'
                   for p in paragraphs(c, user, d1, d2))
    out = io.BytesIO()
    with zipfile.ZipFile(TEMPLATE) as zi, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            data = zi.read(it.filename)
            if it.filename == "word/document.xml":
                data = data.decode("utf8").replace("{{BODY}}", body).encode("utf8")
            elif it.filename == "docProps/core.xml":
                now = today().isoformat() + "T00:00:00Z"
                s = data.decode("utf8")
                s = re.sub(r"(<dcterms:created[^>]*>)[^<]*", r"\g<1>" + now, s)
                s = re.sub(r"(<dcterms:modified[^>]*>)[^<]*", r"\g<1>" + now, s)
                data = s.encode("utf8")
            zo.writestr(it.filename, data)
    return out.getvalue()
