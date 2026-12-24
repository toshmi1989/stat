"""The ambulance service: the second source of the monitoring. One person per region sends seven numbers a day in the bot (calls, calls for ARVI and fever, of them children and
pregnant, hospitalisations for ARVI and fever, of them children and pregnant). The figures live in tables of their own and are never added to the hospital ones: a patient brought by an
ambulance is also an admission of a hospital. They are shown beside them, and an increase of the calls is a signal that comes before the admissions."""
import io
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from . import auth, editor
from .db import EMS_RULES, all_settings, audit, now, today
from .translit import lat

SYSTEM = {"id": None, "role": "super_admin", "regions": None}
BACKFILL_DAYS = 30                       # an Excel file may be for a day up to this long ago


def due_date() -> str:
    """The summary of the ambulance service is collected for YESTERDAY: this is the date that has to be in by now, and that decides who has not sent."""
    return (today() - timedelta(days=1)).isoformat()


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
    """A sender of the ambulance service sends for every region."""
    if not c.execute("SELECT 1 FROM ems_senders s JOIN tg_users u ON u.tg_id=s.tg_id WHERE s.tg_id=? AND u.active=1", (str(tg_id),)).fetchone():
        return []
    return c.execute("SELECT id, name_ru, name_uz FROM regions WHERE active=1 ORDER BY sort, id").fetchall()


def senders(c) -> list:
    """The list of the senders; `linked`: the person with that phone has already sent it to the bot (and so is recognised)."""
    return [dict(x) | {"linked": bool(x["tg_id"])} for x in c.execute("SELECT id, fio, phone, tg_id FROM ems_senders ORDER BY id")]


def replace_senders(c, items: list) -> None:
    """The list as the administrator writes it (full name, phone; an empty line is dropped). A phone that stays keeps its link to the person of the bot, a phone that goes loses the access
    at once; people of the bot whose verified phone is in the list are recognised now."""
    keep, seen = {}, set()
    for x in (items or [])[:20]:
        fio = editor.clean_fio(x.get("fio"))
        for ph in dict.fromkeys(editor.phones(x.get("phone"))):
            if ph and ph not in seen:
                seen.add(ph)
                keep[ph] = fio
    old = {r["phone"]: r for r in c.execute("SELECT * FROM ems_senders")}
    for ph, r in old.items():
        if ph not in keep:
            c.execute("DELETE FROM ems_senders WHERE id=?", (r["id"],))
    for ph, fio in keep.items():
        if ph in old:
            c.execute("UPDATE ems_senders SET fio=? WHERE id=?", (fio, old[ph]["id"]))
        else:
            c.execute("INSERT INTO ems_senders(fio, phone, created_at) VALUES (?,?,?)", (fio, ph, now()))
    for u in c.execute("SELECT tg_id, phone FROM tg_users WHERE phone!='' AND active=1").fetchall():
        link_phone(c, u)


def link_sender(c, sender_id: int, tg_id: str) -> None:
    """The administrator links (or, with an empty tg_id, unlinks) a person of the bot to a sender by hand: for a person whose Telegram number is not the one in the list, or who typed it
    instead of sending it with the button. The person must already have written to the bot."""
    if not c.execute("SELECT 1 FROM ems_senders WHERE id=?", (sender_id,)).fetchone():
        raise EmsError("Отправитель не найден", 404)
    tg_id = str(tg_id or "").strip()
    if tg_id and not c.execute("SELECT 1 FROM tg_users WHERE tg_id=?", (tg_id,)).fetchone():
        raise EmsError("Пользователь Telegram не найден: он должен сначала написать боту", 404)
    c.execute("UPDATE ems_senders SET tg_id=? WHERE id=?", (tg_id, sender_id))
    audit(c, "ems.link" if tg_id else "ems.unlink", "ems_sender", sender_id, {"tg_id": tg_id})


