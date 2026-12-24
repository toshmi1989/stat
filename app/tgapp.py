"""The Telegram Web App (Mini App) for the daily report: one screen in the chat instead of 22 messages.

The page (static/tg/) runs inside Telegram, which hands it `initData`, a signed string about the person who opened it. Every call here carries that string and the server checks
the signature with the token of the bot (HMAC-SHA256, as Telegram documents it), so nobody can speak for another person. After that it is the same rules as in the chat of the bot:
who may report for which facility (`reports.access`), the allowed dates, the editing window, the validation rules, the one report per facility and date, the confidential note."""
import hashlib
import hmac
import json
import time
from datetime import timedelta
from urllib.parse import parse_qsl

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import bot, ems, q8, reports, rules, tg
from .db import all_settings, connect, now, today, tx
from .translit import lat

router = APIRouter()
MAX_AGE = 24 * 3600                                  # an opened page works for a day; then Telegram has to open it again


class TgAuthError(Exception):
    def __init__(self, message: str, status: int = 401):
        super().__init__(message)
        self.message, self.status = message, status


def verify(init_data: str, token: str | None = None, max_age: int = MAX_AGE, ref: float | None = None) -> dict:
    """The person Telegram says opened the page, or TgAuthError. The signature is HMAC-SHA256 of the sorted fields, keyed by HMAC("WebAppData", bot token)."""
    token = token if token is not None else tg.token()
    if not token:
        raise TgAuthError("Бот не настроен", 503)
    if not init_data or len(init_data) > 4096:
        raise TgAuthError("Откройте страницу из бота в Telegram")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    got = pairs.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    if not got or not hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), got):
        raise TgAuthError("Подпись Telegram не подошла. Откройте страницу из бота заново")
    try:
        age = (ref if ref is not None else time.time()) - int(pairs.get("auth_date", "0"))
        user = json.loads(pairs.get("user", "{}"))
    except (ValueError, TypeError):
        raise TgAuthError("Некорректные данные Telegram")
    if age > max_age or age < -300:
        raise TgAuthError("Страница устарела. Закройте её и откройте из бота заново")
    if not isinstance(user, dict) or not user.get("id"):
        raise TgAuthError("Telegram не передал пользователя")
    return user


def _person(c, init_data: str):
    """(tg_users row) of the person who is allowed to use the page: registered in the bot and active."""
    who = verify(init_data)
    u = c.execute("SELECT * FROM tg_users WHERE tg_id=? AND active=1", (str(who["id"]),)).fetchone()
    if not u:
        raise TgAuthError("Сначала зарегистрируйтесь в боте: отправьте ему /start", 403)
    return u


def _name(row, lang: str, base: str = "name") -> str:
    ru, uz = row[f"{base}_ru"], row[f"{base}_uz"]
    return (lat(uz) if lang == "uz" and uz else ru) or ""


def questions(c, lang: str) -> list[dict]:
    """The switched-on questions in their order, in the language of the person: code, group, text, hint, the question it adds to, whether it is about the whole day or about its end,
    and the answers that make it 0 without asking."""
    out = []
    rows = c.execute("SELECT code, grp, name_ru, name_uz, short_ru, short_uz, hint_ru, hint_uz, required, parent_code, agg FROM indicators WHERE active=1 ORDER BY sort").fetchall()
    active = {r["code"] for r in rows}
    for r in rows:
        uz = lang == "uz"
        out.append({"code": r["code"], "grp": r["grp"], "name": (lat(r["name_uz"]) if uz and r["name_uz"] else r["name_ru"]),
                    "hint": (lat(r["hint_uz"]) if uz else r["hint_ru"]) if (r["hint_uz"] if uz else r["hint_ru"]) else "", "required": bool(r["required"]), "parent": r["parent_code"],
                    "short": (lat(r["short_uz"]) if uz else r["short_ru"]) or "", "flow": r["agg"] == "sum", "zero": q8.zero_when(r["code"], r["parent_code"], active)})
    return out


def facilities_of(c, tg_id: str, lang: str) -> list[dict]:
    """Where the person may report: the facilities he is assigned to, and every facility of the regions he has access to."""
    seen, out = set(), []

    def add(r, kind):
        if r["id"] in seen:
            return
        seen.add(r["id"])
        out.append({"id": r["id"], "name": _name(r, lang), "district": _name(r, lang, "district"), "region": _name(r, lang, "region"), "kind": kind})
    for r in reports.user_facilities(c, tg_id):
        add(r, "own")
    for reg in reports.user_regions(c, tg_id):
        for r in c.execute("""SELECT f.id, f.name_ru, f.name_uz, d.name_ru AS district_ru, d.name_uz AS district_uz, r.name_ru AS region_ru, r.name_uz AS region_uz
                              FROM facilities f JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id
                              WHERE r.id=? AND f.active=1 AND d.active=1 AND r.active=1 ORDER BY d.name_ru, f.name_ru""", (reg["id"],)):
            add(r, "region")
    return out


def _call(request: Request, body: dict, fn):
    try:
        with tx() as c:
            u = _person(c, str(body.get("init_data", "")))
            return fn(c, u)
    except TgAuthError as e:
        return JSONResponse({"error": e.message}, e.status)
    except reports.ReportError as e:
        return JSONResponse({"error": e.message, **({"details": e.details} if e.details else {})}, e.status)


