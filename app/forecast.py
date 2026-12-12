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


# ---------------------------------------------------------------- decades (the first ten days of the month and the others)
DEC_HORIZON = 6          # decades ahead: two months, so that the first decades of the next two months are covered
DEC_FIT = 9              # the fit looks at most this many last decades
MONTHS = {"ru": ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
          "uz": ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]}


def decade_bounds(d: date) -> tuple[date, date, int]:
    """(first day, last day, number 1..3) of the decade of the date: 1-10, 11-20, 21-end of the month."""
    k = 1 if d.day <= 10 else 2 if d.day <= 20 else 3
    first = d.replace(day=(1, 11, 21)[k - 1])
    last = d.replace(day=10 if k == 1 else 20) if k < 3 else ((d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1))
    return first, last, k


def month_name(y: int, m: int, lang: str = "ru") -> str:
    return f"{MONTHS['uz' if lang == 'uz' else 'ru'][m - 1].capitalize()} {y}"


def _trend(points: list[tuple[int, float]], steps: list[int], floor: float = 0.0, cap: float | None = None) -> dict:
    """Straight line through (index of decade, value): {step: (value, low, high)} and how reliable it is. The interval widens with the distance."""
    n = len(points)
    if n < 3:
        return {"ok": False, "n": n, "level": "low", "r2": 0.0, "fc": {}}
    b, a, r2, se = linreg([float(x) for x, _ in points], [y for _, y in points])
    fc = {}
    for k in steps:
        y = a + b * k
        w = 1.64 * se * (1 + 0.15 * max(k - points[-1][0], 0))
        hi = y + w if cap is None else min(y + w, cap)
        fc[k] = (min(max(y, floor), cap if cap is not None else 1e18), max(y - w, floor), max(hi, floor))
    level = "low" if n < 4 else "high" if n >= 6 and r2 >= 0.6 else "medium"
    return {"ok": True, "n": n, "level": level, "r2": round(r2, 2), "slope": round(b, 2), "fc": fc}