def link_phone(c, row) -> list[dict]:
    """A person whose verified phone is the phone of a sender becomes the sender (for all the regions, and nothing else: no access to the facilities). Returns what is new."""
    if not row or not row["phone"]:
        return []
    out = []
    for k in c.execute("SELECT id, fio, tg_id FROM ems_senders WHERE phone=?", (row["phone"],)).fetchall():
        if k["tg_id"] == row["tg_id"]:
            continue
        c.execute("UPDATE ems_senders SET tg_id=? WHERE id=?", (row["tg_id"], k["id"]))
        audit(c, "ems.linked", "ems_sender", k["id"], {"tg_id": row["tg_id"]}, actor="phone " + row["phone"])
        out.append({"name_ru": "Скорая помощь (все регионы)", "name_uz": "Tez yordam (barcha viloyatlar)"})
    return out


# ---------------------------------------------------------------- the reports
def get_report(c, region_id: int, d: str):
    r = c.execute("SELECT * FROM ems_reports WHERE region_id=? AND report_date=?", (region_id, d)).fetchone()
    if not r:
        return None
    return {"id": r["id"], "version": r["version"], "values": {x["code"]: x["value"] for x in c.execute("SELECT code, value FROM ems_values WHERE report_id=?", (r["id"],))}}


def save_report(c, region_id: int, d: str, values: dict, by: str = "", lang: str = "ru") -> dict:
    """One report per region and day; a second one replaces the first (the version grows, the audit log keeps who and when)."""
    codes = {q["code"] for q in questions(c)}
    clean = {k: int(v) for k, v in values.items() if k in codes and v is not None and str(v).lstrip("-").isdigit()}
    if any(v < 0 for v in clean.values()):
        raise EmsError("Числа не могут быть отрицательными")
    errs = check(c, clean, lang)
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


def sent_for(c, region_id: int, d: str | None = None) -> bool:
    """Is the summary of the region for the date (by default the one that is due: yesterday) in?"""
    return bool(c.execute("SELECT 1 FROM ems_reports WHERE region_id=? AND report_date=?", (region_id, d or due_date())).fetchone())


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


def dynamics(c, user, d1: str, d2: str, metrics: list[str], region_ids: list[int] | None = None, region_id=None) -> dict:
    """Daily series of the chosen figures of the ambulance service: of all the visible regions (or the one chosen on the page), or one line per chosen region (comparison).
    «ems_share» is the share of the ARVI calls in all the calls, %. A day on which nobody sent anything is a gap, not a zero."""
    from . import stats
    dates = stats.daterange(d1, d2)[-400:]
    codes = {q["code"] for q in questions(c)}
    metrics = [m for m in metrics if m in codes or m == "ems_share"] or ["ems_orvi"]
    out = {"dates": dates, "series": []}
    if not dates:
        return out
    vis = {r["id"]: r for r in _regions(c, user)}
    scopes = [i for i in (region_ids or []) if i in vis] or [None]
    for rid in scopes:
        data = daily(c, user, dates[0], dates[-1], rid if rid else region_id)
        per_day: dict = {}
        for days in data.values():
            for d, v in days.items():
                t = per_day.setdefault(d, {})
                for k, x in v.items():
                    t[k] = t.get(k, 0) + x
        for m in metrics:
            pts = []
            for d in dates:
                t = per_day.get(d)
                if t is None:
                    pts.append(None)
                elif m == "ems_share":
                    pts.append(round(100 * t.get("ems_orvi", 0) / t["ems_calls"], 1) if t.get("ems_calls") else None)
                else:
                    pts.append(t.get(m))
            out["series"].append({"key": f"{m}:{rid or 'all'}", "metric": m, "region_id": rid, "name": vis[rid]["name_ru"] if rid else "Все выбранные", "points": pts})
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
    due = due_date()
    shifted = d1 >= today().isoformat()                       # the summary is collected for yesterday: a period that is only «today» (or later) shows the day that is due, not an empty page
    if shifted:
        d1 = d2 = due
    qs = questions(c)
    codes = [q["code"] for q in qs]
    sfrom = min(d1, (date.fromisoformat(d2) - timedelta(days=13)).isoformat())          # the course and the growth look at least two weeks back, also when the page shows a single day
    wide = daily(c, user, sfrom, d2, region_id)
    data = {rid: {d: v for d, v in days.items() if d >= d1} for rid, days in wide.items()}
    regs = _regions(c, user, region_id)
    hosp = stats.aggregate(c, user, d1, d2, "region", region_id) if regs else {}
    sent_due = {r["region_id"] for r in c.execute("SELECT region_id FROM ems_reports WHERE report_date=?", (due,))}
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
        rows.append({"id": r["id"], "name": r["name_ru"], "name_uz": r["name_uz"], "reported_days": len(days), "sent_due": r["id"] in sent_due, "last_date": max(days) if days else "",
                     "values": sums, "share": round(100 * sums["ems_orvi"] / sums["ems_calls"], 1) if sums.get("ems_calls") else None,
                     "hospital": {"hosp_flu": h.get("visits_flu_inp"), "som_new": h.get("som_new"), "visits_flu": h.get("visits_flu")}})
    ref = date.fromisoformat(d2)
    g, a, b = _growth(by_day, "ems_orvi", ref) if by_day else (None, 0, 0)
    reported = sum(1 for r in rows if r["reported_days"])
    days_list = [(date.fromisoformat(sfrom) + timedelta(days=i)).isoformat() for i in range((date.fromisoformat(d2) - date.fromisoformat(sfrom)).days + 1)][-60:]
    return {"questions": [{"code": q["code"], "name_ru": q["name_ru"], "name_uz": q["name_uz"], "short_ru": q["short_ru"], "short_uz": q["short_uz"], "parent": q["parent_code"]} for q in qs],
            "rows": rows, "total": dict(total), "regions": len(rows), "reported": reported, "due_date": due, "sent_due": sum(1 for r in rows if r["sent_due"]),
            "series": [{"date": d, "values": dict(by_day.get(d, {})), "n": sum(1 for r in regs if d in wide.get(r["id"], {}))} for d in days_list],
            "growth": {"pct": g, "previous": a, "last": b}, "d1": d1, "d2": d2, "shifted": shifted}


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