async def _body(request: Request) -> dict:
    try:
        b = await request.json()
    except ValueError:
        return {}
    return b if isinstance(b, dict) else {}


def _values(raw) -> dict:
    """The figures from the page: whole numbers only; an empty or wrong field is simply absent (the server then names it)."""
    out = {}
    for k, v in (raw if isinstance(raw, dict) else {}).items():
        if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool):
            out[k] = v
    return out


@router.post("/tg/api/start")
async def start(request: Request):
    body = await _body(request)

    def fn(c, u):
        lang = u["lang"] if u["lang"] in ("ru", "uz") else "uz"
        st = all_settings(c)
        facs = facilities_of(c, u["tg_id"], lang)
        cur = reports.pinned(c, u["tg_id"])                                   # the facility of the person: the page opens it at once
        if not cur and len(facs) == 1:
            cur = facs[0]["id"]
        return {"current": cur or 0, "lang": lang, "name": " ".join(x for x in (u["first_name"], u["last_name"]) if x), "facilities": facs, "questions": questions(c, lang),
                "dates": [d.isoformat() for d in reports.allowed_dates(st)], "today": today().isoformat(), "yesterday": (today() - timedelta(days=1)).isoformat(), "passport": q8.PASSPORT,
                "note": {"enabled": st["note_enabled"] == "1", "max": bot.NOTE_MAX}, "ems": bool(ems.user_regions(c, u["tg_id"]))}
    return _call(request, body, fn)


@router.post("/tg/api/form")
async def form(request: Request):
    """What the page needs after the facility and the date are chosen: the report that is already there (to correct it), the previous one (the beds are offered as they were)."""
    body = await _body(request)

    def fn(c, u):
        lang = u["lang"] if u["lang"] in ("ru", "uz") else "uz"
        st = all_settings(c)
        fid, d = int(body.get("facility_id") or 0), str(body.get("date", ""))
        if not reports.access(c, u["tg_id"], fid):
            raise reports.ReportError("У вас нет прав отправлять отчёт за это учреждение", 403)
        dd = reports.parse_date(d)
        rep = reports.find(c, fid, d)
        pin = reports.pin(c, u["tg_id"], fid)                                 # picking the facility makes it the person's own: opened at once next time, reminders come for it
        out = {"pin": {"changed": pin["changed"], "via_region": pin["via_region"]}, "exists": False, "can_edit": True, "values": {}, "prev": {}, "prev_date": "", "returned": ""}
        if rep is None and dd not in reports.allowed_dates(st):
            dates = reports.allowed_dates(st)
            raise reports.ReportError(f"За эту дату отчёт отправить нельзя: можно с {dates[-1].isoformat()} по {dates[0].isoformat()}", 422)
        if rep:
            out.update(exists=True, can_edit=reports.user_can_edit(rep, st), values=reports.answers_of(c, rep), version=rep["version"], sent=rep["submitted_at"][:16],
                       returned=rep["return_reason"] if rep["status"] == "returned" else "")
        prev = c.execute("SELECT id, report_date FROM reports WHERE facility_id=? AND report_date<? ORDER BY report_date DESC LIMIT 1", (fid, d)).fetchone()
        if prev:
            out.update(prev=reports.answers_of(c, prev), prev_date=prev["report_date"])
        beds, since = q8.passport(c, fid, d)                                  # the beds are asked once; after that they are carried over, and looked at again with the first report of a month
        out.update(beds=beds, beds_date=since, beds_check=bool(beds) and since[:7] != d[:7])
        return out
    return _call(request, body, fn)


@router.post("/tg/api/validate")
async def validate(request: Request):
    """The rules of the system on what is typed so far (the missing figures are not an error yet): the messages in the language of the person."""
    body = await _body(request)

    def fn(c, u):
        lang = u["lang"] if u["lang"] in ("ru", "uz") else "uz"
        fid = int(body.get("facility_id") or 0)
        if not reports.access(c, u["tg_id"], fid):
            raise reports.ReportError("У вас нет прав отправлять отчёт за это учреждение", 403)
        res = rules.validate(c, reports._clean(c, _values(body.get("values"))), lang, fid, str(body.get("date", "")) or None, partial=True)
        return {"errors": res["errors"], "warnings": res["warnings"], "fields": res["fields"]}
    return _call(request, body, fn)


@router.post("/tg/api/submit")
async def submit(request: Request):
    body = await _body(request)

    def fn(c, u):
        lang = u["lang"] if u["lang"] in ("ru", "uz") else "uz"
        fid, d = int(body.get("facility_id") or 0), str(body.get("date", ""))
        out = reports.submit(c, fid, d, _values(body.get("values")), reports.by_tg(u), lang)
        note = str(body.get("note") or "").strip()
        if note and all_settings(c)["note_enabled"] == "1":
            bot.store_note(c, fid, d, u, note)
        f = reports.facility_info(c, fid)
        return {"ok": True, "created": bool(out.get("created")), "version": out["version"], "late": bool(out.get("late")), "warnings": out.get("warnings", []),
                "facility": _name(f, lang, "name"), "date": d, "note_sent": bool(note), "at": now()}
    return _call(request, body, fn)