def decades(c, user, ref: str | None = None, region_id=None, district_id=None, facility_id=None) -> dict:
    """The figures by decades of the months (1-10, 11-20, 21-end) and the forecast of the next six: the visits with flu and ARVI, the hospitalised, the beds and the bed load.
    The visits and the hospitalised are the sums of the days (what the facilities that sent a report in those days reported); the beds are the beds of the last day, the load is the mean of the days.
    The forecast is a straight line through the daily means of the decades, brought to the same share of the facilities that reported (the network grows into the system: without it the line would
    only follow the growth of the coverage) and then back to the coverage of today, so that it is comparable with the figures above it."""
    st = all_settings(c)
    ref_d = date.fromisoformat(ref) if ref else today()
    gref = last_complete_day(ref_d, st)
    first_row = c.execute("SELECT MIN(report_date) AS d FROM reports").fetchone()
    out = {"ref": ref_d.isoformat(), "last_day": gref.isoformat(), "rows": [], "first": [], "ok": False, "reliability": "low", "method": "decades", "metrics": {}}
    if not first_row or not first_row["d"]:
        return out
    start = max(date.fromisoformat(first_row["d"]), gref - timedelta(days=730))
    tot = stats.daily_totals(c, user, start.isoformat(), gref.isoformat(), region_id, district_id, facility_id)
    if not tot:
        return out
    fac_n = max(stats.facility_count(c, user, region_id, district_id, facility_id), 1)
    active = {r["code"] for r in c.execute("SELECT code FROM indicators WHERE active=1")}
    flows = [k for k in ("visits_flu", "visits_flu_inp") if k in active]
    rows, idx = [], 0
    d = decade_bounds(date.fromisoformat(min(tot)))[0]
    while d <= gref:                                                  # the decades with data: from the first day of the reporting up to the last full day
        a, b, k = decade_bounds(d)
        days = [x for x in (a + timedelta(days=i) for i in range((min(b, gref) - a).days + 1)) if x.isoformat() in tot]
        if days:
            t = [tot[x.isoformat()] for x in days]
            cov = min(sum(x["n"] for x in t) / len(t) / fac_n, 1.0)
            row = {"year": a.year, "month": a.month, "dec": k, "start": a.isoformat(), "end": b.isoformat(), "len": (b - a).days + 1, "days": len(days), "complete": b <= gref,
                   "forecast": False, "index": idx, "coverage": round(100 * cov, 1), "label": f"{a.day}–{b.day}.{a.month:02d}"}
            for code in flows:
                v = [x[code] for x in t if code in x]
                row[code] = sum(v) if v else None
                row[code + "_day"] = (sum(v) / len(v)) if v else None       # the mean day (the base of the forecast)
            occ = [x["occupancy"] for x in t if x.get("occupancy") is not None]
            row["occupancy"] = round(sum(occ) / len(occ), 1) if occ else None
            last = t[-1]
            row["beds_flu"], row["beds_flu_occ"], row["beds_occupied"] = last.get("beds_flu"), last.get("beds_flu_occ"), last.get("beds_occupied")
            row["cov_f"] = cov
            rows.append(row)
        idx += 1
        d = b + timedelta(days=1)
    out["rows"] = rows
    if not rows:
        return out
    # the forecast: the next decades after the last one that has data
    fit_rows = [r for r in rows if r["days"] >= 3][-DEC_FIT:]                # a decade with one or two days of data is no base for anything
    last_idx, cov_now, steps = rows[-1]["index"], (fit_rows[-1] if fit_rows else rows[-1])["cov_f"] or 0.0, []
    d, k = decade_bounds(date.fromisoformat(rows[-1]["end"]) + timedelta(days=1))[0], 1
    while len(steps) < DEC_HORIZON:
        a, b, kk = decade_bounds(d)
        steps.append((last_idx + k, a, b, kk))
        d, k = b + timedelta(days=1), k + 1
    fits = {}
    for code in flows:
        pts = [(r["index"], r[code + "_day"] / r["cov_f"]) for r in fit_rows if r.get(code + "_day") is not None and r["cov_f"] > 0.05]
        fits[code] = _trend(pts, [s[0] for s in steps])
    occ_pts = [(r["index"], r["occupancy"]) for r in fit_rows if r["occupancy"] is not None]
    fits["occupancy"] = _trend(occ_pts, [s[0] for s in steps], 0.0, 150.0)
    base = next((r for r in reversed(rows) if r.get("beds_flu_occ")), rows[-1])
    can = any(f["ok"] for f in fits.values())                     # nothing to forecast from: no rows of the forecast at all (empty rows with the beds only would only confuse)
    for i, (ix, a, b, kk) in enumerate(steps if can else []):
        row = {"year": a.year, "month": a.month, "dec": kk, "start": a.isoformat(), "end": b.isoformat(), "len": (b - a).days + 1, "days": 0, "complete": False, "forecast": True, "index": ix,
               "coverage": None, "label": f"{a.day}–{b.day}.{a.month:02d}"}
        for code in flows:
            f = fits[code]["fc"].get(ix)
            if f:
                n = row["len"] * cov_now
                row[code], row[code + "_low"], row[code + "_high"] = round(f[0] * n), round(f[1] * n), round(f[2] * n)
            else:
                row[code] = None
        f = fits["occupancy"]["fc"].get(ix)
        row["occupancy"] = round(f[0], 1) if f else None
        row["occupancy_low"], row["occupancy_high"] = (round(f[1], 1), round(f[2], 1)) if f else (None, None)
        row["beds_flu"] = base.get("beds_flu")                                   # the beds are taken as they are now: the forecast does not guess how many beds will be opened
        row["beds_occupied"] = round(row["occupancy"] * base["beds_flu_occ"] / 100) if f and base.get("beds_flu_occ") else None
        rows.append(row)
    for r in rows:
        r.pop("cov_f", None)
        r.pop("visits_flu_day", None)
        r.pop("visits_flu_inp_day", None)
    out["rows"] = rows
    out["first"] = [r for r in rows if r["dec"] == 1]
    out["fits"] = {k: {"ok": v["ok"], "n": v["n"], "level": v["level"], "r2": v["r2"]} for k, v in fits.items()}
    lv = [v["level"] for v in fits.values() if v["ok"]]
    out["ok"] = bool(lv)
    out["reliability"] = "low" if (not lv or "low" in lv) else "medium" if "medium" in lv else "high"
    out["coverage_now"] = round(100 * cov_now, 1)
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