# ---------------------------------------------------------------- Excel: the template and the file that comes back
DATE_CELL, CODE_ROW, HEAD_ROW, FIRST_ROW = "C2", 4, 5, 6
TXT = {"ru": {"title": "Сводка скорой помощи", "date": "Дата сводки (за какой день):", "hint": "Впишите дату, за которую даны числа (обычно вчера), и числа по регионам в жёлтые ячейки. Пустая строка региона пропускается; строку нужно заполнить целиком.",
               "no": "№", "region": "Регион", "how": ["Как заполнять:", "1. Дата в ячейке C2 — день, за который сводка (формат 26.11.2026). Бот берёт дату из этой ячейки.",
                "2. В каждой строке региона 7 целых чисел; «из них» не больше целого. Если за регион нет данных, оставьте строку пустой.", "3. Сохраните файл и отправьте его боту (как файл)."]},
       "uz": {"title": "Tez yordam hisoboti", "date": "Hisobot sanasi (qaysi kun uchun):", "hint": "Raqamlar qaysi kun uchun ekanini (odatda kecha) va viloyatlar bo‘yicha raqamlarni sariq kataklarga yozing. Bo‘sh viloyat qatori o‘tkazib yuboriladi; qator to‘liq to‘ldirilishi kerak.",
               "no": "№", "region": "Viloyat", "how": ["Qanday to‘ldiriladi:", "1. C2 katakdagi sana — hisobot qaysi kun uchun (26.11.2026 ko‘rinishida). Bot sanani shu kataktan oladi.",
                "2. Har bir viloyat qatorida 7 ta butun son; «shundan» butundan ko‘p bo‘lmasin. Viloyat bo‘yicha ma’lumot bo‘lmasa, qatorni bo‘sh qoldiring.", "3. Faylni saqlang va botga (fayl sifatida) yuboring."]}}


