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


def _same_basis(tot: dict) -> dict:
    """The days whose bed load is counted as on the last day: the load of the old questionnaire (flu beds) and of the new one (children) are different figures and make no common trend."""
    return {d: t for d, t in tot.items() if t["basis"] == tot[max(tot)]["basis"]} if tot else {}


def overview(c, user, ref: str | None = None, region_id=None, district_id=None, facility_id=None) -> dict:
    """Forecast of visits, hospitalisations, the patients in hospital, severe, extreme, discharges and of the bed load for 3 and 7 days."""
    ref_d = date.fromisoformat(ref) if ref else today()
    tot = stats.daily_totals(c, user, (ref_d - timedelta(days=WINDOW + 3)).isoformat(), ref_d.isoformat(), region_id, district_id, facility_id)
    out = {"ref": ref_d.isoformat(), "metrics": {}, "beds": None}
    active = {r["code"] for r in c.execute("SELECT code FROM indicators WHERE active=1")}
    for code in ("visits", "visits_flu", "visits_som", "som_new", "som_now", "icu_now", "som_severe", "som_extreme", "preg_now", "visits_flu_inp", "beds_occupied", "disch", "severe", "extreme"):      # the figures of the questionnaire that have a daily course (the ones switched off are not forecast)
        if code in active:
            out["metrics"][code] = project(series_of(tot, code), ref_d)
    load = _same_basis(tot)
    occ = project(series_of(load, "load_now"), ref_d) if any(k in active for k in ("som_now", "beds_occupied")) else None
    if tot and occ and occ.get("ok"):                                          # the bed load: the patients who are in hospital are a stock, so its own trend is the forecast
        lastd = max(tot)
        flu = tot[lastd].get("load_beds", 0)
        if flu and "load_now" in tot[lastd]:
            days = [{"date": d["date"], "occupied": d["value"], "free": round(flu - d["value"], 1), "occupancy": round(100 * d["value"] / flu, 1), "deficit": round(max(d["value"] - flu, 0), 1)} for d in occ["days"][:7]]
            out["beds"] = {"current_date": lastd, "occupied": tot[lastd]["load_now"], "beds_flu": flu, "basis": tot[lastd]["basis"], "days": days, "reliability": occ["reliability"], "reliability_text": occ["reliability_text"],
                           "method": "Тенденция числа больных, находящихся в стационаре, за последние дни"}
    return out


# ---------------------------------------------------------------- decades (10-day periods of a month: 1-10, 11-20, 21-end)
DEC_HORIZON = 6          # decades ahead (two months); the decade that is still going counts as the first one
MIN_DAYS = 5             # days with data a figure needs for a forecast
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


def _day_fit(points: list[tuple[int, float]]) -> dict:
    """A straight line through the last days (x: days from the last day, <= 0). Not enough days: not ok."""
    n = len(points)
    if n < MIN_DAYS:
        return {"ok": False, "n": n, "level": "low", "r2": 0.0}
    b, a, r2, se = linreg([float(x) for x, _ in points], [y for _, y in points])
    return {"ok": True, "n": n, "a": a, "b": b, "se": se, "r2": round(r2, 2), "level": reliability(n, r2)[0]}


