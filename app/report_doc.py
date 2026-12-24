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


def day_from(d: date) -> str:
    """«8 декабрдан»: the month without the soft sign before the ending."""
    return f"{d.day} {MONTH[d.month - 1].rstrip('ь')}дан"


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


LAT = {"a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж", "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р", "s": "с",
       "t": "т", "u": "у", "v": "в", "x": "х", "y": "й", "z": "з"}
DIGRAPH = [("o‘", "ў"), ("g‘", "ғ"), ("sh", "ш"), ("ch", "ч"), ("ng", "нг"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ye", "е")]


def cyr(name: str) -> str:
    """A facility is stored as it was typed: some names are in the Latin script. The report is in Cyrillic, so such a name is written in Cyrillic (the usual rules of the Uzbek alphabet)."""
    if re.search("[А-Яа-яЁёЎўҚқҒғҲҳ]", name) or not re.search("[A-Za-z]", name):
        return name
    t = re.sub("[ʻʼ’‘`']", "‘", name)
    out, i = [], 0
    while i < len(t):
        for lat, c in DIGRAPH:
            if t[i:i + len(lat)].lower() == lat:
                out.append(c.upper() if t[i].isupper() else c)
                i += len(lat)
                break
        else:
            ch = t[i]
            if ch.lower() == "e" and (i == 0 or not t[i - 1].isalpha()):
                out.append("Э" if ch.isupper() else "э")
            elif ch.lower() in LAT:
                out.append(LAT[ch.lower()].upper() if ch.isupper() else LAT[ch.lower()])
            elif ch != "‘":
                out.append(ch)
            i += 1
    return "".join(out)


def dec_label(row: dict) -> str:
    a, b = date.fromisoformat(row["start"]), date.fromisoformat(row["end"])
    return f"{MONTH[a.month - 1]} {a.day}-{b.day}"


def _coverage(data: dict, start: date, end: date, total: int, visible: list) -> dict:
    """How complete the reports are: the facilities that sent a report on each day, the lowest day and the facilities that sent nothing for the whole period."""
    per_day: dict = {}
    seen = set()
    for fid, days in data.items():
        for d, v in days.items():
            if start.isoformat() <= d <= end.isoformat() and "visits_flu" in v:
                per_day[d] = per_day.get(d, 0) + 1
                seen.add(fid)
    low = min(per_day.items(), key=lambda x: x[1]) if per_day else None
    silent = [fid for fid in visible if fid not in seen]
    return {"days": per_day, "seen": len(seen), "silent": silent, "low": low, "total": total}


def _kids_flow(data: dict, sd: str, ed: str) -> list[str]:
    """The children who came and were admitted in the period, by the questionnaire that asks about them (a day of a facility counts when it has both figures)."""
    som = new = preg = 0
    first = ""
    for days in data.values():
        for d, v in days.items():
            if sd <= d <= ed and "visits_som" in v and "som_new" in v:
                som, new, preg = som + v["visits_som"], new + v["som_new"], preg + v.get("preg_new", 0)
                first = min(first or d, d)
    if not som:
        return []
    s = (f"{day_from(date.fromisoformat(first))} бошлаб " if first > sd else "") + f"соматик касаллиги бор болаларнинг **{num(som)}{NB}нафари** мурожаат қилган, шундан **{num(new)}{NB}нафари ({num(100 * new / som)}{NB}фоизи)** шифохонага ётқизилган."
    if preg:
        s += f" Грипп ва ЎРВИ билан **{num(preg)}{NB}нафар** ҳомиладор аёл ётқизилган."
    return [s[0].upper() + s[1:]]


def _kids_state(now: dict, reg: dict, rn: dict, ordinals, gist: list) -> list[str]:
    """The intensive care for the children, the very severe ones who lie outside it, the pregnant women: the last day."""
    out, nf = [], f"{NB}нафар"
    if now.get("icu_load") is not None:
        s = f"**{next(ordinals)}**, болалар реанимациясида **{num(now['icu_now'])}{nf}** бола ётибди, ўринларнинг **{num(now['icu_load'])}{NB}фоизи** банд, **{num(now['icu_free'])}{NB}та** ўрин бўш."
        full = sorted(((v["icu_load"], rid) for rid, v in reg.items() if (v.get("icu_load") or 0) >= 90 and rid in rn), reverse=True)[:4]
        if full:
            s += " Энг банд ҳудудлар: " + ", ".join(f"{rn[rid][0]} (**{num(o)}{NB}фоиз**)" for o, rid in full) + "."
            gist.append("болалар реанимацияси тўлиб бормоқда: " + ", ".join(rn[rid][0] for _, rid in full))
        out.append(s)
    x = now.get("som_extreme") or 0
    s = f"Соматик бўлимларда **{num(now.get('som_severe'))}{nf}** бола оғир аҳволда." if now.get("som_severe") else ""
    if x:
        top = sorted(((v["som_extreme"], rid) for rid, v in reg.items() if v.get("som_extreme") and rid in rn), reverse=True)[:3]
        s += (" " if s else "") + f"**{num(x)}{nf} ўта оғир** бола реанимациядан ташқарида ётибди" + (" (" + ", ".join(f"{rn[rid][1]} **{num(n)}{nf}**" for n, rid in top) + ")" if top else "") + ": уларни реанимацияга ўтказиш масаласини зудлик билан ҳал қилиш зарур."
        gist.insert(0, f"{num(x)}{nf} ўта оғир бола реанимациядан ташқарида")
    if s:
        out.append(s)
    if now.get("preg_now"):
        s = f"Грипп ва ЎРВИ билан **{num(now['preg_now'])}{nf}** ҳомиладор аёл даволанаяпти"
        s += f", шундан **{num(now['preg_heavy'])}{nf}** оғир ва ўта оғир аҳволда." if now.get("preg_heavy") else ", оғир ҳолатдагилар йўқ."
        out.append(s)
    return out


def paragraphs(c, user, d1: str, d2: str) -> list[str]:
    """The paragraphs of the report in a light markup: **bold**. Raises NoData when the platform has nothing to write about."""
    st = all_settings(c)
    end_req = min(date.fromisoformat(d2), today())
    end = forecast.last_complete_day(end_req, st)
    start = min(date.fromisoformat(d1), end)
    whole = user["regions"] is None
    rep = "республикада" if whole else "ҳудудда"
    rep_by = "республика бўйича" if whole else "ҳудуд бўйича"
    rn = region_names(c)
    th, crit = float(st.get("occ_elevated", 70)), float(st.get("occ_critical", 85))
    fac = {r["id"]: (r["name_ru"], r["rid"]) for r in c.execute("SELECT f.id, f.name_ru, d.region_id AS rid FROM facilities f JOIN districts d ON d.id=f.district_id")}
    data = stats.load(c, user, start.isoformat(), end.isoformat())["data"]
    w, a = stats._where(user, None, None, None)
    visible = [r["id"] for r in c.execute(f"SELECT f.id FROM facilities f JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id WHERE {w}", a)]      # the facilities the user sees
    total = len(visible)
    out: list[str] = []
    gist: list[str] = []                                                                           # the points of the conclusion

    # the first day the reports are complete enough: the network joins in the first days and the early totals are not the disease
    per = {}
    for days in data.values():
        for d, v in days.items():
            if "visits_flu" in v:
                per[d] = per.get(d, 0) + 1
    asked = start
    if per:
        full = 0.8 * max(per.values())
        first = next((d for d in sorted(per) if per[d] >= full), None)
        if first and date.fromisoformat(first) > start:
            start = date.fromisoformat(first)
    n = (end - start).days + 1
    period = f"Охирги **{n} кунда ({day_txt(start)}-{day_txt(end)})**"
    sd, ed = start.isoformat(), end.isoformat()

    # the visits and the hospitalised: the shares only over the facility-days that have both figures (the question about the hospitalised is newer than the question about the visits)
    vis = vis_inp = inp = ch = pg = ch_base = 0
    inp_from = ""
    for days in data.values():
        for d, v in days.items():
            if not (sd <= d <= ed) or "visits_flu" not in v:
                continue
            vis += v["visits_flu"]
            if "visits_flu_inp" in v:
                vis_inp += v["visits_flu"]
                inp += v["visits_flu_inp"]
                inp_from = d if not inp_from or d < inp_from else inp_from
                if "visits_inp_children" in v:
                    ch_base += v["visits_flu_inp"]
                    ch += v["visits_inp_children"]
                    pg += v.get("visits_inp_pregnant", 0)
    if vis:
        s = f"{period} шифохоналар ҳисоботига кўра грипп ва ЎРВИ билан **{num(vis)}{NB}нафар** бемор мурожаат қилган."
        if start > asked:
            s += f" Ҳисоботлар {day_from(start)} бошлаб етарли тўлиқликда келмоқда, шу сабабли ундан олдинги кунлар ҳисобга олинмади."
        if inp and vis_inp:
            s += (f" {day_from(date.fromisoformat(inp_from))} бошлаб (ётқизилганлар бўйича маълумот шу кундан тўлиқ) " if inp_from > sd else " ") + f"мурожаат қилганларнинг **{num(100 * inp / vis_inp)}{NB}фоизи** — **{num(inp)}{NB}нафари** шифохонага ётқизилган."
        out.append(s)
        if ch_base and ch:
            s = f"Ётқизилган беморларнинг **{num(100 * ch / ch_base)}{NB}фоизини ({num(ch)}{NB}нафар)** ёш болалар"
            s += f", **{num(pg)}{NB}нафарини** ҳомиладор аёллар ташкил этади." if pg else " ташкил этади."
            out.append(s)
        out += _kids_flow(data, sd, ed)
        g = _visits_growth(c, user, end - timedelta(days=9), end)
        if g is not None and abs(g) >= 1:
            out.append(f"Охирги 10 кунда кунлик мурожаатлар сони олдинги 10 кунга нисбатан **{num(abs(g))}{NB}фоизга** {'ошган' if g > 0 else 'камайган'} (бир хил ҳисобот берган муассасалар бўйича).")
            if g > 0:
                gist.append(f"кунлик мурожаатлар {num(g)}{NB}фоизга ўсмоқда")

    # the ambulance
    e = _ems_block(c, user, start, end, rn)
    ordinals = iter(["Биринчидан", "Иккинчидан", "Учинчидан", "Тўртинчидан", "Бешинчидан"])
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
            s = f"**{next(ordinals)}**, охирги 12 кунда тез ёрдам орқали кунлик госпитализация {rep_by} **{num(a)}{NB}нафардан {num(b)}{NB}нафарга** {'ошган' if b > a else 'камайган'}"
            if e["grown"]:
                parts = []
                for r in e["grown"]:
                    ratio = r["b"] / r["a"]
                    how = f"{dec(ratio)}{NB}баробарга" if ratio >= 2 else f"{num(100 * (ratio - 1))}{NB}фоизга"
                    parts.append(f"**{r['loc']}** {how} ошган (**{num(r['a'])}{NB}нафардан {num(r['b'])}{NB}нафарга**)")
                s += ", шу жумладан " + ", ".join(parts)
                gist.append(f"тез ёрдам госпитализацияси {', '.join(r['loc'] for r in e['grown'])} ҳудудларида кескин ошмоқда")
            out.append(s + ".")

    # the patients in the hospitals on the last day
    today_txt = "бугунги кунда" if end == today() else f"{day_txt(end)} ҳолатига"
    ld = end.isoformat()
    now = stats.aggregate(c, user, ld, ld, "all").get("all") or {}
    reg = stats.aggregate(c, user, ld, ld, "region")
    kids = now.get("basis") == "ch"                                     # the questionnaire about the children: other words for the same places of the text
    beds_w = "соматик болалар ўринлари" if kids else "ажратилган ўринлар"
    if kids or now.get("beds_occupied") is not None:
        if kids:
            s = f"**{next(ordinals)}**, {day_txt(end)} соат 24:00 ҳолатига шифохоналарда **{num(now['som_total'])}{NB}нафар** соматик касаллиги бор бола даволанаяпти"
            s += f", шундан **{num(now['icu_som'])}{NB}нафари** реанимацияда." if now.get("icu_som") else "."
            if now.get("occupancy") is not None:
                s += f" Соматик болалар ўринларининг (захира билан) банд бўлиши {rep_by} **{num(now['occupancy'])}{NB}фоизни** ташкил этади."
            if now.get("beds_reserve"):
                s += f" Бошқа бўлимлардан **{num(now['beds_reserve'])}{NB}та** захира ўрин ажратилган."
        else:
            s = f"**{next(ordinals)}**, {today_txt} шифохоналарда **{num(now['beds_occupied'])}{NB}нафар** бемор даволанаяпти."
            if now.get("occupancy") is not None:
                s += f" Ажратилган ўринларнинг банд бўлиши {rep_by} **{num(now['occupancy'])}{NB}фоизни** ташкил этади."
        out.append(s)
        hot = sorted(((v["occupancy"], rid) for rid, v in reg.items() if v.get("occupancy") is not None and v["occupancy"] >= th and rid in rn), reverse=True)[:5]
        if hot:
            out.append(", ".join(f"**{rn[rid][1]}** **{num(o)}{NB}фоиз**" for o, rid in hot) + f" {beds_w} банд. Ушбу ҳудудларда яна қўшимча жойларни ташкил этиш чораларини кўриш зарур бўлади.")
            gist.append(f"ўринлар энг банд ҳудудлар — {', '.join(rn[rid][0] for _, rid in hot[:3])}")
        over, above = [], 0
        for fid, days in stats.load(c, user, ld, ld)["data"].items():
            v = days.get(ld) or {}
            b, p = (v.get("beds_som", 0) + v.get("beds_reserve", 0), v.get("som_now")) if kids else (v.get("beds_flu"), v.get("beds_occupied"))
            if b and p is not None and b >= MIN_BEDS and fid in fac:
                above += p > b
                if p >= OVERLOAD * b:
                    over.append((p / b, p - b, fid, b, p))
        if above:
            s = f"**{num(above)}{NB}та** шифохонада {'болалар сони соматик ўринлардан' if kids else 'беморлар сони ажратилган ўринлардан'} ортиқ"
            if over:
                s += f", шундан **{num(len(over))}{NB}тасида** ажратилган ўринга нисбатан **{OVERLOAD:.0f}{NB}баробар ва ундан кўп** (энг юқориси **{dec(max(o[0] for o in over))}{NB}баробар**) бемор даволанмоқда"
            out.append(s + ".")
            gist.append(f"{num(above)}{NB}та шифохонада ўринлар етишмайди")
        if over:
            over.sort(key=lambda x: (-x[1], -x[0]))
            ex = [f"**«{cyr(fac[fid][0])}»** ({rn[fac[fid][1]][0] if fac[fid][1] in rn else ''}) — **{num(b)}{NB}та** ўрин {'бор' if kids else 'ажратилган'}, лекин **{num(p)}{NB}нафар** {'бола' if kids else 'бемор'}{' (маълумот аниқлаштирилсин)' if p / b > 3 else ''}"
                  for _, _, fid, b, p in over[:5]]
            out.append("Мисол учун: " + "; ".join(ex) + " даволанмоқда.")
            out.append("Ушбу ҳудудларда зудлик билан ўринларни ошириш, зарур дори-дармонлар заҳирасини шакллантириш керак бўлади.")
    if kids:
        out += _kids_state(now, reg, rn, ordinals, gist)
    # the very severe
    if not kids and now.get("extreme") is not None:
        ex_total = now["extreme"]
        if ex_total:
            top = sorted(((v["extreme"], rid) for rid, v in reg.items() if v.get("extreme") and rid in rn), reverse=True)[:3]
            rest = ex_total - sum(x for x, _ in top)
            parts = [f"{rn[rid][1]} **{num(x)}{NB}нафар**" for x, rid in top] + ([f"бошқа ҳудудларда **{num(rest)}{NB}нафар**"] if rest > 0 and top else [])
            s = f"**{next(ordinals)}**, {rep} **{num(ex_total)}{NB}нафар ўта оғир**" + (f" ({', '.join(parts)})" if parts else "") + " ҳолатдаги беморлар даволанаяпти."
            gist.append(f"{num(ex_total)}{NB}нафар ўта оғир бемор" + (f" ({rn[top[0][1]][1]} {num(top[0][0])}{NB}нафар)" if top else ""))
        else:
            s = f"**{next(ordinals)}**, {rep} ўта оғир ҳолатдаги беморлар қайд этилмаган."
        if now.get("severe"):
            s += f" Оғир ҳолатдагилар сони — **{num(now['severe'])}{NB}нафар**."
        out.append(s)

    # the forecast of the bed load (decades)
    try:
        fc = forecast.decades(c, user, ref=ld)
    except Exception:
        fc = {}
    rows = [r for r in fc.get("rows", []) if r.get("forecast") and r.get("occupancy") is not None] if fc.get("ok") else []
    if rows:
        pick = [rows[0]]
        for cond in (lambda r: r["occupancy"] >= crit, lambda r: r["occupancy"] >= 100):
            hit = next((r for r in rows if cond(r)), None)
            if hit and hit not in pick:
                pick.append(hit)
        if len(pick) == 1 and rows[-1] is not pick[0]:
            pick.append(rows[-1])
        parts = [f"{dec_label(r)} — **{num(r['occupancy'])}{NB}фоиз** ({num(r['occupancy_low'])}-{num(r['occupancy_high'])}{NB}фоиз)" for r in pick]
        s = f"Прогнозга кўра, {'соматик болалар ўринларининг' if kids else 'грипп ва ЎРВИ учун ажратилган ўринларнинг'} банд бўлиши: " + "; ".join(parts) + "."
        if fc.get("reliability") == "low":
            s += " Прогноз ишончлилиги паст, чунки кузатув даври қисқа."
        over100 = next((r for r in rows if r["occupancy"] >= 100), None)
        if over100:
            s += f" **{dec_label(over100)}** декадасидан бошлаб {beds_w} етишмай қолиши кутилмоқда, шу сабабли ўринлар сонини олдиндан кўпайтириш зарур."
            gist.insert(0, f"прогнозга кўра {dec_label(over100)} декадасидан ўринлар етишмайди ({num(over100['occupancy'])}{NB}фоиз)")
        elif next((r for r in rows if r["occupancy"] >= crit), None):
            hit = next(r for r in rows if r["occupancy"] >= crit)
            gist.insert(0, f"прогнозга кўра {dec_label(hit)} декадасида ўринлар бандлиги {num(hit['occupancy'])}{NB}фоизга етади")
        out.append(s)

    # how complete the data is: the reader must know how far to trust the figures
    cov = _coverage(data, start, end, total, visible)
    if cov["seen"] and total:
        s = f"Маълумотлар тўлиқлиги: тизимдаги **{num(total)}{NB}та** муассасадан **{num(cov['seen'])}{NB}таси ({num(100 * cov['seen'] / total)}{NB}фоиз)** ҳисобот даврида ҳисобот топширган"
        if cov["silent"]:
            nm = ", ".join(f"«{cyr(fac[f][0])}»" for f in cov["silent"][:3] if f in fac)
            s += f"; **{num(len(cov['silent']))}{NB}та** муассаса ҳисобот топширмаган" + (f" ({nm})" if nm else "")
        s += "."
        if cov["low"]:
            d, k = cov["low"]
            s += f" Энг паст қамров — {day_txt(date.fromisoformat(d))} ({num(100 * k / total)}{NB}фоиз)."
        out.append(s)
        if cov["silent"]:
            gist.append(f"{num(len(cov['silent']))}{NB}та муассаса ҳисобот бермаган")
    if not out:
        raise NoData()
    if gist:
        out.append("**Хулоса:** " + "; ".join(f"{i}) {g}" for i, g in enumerate(gist[:5], 1)) + ".")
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