def template_xlsx(c, lang: str = "ru", d: str | None = None) -> bytes:
    """The Excel form of the summary: the date of the summary at the top (yesterday by default; the bot takes the day from that cell), a row per region, the seven questions as columns."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    lang = "uz" if lang == "uz" else "ru"
    x = TXT[lang]
    qs = questions(c)
    regs = c.execute("SELECT id, name_ru, name_uz FROM regions WHERE active=1 ORDER BY sort, id").fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "Tez yordam" if lang == "uz" else "Скорая помощь"
    ws["A1"] = x["title"]
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = x["date"]
    ws["A2"].font = Font(bold=True)
    ws.merge_cells("A2:B2")
    yellow, thin = PatternFill("solid", fgColor="FFF2B3"), Side(style="thin", color="888888")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws[DATE_CELL] = date.fromisoformat(d or due_date())
    ws[DATE_CELL].number_format = "DD.MM.YYYY"
    ws[DATE_CELL].fill, ws[DATE_CELL].border, ws[DATE_CELL].font = yellow, border, Font(bold=True, size=12)
    ws[DATE_CELL].alignment = Alignment(horizontal="center")
    ws["A3"] = x["hint"]
    ws["A3"].font = Font(italic=True, color="666666", size=9)
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=2 + len(qs))
    ws["A3"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[3].height = 34
    ws.cell(row=CODE_ROW, column=1, value="")
    for j, q in enumerate(qs, 3):                                                       # the codes of the questions: the file is read by them, the row is hidden
        ws.cell(row=CODE_ROW, column=j, value=q["code"]).font = Font(color="BBBBBB", size=8)
    ws.row_dimensions[CODE_ROW].hidden = True
    head = PatternFill("solid", fgColor="DCE6F1")
    for j, text in enumerate([x["no"], x["region"]] + [name(q, lang) for q in qs], 1):
        cell = ws.cell(row=HEAD_ROW, column=j, value=text)
        cell.font, cell.fill, cell.border, cell.alignment = Font(bold=True), head, border, Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[HEAD_ROW].height = 62
    dv = DataValidation(type="whole", operator="greaterThanOrEqual", formula1="0", allow_blank=True, showErrorMessage=True, errorTitle="!", error="0, 1, 2, …")
    ws.add_data_validation(dv)
    for i, r in enumerate(regs):
        row = FIRST_ROW + i
        ws.cell(row=row, column=1, value=i + 1).border = border
        ws.cell(row=row, column=2, value=lat(r["name_uz"]) if lang == "uz" and r["name_uz"] else r["name_ru"]).border = border
        for j in range(3, 3 + len(qs)):
            cell = ws.cell(row=row, column=j)
            cell.fill, cell.border, cell.alignment = yellow, border, Alignment(horizontal="center")
            dv.add(cell)
    end = FIRST_ROW + len(regs) + 1
    for k, line in enumerate(x["how"]):
        ws.cell(row=end + k, column=1, value=line).font = Font(bold=(k == 0), size=10, color="444444")
    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 30
    for j in range(3, 3 + len(qs)):
        ws.column_dimensions[get_column_letter(j)].width = 17
    ws.freeze_panes = ws.cell(row=FIRST_ROW, column=3)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _parse_date(v):
    """A date typed in the cell: a real date, a text 26.11.2026 / 2026-11-26 / 26/11/2026, or an Excel serial number; else None."""
    from openpyxl.utils.datetime import from_excel
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 30000 < v < 80000:
        try:
            return from_excel(v).date()
        except (ValueError, OverflowError):
            return None
    if isinstance(v, str):
        for f in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y"):
            try:
                return datetime.strptime(v.strip(), f).date()
            except ValueError:
                pass
    return None


def _num(v):
    """(ok, the number): None for an empty cell; a whole number ≥ 0 as a number or as digits; (False, text) for anything else."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return True, None
    if isinstance(v, bool):
        return False, str(v)
    if isinstance(v, (int, float)):
        return (True, int(v)) if float(v).is_integer() and v >= 0 else (False, str(v))
    s = str(v).replace(" ", "").replace(" ", "")
    return (True, int(s)) if s.isdigit() else (False, str(v))


def _fold(x: str) -> str:
    return re.sub(r"[\s‘’ʻʼ'`\-]+", "", str(x or "").casefold().replace("ё", "е"))


