"""The ambulance service: the second source of the monitoring. One person per region sends seven numbers a day in the bot (calls, calls for ARVI and fever, of them children and
pregnant, hospitalisations for ARVI and fever, of them children and pregnant). The figures live in tables of their own and are never added to the hospital ones: a patient brought by an
ambulance is also an admission of a hospital. They are shown beside them, and an increase of the calls is a signal that comes before the admissions."""
from collections import defaultdict
from datetime import date, timedelta

from . import auth, editor
from .db import EMS_RULES, all_settings, audit, now, today
from .translit import lat

SYSTEM = {"id": None, "role": "super_admin", "regions": None}


class EmsError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


# ---------------------------------------------------------------- the questions
def questions(c) -> list:
    return c.execute("SELECT * FROM ems_indicators WHERE active=1 ORDER BY sort").fetchall()


def name(row, lang: str, short: bool = False) -> str:
    if lang == "uz":
        return lat((row["short_uz"] or row["name_uz"]) if short else row["name_uz"]) or row["name_ru"]
    return (row["short_ru"] or row["name_ru"]) if short else row["name_ru"]


def bound_of(values: dict, codes: list, code: str):
    """(the limit, the number of the question it was given at) when the answer to the limiting question is already known."""
    for child, parent in EMS_RULES:
        if child == code and parent in codes and values.get(parent) is not None:
            return values[parent], codes.index(parent) + 1
    return None


def check(c, values: dict, lang: str = "ru") -> list[str]:
    """The reasons why the numbers cannot be accepted: a figure is more than the one it is a part of, or a required one is missing."""
    errs = []
    qs = {q["code"]: q for q in questions(c)}
    for code, q in qs.items():
        if q["required"] and values.get(code) is None:
            errs.append(("Не заполнено: " if lang == "ru" else "To‘ldirilmagan: ") + name(q, lang))
    for child, parent in EMS_RULES:
        if child in qs and parent in qs and values.get(child) is not None and values.get(parent) is not None and values[child] > values[parent]:
            errs.append((f"{name(qs[child], lang, True)} ({values[child]}) больше, чем {name(qs[parent], lang, True)} ({values[parent]})" if lang == "ru"
                         else f"{name(qs[child], lang, True)} ({values[child]}) {name(qs[parent], lang, True)} ({values[parent]}) dan ko‘p"))
    return errs


# ---------------------------------------------------------------- who sends
def user_regions(c, tg_id: str) -> list:
    return c.execute("""SELECT r.id, r.name_ru, r.name_uz FROM ems_access a JOIN tg_users u ON u.tg_id=a.tg_id JOIN regions r ON r.id=a.region_id
                        WHERE a.tg_id=? AND a.active=1 AND u.active=1 AND r.active=1 ORDER BY r.sort""", (str(tg_id),)).fetchall()


def contacts_of(c) -> dict:
    return {x["region_id"]: dict(x) for x in c.execute("SELECT id, region_id, fio, phone FROM ems_contacts ORDER BY id")}


def replace_contact(c, region_id: int, fio: str, phone_raw: str) -> None:
    """The sender of the region (full name and phone), as the administrator writes it: an empty one removes it. The person of the bot with that phone is linked at once."""
    c.execute("DELETE FROM ems_contacts WHERE region_id=?", (region_id,))
    fio = editor.clean_fio(fio)
    phone = ",".join(dict.fromkeys(editor.phones(phone_raw)))
    if fio or phone:
        c.execute("INSERT INTO ems_contacts(region_id, fio, phone, created_at, updated_at) VALUES (?,?,?,?,?)", (region_id, fio, phone, now(), now()))
    link_region(c, region_id)


def link_phone(c, row) -> list[dict]:
    """A person whose verified phone is the phone of the sender of a region becomes the sender of it (and nothing else: no access to the facilities)."""
    if not row or not row["phone"]:
        return []
    out = []
    for k in c.execute("""SELECT k.region_id, k.fio, r.name_ru, r.name_uz FROM ems_contacts k JOIN regions r ON r.id=k.region_id WHERE r.active=1 AND (',' || k.phone || ',') LIKE ?""",
                       ("%," + row["phone"] + ",%",)).fetchall():
        have = c.execute("SELECT active FROM ems_access WHERE tg_id=? AND region_id=?", (row["tg_id"], k["region_id"])).fetchone()
        if have and have["active"]:
            continue
        c.execute("""INSERT INTO ems_access(tg_id, region_id, fio, active, created_at) VALUES (?,?,?,1,?)
                     ON CONFLICT(tg_id, region_id) DO UPDATE SET active=1, fio=excluded.fio""", (row["tg_id"], k["region_id"], k["fio"], now()))
        audit(c, "ems.linked", "region", k["region_id"], {"tg_id": row["tg_id"]}, actor="phone " + row["phone"])
        out.append({"region_id": k["region_id"], "name_ru": k["name_ru"], "name_uz": k["name_uz"]})
    return out