def decades(c, user, ref: str | None = None, region_id=None, district_id=None, facility_id=None) -> dict:
    """The figures by decades of the months and the forecast of the next ones: the visits with flu and ARVI, the hospitalised, the beds and the bed load.
    The visits and the hospitalised of a decade are the sums of its days (by the reports sent in those days); the beds are the beds of the last day, the load is the mean of the days.
    The forecast is a straight line through the last 14 days (each day brought to the same share of the facilities that reported: the network grows into the system and without it the line would
    follow the coverage, not the disease), continued over the days of the next decades and brought back to the coverage of today. A decade that is still going is its facts plus the forecast of its rest.
    A figure with fewer than 5 days of data is not forecast."""
    st = all_settings(c)
    ref_d = date.fromisoformat(ref) if ref else today()
    gref = last_complete_day(ref_d, st)
    first_row = c.execute("SELECT MIN(report_date) AS d FROM reports").fetchone()
    out = {"ref": ref_d.isoformat(), "last_day": gref.isoformat(), "rows": [], "ok": False, "reliability": "low", "fits": {}}
    if not first_row or not first_row["d"]:
        return out
    start = max(date.fromisoformat(first_row["d"]), gref - timedelta(days=730))
    tot = stats.daily_totals(c, user, start.isoformat(), gref.isoformat(), region_id, district_id, facility_id)
    if not tot:
        return out
    fac_n = max(stats.facility_count(c, user, region_id, district_id, facility_id), 1)
    cov_of = lambda day: min(tot[day]["n"] / fac_n, 1.0)
    active = {r["code"] for r in c.execute("SELECT code FROM indicators WHERE active=1")}
    flows = [k for k in ("visits_flu", "som_new", "visits_flu_inp") if k in active]
    # the facts by decades
    rows = []
    d = decade_bounds(date.fromisoformat(min(tot)))[0]
    while d <= gref:
        a, b, k = decade_bounds(d)
        days = [x for x in (a + timedelta(days=i) for i in range((min(b, gref) - a).days + 1)) if x.isoformat() in tot]
        if days:
            t = [tot[x.isoformat()] for x in days]
            row = {"year": a.year, "month": a.month, "dec": k, "start": a.isoformat(), "end": b.isoformat(), "len": (b - a).days + 1, "days": len(days), "complete": b <= gref, "forecast": False,
                   "coverage": round(100 * sum(cov_of(x.isoformat()) for x in days) / len(days), 1)}
            for code in flows:
                v = [x[code] for x in t if code in x]
                row[code] = sum(v) if v else None
            last = t[-1]
            occ = [x["occupancy"] for x in t if x.get("occupancy") is not None and x["basis"] == last["basis"]]
            row["occupancy"] = round(sum(occ) / len(occ), 1) if occ else None
            row["beds_flu"], row["beds_occupied"], row["basis"] = last.get("load_beds", last.get("beds_flu")), last.get("load_now"), last["basis"]
            rows.append(row)
        d = b + timedelta(days=1)
    out["rows"] = rows
    if not rows:
        return out
    # the fits on the last days
    last_day = date.fromisoformat(max(tot))
    cov_now = sum(cov_of(x) for x in sorted(tot)[-3:]) / len(sorted(tot)[-3:])
    fits = {}
    for code in flows:
        pts = [((date.fromisoformat(x) - last_day).days, tot[x][code] / cov_of(x)) for x in sorted(tot)[-WINDOW:] if code in tot[x] and cov_of(x) > 0.05]
        fits[code] = _day_fit(pts)
    fits["occupancy"] = _day_fit([((date.fromisoformat(x) - last_day).days, tot[x]["occupancy"]) for x in sorted(_same_basis(tot))[-WINDOW:] if tot[x].get("occupancy") is not None])
    out["fits"] = {k: {"ok": v["ok"], "n": v["n"], "level": v["level"], "r2": v["r2"]} for k, v in fits.items()}
    out["ok"] = any(v["ok"] for v in fits.values())
    out["coverage_now"] = round(100 * cov_now, 1)
    if not out["ok"]:
        return out
    lv = [v["level"] for v in fits.values() if v["ok"]]
    out["reliability"] = "low" if "low" in lv else "medium" if "medium" in lv else "high"
    base = next((x for x in reversed(sorted(tot)) if tot[x].get("load_beds")), None)
    beds_flu, beds_occ = (tot[base]["load_beds"], tot[base]["load_beds"]) if base else (rows[-1].get("beds_flu"), None)
    basis = tot[max(tot)]["basis"]
    # the forecast: the decade that is still going (its facts + the rest) and the next ones
    cur = rows[-1] if not rows[-1]["complete"] else None
    d = date.fromisoformat(cur["start"]) if cur else decade_bounds(date.fromisoformat(rows[-1]["end"]) + timedelta(days=1))[0]
    for step in range(DEC_HORIZON):
        a, b, kk = decade_bounds(d)
        rest = [a + timedelta(days=i) for i in range((b - a).days + 1) if a + timedelta(days=i) > gref]
        w = 1 + 0.15 * step
        row = {"year": a.year, "month": a.month, "dec": kk, "start": a.isoformat(), "end": b.isoformat(), "len": (b - a).days + 1, "days": (cur["days"] if step == 0 and cur else 0),
               "complete": False, "forecast": True, "partial": bool(step == 0 and cur), "coverage": None}
        for code in flows:
            f = fits[code]
            if not f["ok"]:
                row[code] = None
                continue
            xs = [(x - last_day).days for x in rest]
            s_ = sum(max(f["a"] + f["b"] * x, 0.0) for x in xs) * cov_now
            wd = 1.64 * f["se"] * (len(xs) ** 0.5) * cov_now * w
            have = (cur[code] or 0) if step == 0 and cur else 0
            row[code], row[code + "_low"], row[code + "_high"] = round(have + s_), round(max(have + s_ - wd, have)), round(have + s_ + wd)
        f = fits["occupancy"]
        if f["ok"]:
            xs = [(x - last_day).days for x in rest]
            vals = [min(max(f["a"] + f["b"] * x, 0.0), 150.0) for x in xs]
            have_n = (cur["days"] if step == 0 and cur else 0)
            have_sum = ((cur["occupancy"] or 0) * have_n) if step == 0 and cur and cur["occupancy"] is not None else 0
            n_all = have_n + len(xs) if cur and step == 0 and cur["occupancy"] is not None else len(xs)
            if cur and step == 0 and cur["occupancy"] is None:
                have_sum, have_n, n_all = 0, 0, len(xs)
            m = (have_sum + sum(vals)) / n_all if n_all else None
            wd = 1.64 * f["se"] * w
            row["occupancy"] = round(m, 1) if m is not None else None
            row["occupancy_low"], row["occupancy_high"] = (round(max(m - wd, 0), 1), round(min(m + wd, 150), 1)) if m is not None else (None, None)
            row["beds_occupied"] = round(m * beds_occ / 100) if m is not None and beds_occ else None
        else:
            row["occupancy"] = row["occupancy_low"] = row["occupancy_high"] = row["beds_occupied"] = None
        row["basis"] = basis
        row["beds_flu"] = beds_flu                                              # the beds are taken as they are now: the forecast does not guess how many beds will be opened
        if step == 0 and cur:
            rows.pop()                                                          # the facts of this decade are inside its forecast row (the days that are done are counted in it)
        rows.append(row)
        d = b + timedelta(days=1)
    out["rows"] = rows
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
    ref_d = min(ref_d, reports.due_day(st)) if ref_d == today() else ref_d          # the reports of today come in tomorrow
    return ref_d - timedelta(days=1) if ref_d >= reports.due_day(st) and now_dt() <= reports.deadline(st, ref_d) else ref_d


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
                                                         ("extreme", "крайне тяжёлых пациентов", "o‘ta og‘ir ahvoldagi bemorlar", "severe_growth_pct", "mean", 2), ("som_new", "поступивших детей", "yotqizilgan bolalar", "hosp_growth_pct", "sum", 5), ("som_severe", "тяжёлых детей", "og‘ir ahvoldagi bolalar", "severe_growth_pct", "mean", 2),
                                                         ("visits_flu_inp", "госпитализаций", "yotqizilganlar", "hosp_growth_pct", "sum", 0)):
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
        kids = t["basis"] == "ch"
        what_ru, what_uz = ("соматических коек для детей (с резервными)", "bolalar somatik o‘rinlarining (zaxira bilan)") if kids else ("коек для больных гриппом", "gripp va ORVI bilan kasallangan bemorlar uchun ajratilgan o‘rinlarning")
        if occ is not None:
            if occ >= float(st["occ_critical"]):
                add("critical", "occupancy", name, f"O‘rinlar bandligi kritik: «{sname}» bo‘yicha {what_uz} {occ:g}% band ({lastd} holatiga)." if uz
                    else f"Критическая загрузка коек: в регионе «{name}» занято {occ:g}% {what_ru} (на {lastd}).", region_id=rid, value=occ)
            elif occ >= float(st["occ_elevated"]):
                add("warning", "occupancy", name, f"Yuklama oshgan: «{sname}» bo‘yicha {what_uz} {occ:g}% band ({lastd} holatiga)." if uz
                    else f"Повышенная нагрузка: в регионе «{name}» занято {occ:g}% {what_ru} (на {lastd}).", region_id=rid, value=occ)
        if kids and t.get("som_extreme"):                              # they need intensive care and are not in it: said at any number
            add("critical", "extreme_ward", name, f"Shoshilinch: «{sname}» bo‘yicha {t['som_extreme']} nafar o‘ta og‘ir bola reanimatsiyadan tashqarida, somatik bo‘limda yotibdi ({lastd} holatiga). Bolalar reanimatsiyasida bo‘sh o‘rin: {t['icu_free']}." if uz
                else f"Срочно: в регионе «{name}» крайне тяжёлых детей вне реанимации, в соматическом отделении, — {t['som_extreme']} (на {lastd}). Свободно коек детской реанимации: {t['icu_free']}.", region_id=rid, value=t["som_extreme"])
        if kids and t.get("icu_load") is not None and t["icu_load"] >= float(st["fac_occ_warn"]):
            add("critical" if t["icu_load"] >= 100 else "warning", "icu_load", name, f"Bolalar reanimatsiyasi: «{sname}» bo‘yicha o‘rinlarning {t['icu_load']:g}% band, bo‘sh o‘rin: {t['icu_free']} ({lastd} holatiga)." if uz
                else f"Детская реанимация: в регионе «{name}» занято {t['icu_load']:g}% коек, свободно: {t['icu_free']} (на {lastd}).", region_id=rid, value=t["icu_load"])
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
                add("warning", "facility_occupancy", f["region"], f"Ogohlantirish! «{_uz_name(f['name_ru'], f['name_uz'])}» muassasasida ({_uz_name(f['region'], f['region_uz'])}) {'bolalar somatik o‘rinlarining (zaxira bilan)' if t['basis'] == 'ch' else 'gripp va ORVI bilan kasallangan bemorlarni yotqizish uchun ajratilgan o‘rinlarning'} {t['occupancy']:g}% band." if uz
                    else f"Предупреждение! В учреждении «{f['name_ru']}» ({f['region']}) занято {t['occupancy']:g}% {'соматических коек для детей (с резервными)' if t['basis'] == 'ch' else 'коек, выделенных для госпитализации больных гриппом'}.", facility_id=fid, value=t["occupancy"])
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