def import_xlsx(c, data: bytes, by: str = "", lang: str = "ru") -> dict:
    """The file that came back: the date of the summary is read from the cell at the top, a region from each row (by its name); a row with nothing written is skipped, a full one is
    saved as a report of that region for that day (a second file for the same day replaces the first), a half filled or wrong one is reported and not saved.
    Returns {date, saved: [names], replaced: n, skipped: [names], errors: [(name, reason)]}; raises EmsError when the file cannot be used at all."""
    from openpyxl import load_workbook
    ru = lang != "uz"
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    except Exception:
        raise EmsError("Не удалось прочитать файл. Отправьте шаблон Excel (.xlsx)." if ru else "Faylni o‘qib bo‘lmadi. Excel shablonini (.xlsx) yuboring.") from None
    ws = wb.worksheets[0]
    d = _parse_date(ws[DATE_CELL].value)
    if not d:
        raise EmsError(f"Не найдена дата сводки: впишите её в ячейку {DATE_CELL} (например, 26.11.2026)." if ru else f"Hisobot sanasi topilmadi: uni {DATE_CELL} katakka yozing (masalan, 26.11.2026).")
    if d > today():
        raise EmsError(f"Дата {d:%d.%m.%Y} ещё не наступила." if ru else f"{d:%d.%m.%Y} sanasi hali kelmagan.")
    if d < today() - timedelta(days=BACKFILL_DAYS):
        raise EmsError(f"Дата {d:%d.%m.%Y} слишком давняя: не раньше {BACKFILL_DAYS} дней назад." if ru else f"{d:%d.%m.%Y} sanasi juda eski: {BACKFILL_DAYS} kundan oldin bo‘lmasin.")
    qs = questions(c)
    want = [q["code"] for q in qs]
    code_row, cols = None, {}
    for r in range(1, 12):
        found = {str(cell.value).strip(): cell.column for cell in ws[r] if cell.value is not None and str(cell.value).strip() in want}
        if len(found) == len(want):
            code_row, cols = r, found
            break
    if not code_row:
        raise EmsError("Это не шаблон: не найдены колонки с вопросами. Скачайте шаблон в боте и заполните его." if ru else "Bu shablon emas: savol ustunlari topilmadi. Shablonni botdan yuklab oling va to‘ldiring.")
    by_name = {}
    for r in c.execute("SELECT id, name_ru, name_uz FROM regions WHERE active=1"):
        by_name[_fold(r["name_ru"])] = r
        by_name[_fold(lat(r["name_uz"]) if r["name_uz"] else "")] = r
    name_col = 2
    res = {"date": d.isoformat(), "saved": [], "replaced": 0, "skipped": [], "errors": []}
    started, done = False, set()
    for row in range(code_row + 1, ws.max_row + 1):
        label = ws.cell(row=row, column=name_col).value
        reg = by_name.get(_fold(label)) if label else None
        if not reg:
            if started and not (label and str(label).strip()):
                break                                                    # the table ended
            if started and label:                                        # a line of the instruction under the table
                break
            continue                                                     # the heads above the first region
        started = True
        if reg["id"] in done:
            res["errors"].append((str(label), "строка региона повторяется" if ru else "viloyat qatori takrorlangan"))
            continue
        done.add(reg["id"])
        vals, bad, empty = {}, [], []
        for code in want:
            ok, v = _num(ws.cell(row=row, column=cols[code]).value)
            if not ok:
                bad.append(f"{v}")
            elif v is None:
                empty.append(code)
            else:
                vals[code] = v
        shown = str(label).strip()
        if len(empty) == len(want) and not bad:
            res["skipped"].append(shown)
            continue
        if bad:
            res["errors"].append((shown, ("не целое число: " if ru else "butun son emas: ") + ", ".join(bad[:3])))
            continue
        if empty:
            qn = {q["code"]: name(q, lang, True) for q in qs}
            res["errors"].append((shown, ("не заполнено: " if ru else "to‘ldirilmagan: ") + ", ".join(qn[x] for x in empty[:4]) + ("…" if len(empty) > 4 else "")))
            continue
        try:
            out = save_report(c, reg["id"], d.isoformat(), vals, by, lang)
        except EmsError as e:
            res["errors"].append((shown, e.message))
            continue
        res["saved"].append(shown)
        res["replaced"] += 1 if out["replaced"] else 0
    if not (res["saved"] or res["skipped"] or res["errors"]):
        raise EmsError("В файле не найдено ни одной строки региона. Проверьте, что вы используете шаблон." if ru else "Faylda birorta viloyat qatori topilmadi. Shablondan foydalanayotganingizni tekshiring.")
    audit(c, "ems.import", "ems", d.isoformat(), {"saved": len(res["saved"]), "errors": len(res["errors"])}, actor=str(by))
    return res
