"""Forecast and early warning (§8). Everything is computed from the collected statistics and every forecast says how it was
made and how reliable it is. It is a tool of operational planning, not an epidemiological conclusion."""
from datetime import date, timedelta
from math import sqrt

from . import auth, stats
from .db import all_settings, today
from .translit import lat

METHOD = "Линейный тренд (метод наименьших квадратов) по последним дням с данными; значения не ниже нуля"
WINDOW = 14


def linreg(xs: list[float], ys: list[float]):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return 0.0, my, 0.0, 0.0
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    ss_res = sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - my) ** 2 for y in ys)
    r2 = 1 - ss_res / ss_tot if ss_tot else 1.0
    se = sqrt(ss_res / (n - 2)) if n > 2 else 0.0
    return b, a, r2, se


def reliability(n: int, r2: float) -> tuple[str, str]:
    if n < 5:
        return "low", "Низкая: данных меньше 5 дней"
    if n >= 10 and r2 >= 0.6:
        return "high", f"Высокая: {n} дней данных, тренд устойчив (R² = {r2:.2f})"
    return "medium", f"Средняя: {n} дней данных, R² = {r2:.2f}"


def project(series: dict[str, float], ref: date, horizon: int = 7) -> dict:
    """series: {iso date: value}. The next `horizon` days after the latest date with data."""
    pts = sorted(series.items())[-WINDOW:]
    n = len(pts)
    if n < 2:
        return {"n": n, "ok": False, "reliability": "low", "reliability_text": "Низкая: данных недостаточно для прогноза", "method": METHOD}
    last = date.fromisoformat(pts[-1][0])
    xs = [(date.fromisoformat(d) - last).days for d, _ in pts]
    ys = [float(v) for _, v in pts]
    b, a, r2, se = linreg(xs, ys)
    days = []
    for h in range(1, horizon + 1):
        y = max(a + b * h, 0.0)
        days.append({"date": (last + timedelta(days=h)).isoformat(), "value": round(y, 1), "low": round(max(y - 1.64 * se, 0), 1), "high": round(y + 1.64 * se, 1)})
    level, text = reliability(n, r2)
    return {"n": n, "ok": True, "current": ys[-1], "current_date": last.isoformat(), "slope": round(b, 2), "days": days, "reliability": level, "reliability_text": text, "r2": round(r2, 2), "method": METHOD}


def series_of(tot: dict, code: str) -> dict:
    return {d: t[code] for d, t in tot.items() if code in t}


def overview(c, user, ref: str | None = None, region_id=None, district_id=None, facility_id=None) -> dict:
    """Forecast of visits, hospitalisations, the patients in hospital, severe, extreme, discharges and of the bed load for 3 and 7 days."""
    ref_d = date.fromisoformat(ref) if ref else today()
    tot = stats.daily_totals(c, user, (ref_d - timedelta(days=WINDOW + 3)).isoformat(), ref_d.isoformat(), region_id, district_id, facility_id)
    out = {"ref": ref_d.isoformat(), "metrics": {}, "beds": None}
    active = {r["code"] for r in c.execute("SELECT code FROM indicators WHERE active=1")}
    for code in ("visits", "visits_flu", "visits_flu_inp", "beds_occupied", "disch", "severe", "extreme"):      # the figures of the questionnaire that have a daily course (the ones switched off are not forecast)
        if code in active:
            out["metrics"][code] = project(series_of(tot, code), ref_d)
    occ = out["metrics"].get("beds_occupied")
    if tot and occ and occ.get("ok"):                                          # the bed load: the patients who are in hospital are a stock, so its own trend is the forecast
        lastd = max(tot)
        flu = tot[lastd].get("beds_flu_occ", tot[lastd].get("beds_flu", 0))
        if flu and "beds_occupied" in tot[lastd]:
            days = [{"date": d["date"], "occupied": d["value"], "free": round(flu - d["value"], 1), "occupancy": round(100 * d["value"] / flu, 1), "deficit": round(max(d["value"] - flu, 0), 1)} for d in occ["days"][:7]]
            out["beds"] = {"current_date": lastd, "occupied": tot[lastd]["beds_occupied"], "beds_flu": flu, "days": days, "reliability": occ["reliability"], "reliability_text": occ["reliability_text"],
                           "method": "Тенденция числа больных, находящихся в стационаре, за последние дни"}
    return out