def link_region(c, region_id: int) -> int:
    n = 0
    for k in c.execute("SELECT phone FROM ems_contacts WHERE region_id=?", (region_id,)).fetchall():
        for ph in editor.phones(k["phone"]):
            for u in c.execute("SELECT tg_id, phone FROM tg_users WHERE phone=? AND active=1", (ph,)).fetchall():
                n += len(link_phone(c, u))
    return n


# ---------------------------------------------------------------- the reports
def get_report(c, region_id: int, d: str):
    r = c.execute("SELECT * FROM ems_reports WHERE region_id=? AND report_date=?", (region_id, d)).fetchone()
    if not r:
        return None
    return {"id": r["id"], "version": r["version"], "values": {x["code"]: x["value"] for x in c.execute("SELECT code, value FROM ems_values WHERE report_id=?", (r["id"],))}}


def save_report(c, region_id: int, d: str, values: dict, by: str = "") -> dict:
    """One report per region and day; a second one replaces the first (the version grows, the audit log keeps who and when)."""
    codes = {q["code"] for q in questions(c)}
    clean = {k: int(v) for k, v in values.items() if k in codes and v is not None and str(v).lstrip("-").isdigit()}
    if any(v < 0 for v in clean.values()):
        raise EmsError("Числа не могут быть отрицательными")
    errs = check(c, clean)
    if errs:
        raise EmsError("; ".join(errs))
    if d > today().isoformat():
        raise EmsError("Нельзя отправить сводку за будущую дату")
    old = c.execute("SELECT id, version FROM ems_reports WHERE region_id=? AND report_date=?", (region_id, d)).fetchone()
    if old:
        rid = old["id"]
        c.execute("UPDATE ems_reports SET version=version+1, submitted_by=?, updated_at=? WHERE id=?", (str(by), now(), rid))
        c.execute("DELETE FROM ems_values WHERE report_id=?", (rid,))
    else:
        rid = c.execute("INSERT INTO ems_reports(region_id, report_date, submitted_by, created_at, updated_at) VALUES (?,?,?,?,?)", (region_id, d, str(by), now(), now())).lastrowid
    for k, v in clean.items():
        c.execute("INSERT INTO ems_values(report_id, code, value) VALUES (?,?,?)", (rid, k, v))
    audit(c, "ems.report", "region", region_id, {"date": d, "version": (old["version"] + 1) if old else 1}, actor=str(by))
    return {"id": rid, "version": (old["version"] + 1) if old else 1, "replaced": bool(old)}


def sent_today(c, region_id: int, d: str | None = None) -> bool:
    return bool(c.execute("SELECT 1 FROM ems_reports WHERE region_id=? AND report_date=?", (region_id, d or today().isoformat())).fetchone())


# ---------------------------------------------------------------- the figures for the site
def _regions(c, user, region_id=None) -> list:
    rows = c.execute("SELECT id, name_ru, name_uz FROM regions WHERE active=1 ORDER BY sort, id").fetchall()
    return [r for r in rows if auth.sees_region(user, r["id"]) and (not region_id or r["id"] == int(region_id))]


def daily(c, user, d1: str, d2: str, region_id=None) -> dict:
    """{region_id: {date: {code: value}}} of the reports of the visible regions in [d1, d2]."""
    ids = [r["id"] for r in _regions(c, user, region_id)]
    out: dict = defaultdict(lambda: defaultdict(dict))
    if not ids:
        return out
    q = ",".join("?" * len(ids))
    for r in c.execute(f"""SELECT e.region_id, e.report_date, v.code, v.value FROM ems_reports e JOIN ems_values v ON v.report_id=e.id
                           WHERE e.region_id IN ({q}) AND e.report_date BETWEEN ? AND ?""", ids + [d1, d2]):
        out[r["region_id"]][r["report_date"]][r["code"]] = r["value"]
    return out


def _growth(series: dict, code: str, ref: date) -> tuple:
    """(growth %, the previous 3 days, the last 3 days) of the calls; None without enough days with reports."""
    def win(a, b):
        return [series[(ref - timedelta(days=i)).isoformat()][code] for i in range(a, b) if (ref - timedelta(days=i)).isoformat() in series and code in series[(ref - timedelta(days=i)).isoformat()]]
    last, prev = win(0, 3), win(3, 6)
    if len(last) < 2 or len(prev) < 2:
        return None, 0, 0
    a, b = sum(prev) / len(prev), sum(last) / len(last)
    return (None if a == 0 else round(100 * (b - a) / a, 1)), round(a, 1), round(b, 1)