def _growth(tot: dict, code: str, ref_d: date, mode: str = "sum") -> tuple[float | None, float, float]:
    """(growth %, previous, last) of the last 3 days against the previous 3 days; None without enough data."""
    def win(a, b):
        return [tot[(ref_d - timedelta(days=i)).isoformat()][code] for i in range(a, b) if (ref_d - timedelta(days=i)).isoformat() in tot and code in tot[(ref_d - timedelta(days=i)).isoformat()]]
    last, prev = win(0, 3), win(3, 6)
    if len(last) < 2 or len(prev) < 2:
        return None, 0, 0
    f = (lambda x: sum(x)) if mode == "sum" else (lambda x: sum(x) / len(x))
    a, b = f(prev), f(last)
    if len(last) != len(prev) and mode == "sum":
        a, b = a / len(prev), b / len(last)
    return (None if a == 0 else round(100 * (b - a) / a, 1)), round(a, 1), round(b, 1)


MIN_FAC = 3     # fewer facilities with a full set of days than this: no percentage is claimed


def last_complete_day(ref_d: date, st: dict) -> date:
    """Today counts only after its deadline: before it the reports are still coming in, and the day looks like a fall (and the earlier days like a growth)."""
    from . import reports
    from .db import now_dt
    return ref_d - timedelta(days=1) if ref_d == today() and now_dt() <= reports.deadline(st, ref_d) else ref_d


def _growth_like(c, user, rid: int, code: str, ref_d: date, mode: str = "sum") -> tuple[float | None, float, float]:
    """(growth %, previous, last) of the last 3 days against the previous 3 days, counted over the facilities that reported on ALL the six days (like for like): when the number of the
    facilities that have reported changes from day to day, the plain total «grows» or «falls» although nothing has happened in the hospitals. None without enough facilities."""
    days = [(ref_d - timedelta(days=i)).isoformat() for i in range(6)]
    data = stats.load(c, user, days[-1], days[0], region_id=rid)["data"]
    series = [[by[d][code] for d in days] for by in data.values() if all(d in by and code in by[d] for d in days)]
    if len(series) < min(MIN_FAC, max(stats.facility_count(c, user, rid), 1)):
        return None, 0, 0
    sums = [sum(x[i] for x in series) for i in range(6)]
    f = (lambda x: sum(x)) if mode == "sum" else (lambda x: sum(x) / len(x))
    a, b = f(sums[3:]), f(sums[:3])
    return (None if a == 0 else round(100 * (b - a) / a, 1)), round(a, 1), round(b, 1)


def _uz_name(ru: str, uz: str) -> str:
    return lat(uz) if uz else ru


def alerts(c, user, ref: str | None = None, lang: str = "ru") -> list[dict]:
    """The warnings of §8.3 for the regions of the person: growth, severe cases, hospitalisations, occupancy, bed shortage, missing reports.
    lang 'uz': the text is written in Uzbek (Latin) with the Uzbek names of the territories; `scope` stays the Russian name of the region (the key the page maps to a name)."""
    st = all_settings(c)
    ref_d = date.fromisoformat(ref) if ref else today()
    uz = lang == "uz"
    names = {r["id"]: r["name_ru"] for r in c.execute("SELECT id, name_ru FROM regions WHERE active=1 ORDER BY sort")}
    shown = {r["id"]: (_uz_name(r["name_ru"], r["name_uz"]) if uz else r["name_ru"]) for r in c.execute("SELECT id, name_ru, name_uz FROM regions")}
    out = []

    def add(level, kind, scope, text, **kw):
        out.append({"level": level, "kind": kind, "scope": scope, "text": text, **kw})

    gref = last_complete_day(ref_d, st)
    for rid, name in names.items():
        if not auth.sees_region(user, rid):
            continue
        sname = shown[rid]
        tot = stats.daily_totals(c, user, (ref_d - timedelta(days=WINDOW)).isoformat(), ref_d.isoformat(), rid)
        if not tot:
            continue
        for code, label, label_uz, key, mode, absmin in (("visits", "обращений", "murojaatlar", "growth_warn_pct", "sum", 0), ("severe", "тяжёлых пациентов", "og‘ir ahvoldagi bemorlar", "severe_growth_pct", "mean", 1),
                                                         ("extreme", "крайне тяжёлых пациентов", "o‘ta og‘ir ahvoldagi bemorlar", "severe_growth_pct", "mean", 2), ("visits_flu_inp", "госпитализаций", "yotqizilganlar", "hosp_growth_pct", "sum", 0)):
            g, a, b = _growth_like(c, user, rid, code, gref, mode)
            if g is None or abs(b - a) < absmin:
                continue
            crit = float(st["growth_crit_pct"])
            if g >= float(st[key]):
                text = (f"{'Diqqat! ' if g < crit else 'Xavotirli holat! '}«{sname}» bo‘yicha so‘nggi 3 kunda {label_uz} soni oldingi taqqoslanadigan davrga nisbatan {g:g}% ga oshgani qayd etilmoqda ({a:g} → {b:g})." if uz else
                        f"{'Внимание! ' if g < crit else 'Тревога! '}В регионе «{name}» за последние 3 дня отмечается увеличение количества {label} на {g:g}% относительно предыдущего сопоставимого периода ({a:g} → {b:g}).")
                add("critical" if g >= crit else "warning", "growth_" + code, name, text, region_id=rid, value=g)
        lastd = max(tot)
        t = tot[lastd]
        occ = t.get("occupancy")
        if occ is not None:
            if occ >= float(st["occ_critical"]):
                add("critical", "occupancy", name, f"O‘rinlar bandligi kritik: «{sname}» bo‘yicha gripp va ORVI bilan kasallangan bemorlar uchun ajratilgan o‘rinlarning {occ:g}% band ({lastd} holatiga)." if uz
                    else f"Критическая загрузка коек: в регионе «{name}» занято {occ:g}% коек для больных гриппом (на {lastd}).", region_id=rid, value=occ)
            elif occ >= float(st["occ_elevated"]):
                add("warning", "occupancy", name, f"Yuklama oshgan: «{sname}» bo‘yicha gripp va ORVI bilan kasallangan bemorlar uchun ajratilgan o‘rinlarning {occ:g}% band ({lastd} holatiga)." if uz
                    else f"Повышенная нагрузка: в регионе «{name}» занято {occ:g}% коек для больных гриппом (на {lastd}).", region_id=rid, value=occ)
        ov = overview(c, user, ref_d.isoformat(), rid)
        b = ov.get("beds")
        if b:
            d3 = b["days"][2]
            if d3["deficit"] > 0 or d3["occupancy"] >= 100:
                rel = b["reliability_text"].split(":")[0].lower()
                add("critical", "bed_risk", name, f"O‘rinlar yetishmasligi xavfi: «{sname}» bo‘yicha 3 kundan so‘ng {d3['occupied']:g} o‘rin talab etilishi kutilmoqda, ajratilgani {b['beds_flu']:g} o‘rin. Prognoz ishonchliligi: {RELIABILITY_UZ.get(rel, rel)}." if uz
                    else f"Риск нехватки коек: в регионе «{name}» через 3 дня ожидается потребность {d3['occupied']:g} коек при {b['beds_flu']:g} выделенных. Надёжность прогноза: {rel}.", region_id=rid, value=d3["occupancy"])
    # facilities with a very high occupancy on the latest day
    last = stats.latest_date(c, user, ref_d.isoformat())
    if last:
        thr = float(st["fac_occ_warn"])
        for fid, t in stats.aggregate(c, user, last, last, "facility").items():
            if t.get("occupancy") is not None and t["occupancy"] >= thr:
                f = c.execute("SELECT f.name_ru, f.name_uz, r.name_ru AS region, r.name_uz AS region_uz FROM facilities f JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id WHERE f.id=?", (fid,)).fetchone()
                add("warning", "facility_occupancy", f["region"], f"Ogohlantirish! «{_uz_name(f['name_ru'], f['name_uz'])}» muassasasida ({_uz_name(f['region'], f['region_uz'])}) gripp va ORVI bilan kasallangan bemorlarni yotqizish uchun ajratilgan o‘rinlarning {t['occupancy']:g}% band." if uz
                    else f"Предупреждение! В учреждении «{f['name_ru']}» ({f['region']}) занято {t['occupancy']:g}% коек, выделенных для госпитализации больных гриппом.", facility_id=fid, value=t["occupancy"])
    from . import ems
    out += ems.alerts(c, user, ref_d, lang)                          # the ambulance calls grow: comes before the admissions
    out.sort(key=lambda a: (0 if a["level"] == "critical" else 1, a["scope"]))
    return out


RELIABILITY_UZ = {"низкая": "past", "средняя": "o‘rtacha", "высокая": "yuqori"}


def missing_reports_alerts(c, user, d: str, st: dict | None = None, lang: str = "ru") -> list[dict]:
    """After the deadline: how many facilities have not reported, by region."""
    from . import reports
    st = st or all_settings(c)
    ctl = reports.control(c, user, d, st=st)
    if not ctl["overdue"]:
        return []
    by = {}
    for r in ctl["rows"]:
        if r["state"] == "overdue":
            by.setdefault(r["region"], []).append(r["facility"])
    uzn = {r["name_ru"]: _uz_name(r["name_ru"], r["name_uz"]) for r in c.execute("SELECT name_ru, name_uz FROM regions")} if lang == "uz" else {}
    return [{"level": "warning", "kind": "missing_report", "scope": reg, "count": len(f),
             "text": f"{d} sanasi uchun «{uzn.get(reg, reg)}» hududidagi {len(f)} muassasadan hisobot yo‘q." if lang == "uz" else f"Нет отчёта за {d} от {len(f)} учреждений региона «{reg}»."} for reg, f in sorted(by.items())]