def overview(c, user, d1: str, d2: str, region_id=None) -> dict:
    """Everything the page needs: the questions, a row per region (the sums of the period, who has sent, the admissions of the hospitals of the region beside), the total, the
    course by days of the whole country (or the region) and the growth of the calls."""
    from . import stats
    qs = questions(c)
    codes = [q["code"] for q in qs]
    sfrom = min(d1, (date.fromisoformat(d2) - timedelta(days=13)).isoformat())          # the course and the growth look at least two weeks back, also when the page shows a single day
    wide = daily(c, user, sfrom, d2, region_id)
    data = {rid: {d: v for d, v in days.items() if d >= d1} for rid, days in wide.items()}
    regs = _regions(c, user, region_id)
    hosp = stats.aggregate(c, user, d1, d2, "region", region_id) if regs else {}
    today_s = today().isoformat()
    rows, total, by_day = [], defaultdict(int), defaultdict(lambda: defaultdict(int))
    for r in regs:
        days = data.get(r["id"], {})
        sums = {k: sum(v.get(k, 0) for v in days.values()) for k in codes}
        for d, v in wide.get(r["id"], {}).items():
            for k, x in v.items():
                by_day[d][k] += x
        for k, x in sums.items():
            total[k] += x
        h = hosp.get(r["id"], {})
        rows.append({"id": r["id"], "name": r["name_ru"], "name_uz": r["name_uz"], "reported_days": len(days), "sent_today": today_s in days, "last_date": max(days) if days else "",
                     "values": sums, "share": round(100 * sums["ems_orvi"] / sums["ems_calls"], 1) if sums.get("ems_calls") else None,
                     "hospital": {"hosp_flu": h.get("hosp_flu"), "visits_flu": h.get("visits_flu")}, "contact": None})
    ctc = contacts_of(c)
    for row in rows:
        k = ctc.get(row["id"])
        row["contact"] = {"fio": k["fio"], "phone": k["phone"]} if k else None
    ref = date.fromisoformat(d2)
    g, a, b = _growth(by_day, "ems_orvi", ref) if by_day else (None, 0, 0)
    reported = sum(1 for r in rows if r["reported_days"])
    days_list = [(date.fromisoformat(sfrom) + timedelta(days=i)).isoformat() for i in range((date.fromisoformat(d2) - date.fromisoformat(sfrom)).days + 1)][-60:]
    return {"questions": [{"code": q["code"], "name_ru": q["name_ru"], "name_uz": q["name_uz"], "short_ru": q["short_ru"], "short_uz": q["short_uz"], "parent": q["parent_code"]} for q in qs],
            "rows": rows, "total": dict(total), "regions": len(rows), "reported": reported, "sent_today": sum(1 for r in rows if r["sent_today"]),
            "series": [{"date": d, "values": dict(by_day.get(d, {})), "n": sum(1 for r in regs if d in wide.get(r["id"], {}))} for d in days_list],
            "growth": {"pct": g, "previous": a, "last": b}, "d1": d1, "d2": d2}


def alerts(c, user, ref: date, lang: str = "ru") -> list[dict]:
    """The calls for ARVI and fever of a region grow: the same thresholds as the admissions of the hospitals, and it comes first."""
    st = all_settings(c)
    out = []
    d1 = (ref - timedelta(days=8)).isoformat()
    data = daily(c, user, d1, ref.isoformat())
    for r in _regions(c, user):
        g, a, b = _growth(data.get(r["id"], {}), "ems_orvi", ref)
        if g is None or abs(b - a) < 3 or g < float(st["growth_warn_pct"]):
            continue
        crit = float(st["growth_crit_pct"])
        nm = lat(r["name_uz"]) if lang == "uz" and r["name_uz"] else r["name_ru"]
        text = (f"{'Diqqat! ' if g < crit else 'Xavotirli holat! '}«{nm}» bo‘yicha tez yordam chaqiruvlari (ORVI va harorat) so‘nggi 3 kunda oldingi davrga nisbatan {g:g}% ga oshdi ({a:g} → {b:g} kuniga)." if lang == "uz"
                else f"{'Внимание! ' if g < crit else 'Тревога! '}В регионе «{nm}» вызовов скорой по ОРВИ и температуре за последние 3 дня на {g:g}% больше, чем в предыдущие 3 дня ({a:g} → {b:g} в день).")
        out.append({"level": "critical" if g >= crit else "warning", "kind": "growth_ems_orvi", "scope": r["name_ru"], "text": text, "region_id": r["id"], "value": g})
    return out
