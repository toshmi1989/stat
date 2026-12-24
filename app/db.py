"""SQLite storage (WAL): territories, staff, Telegram users and their assignments, access requests, configurable
indicators and validation rules, reports with immutable versions, settings, audit log.

What the database itself enforces, because the technical requirements ask for it: report versions and the audit
log are append-only (§11), one report per facility and date (§4.5, §13.3)."""
import contextlib
import json
import os
import sqlite3
from contextlib import contextmanager
from .translit import lat
from datetime import date, datetime, timedelta, timezone

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(__file__)), "data"))
DB_PATH = os.path.join(DATA_DIR, "flu.db")
TZ = timezone(timedelta(hours=5))   # Asia/Tashkent has no daylight saving time


def now() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def today() -> date:
    """Today in Tashkent. FLU_TODAY=YYYY-MM-DD pins the date (tests, demos)."""
    pinned = os.environ.get("FLU_TODAY")
    return date.fromisoformat(pinned) if pinned else datetime.now(TZ).date()


def now_dt() -> datetime:
    """The current moment in Tashkent; with FLU_TODAY pinned, that day at the time FLU_NOW (default 12:00)."""
    pinned = os.environ.get("FLU_TODAY")
    if pinned:
        hh, mm = (os.environ.get("FLU_NOW", "12:00").split(":") + ["0"])[:2]
        return datetime.fromisoformat(pinned).replace(hour=int(hh), minute=int(mm), tzinfo=TZ)
    return datetime.now(TZ)


TABLES = """
CREATE TABLE IF NOT EXISTS staff (
    id INTEGER PRIMARY KEY,
    login TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer' CHECK (role IN ('super_admin','admin','viewer')),
    active INTEGER NOT NULL DEFAULT 1,
    tg_id TEXT NOT NULL DEFAULT '',
    can_manage_users INTEGER NOT NULL DEFAULT 0,
    can_manage_territories INTEGER NOT NULL DEFAULT 0,
    can_edit_reports INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS staff_scope (staff_id INTEGER NOT NULL REFERENCES staff(id) ON DELETE CASCADE, region_id INTEGER NOT NULL, PRIMARY KEY (staff_id, region_id));
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, staff_id INTEGER NOT NULL REFERENCES staff(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS regions (id INTEGER PRIMARY KEY, name_ru TEXT NOT NULL, name_uz TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS districts (id INTEGER PRIMARY KEY, region_id INTEGER NOT NULL REFERENCES regions(id), name_ru TEXT NOT NULL, name_uz TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS facilities (
    id INTEGER PRIMARY KEY,
    district_id INTEGER NOT NULL REFERENCES districts(id),
    name_ru TEXT NOT NULL, name_uz TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    contact TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT ''
);

-- the head of the health department of a region (and a reserve one): full name and phone, like the responsible person of a facility
CREATE TABLE IF NOT EXISTS region_contacts (
    id INTEGER PRIMARY KEY,
    region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
    kind TEXT NOT NULL DEFAULT 'main',
    fio TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT ''
);
-- the person responsible for a facility (the head physician or whoever the administrator names): full name and phone, whether or not he is already in the bot
CREATE TABLE IF NOT EXISTS facility_contacts (
    id INTEGER PRIMARY KEY,
    facility_id INTEGER NOT NULL REFERENCES facilities(id) ON DELETE CASCADE,
    kind TEXT NOT NULL DEFAULT 'main',                        -- main | reserve
    fio TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',   -- phone: digits only, 998XXXXXXXXX (several numbers: separated by a comma)
    created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tg_users (
    tg_id TEXT PRIMARY KEY,
    first_name TEXT NOT NULL DEFAULT '', last_name TEXT NOT NULL DEFAULT '', username TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL DEFAULT 'ru',
    phone TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT '', last_seen TEXT NOT NULL DEFAULT '',
    facility_id INTEGER                                       -- the facility the person last picked to report for: opened at once next time, and the one the reminders are about
);
-- who may report for which facility: the primary responsible person and, if the administrator wishes, a reserve one
CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY,
    tg_id TEXT NOT NULL REFERENCES tg_users(tg_id),
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    kind TEXT NOT NULL DEFAULT 'primary' CHECK (kind IN ('primary','reserve')),
    fio TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER, created_at TEXT NOT NULL DEFAULT '',
    UNIQUE (tg_id, facility_id)
);
-- access to a whole region: the person reports for any facility of it (any district)
CREATE TABLE IF NOT EXISTS region_access (
    id INTEGER PRIMARY KEY,
    tg_id TEXT NOT NULL REFERENCES tg_users(tg_id),
    region_id INTEGER NOT NULL REFERENCES regions(id),
    kind TEXT NOT NULL DEFAULT 'primary' CHECK (kind IN ('primary','reserve')),
    fio TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER, created_at TEXT NOT NULL DEFAULT '',
    UNIQUE (tg_id, region_id)
);
-- the ambulance service (the second source): one sender per region, the questions of its own, one report per region and day; nothing of it is mixed into the hospital tables
CREATE TABLE IF NOT EXISTS ems_indicators (
    code TEXT PRIMARY KEY, name_ru TEXT NOT NULL, name_uz TEXT NOT NULL DEFAULT '', hint_ru TEXT NOT NULL DEFAULT '', hint_uz TEXT NOT NULL DEFAULT '',
    short_ru TEXT NOT NULL DEFAULT '', short_uz TEXT NOT NULL DEFAULT '', sort INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
    required INTEGER NOT NULL DEFAULT 1, parent_code TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS ems_contacts (
    id INTEGER PRIMARY KEY, region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
    fio TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS ems_access (
    id INTEGER PRIMARY KEY, tg_id TEXT NOT NULL REFERENCES tg_users(tg_id), region_id INTEGER NOT NULL REFERENCES regions(id),
    fio TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT '', UNIQUE (tg_id, region_id)
);
-- the people who send the ambulance summary for ALL the regions (one person, or a few): the phone is the proof, tg_id is filled when that phone is sent to the bot
CREATE TABLE IF NOT EXISTS ems_senders (
    id INTEGER PRIMARY KEY, fio TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', tg_id TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS ems_reports (
    id INTEGER PRIMARY KEY, region_id INTEGER NOT NULL REFERENCES regions(id), report_date TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
    submitted_by TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '', UNIQUE (region_id, report_date)
);
CREATE TABLE IF NOT EXISTS ems_values (
    report_id INTEGER NOT NULL REFERENCES ems_reports(id) ON DELETE CASCADE, code TEXT NOT NULL, value INTEGER NOT NULL, PRIMARY KEY (report_id, code)
);
-- people the administrator registered by @username before they ever wrote to the bot: the access is given when they do
CREATE TABLE IF NOT EXISTS preapproved (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL,
    region_id INTEGER NOT NULL REFERENCES regions(id),
    facility_id INTEGER REFERENCES facilities(id),
    kind TEXT NOT NULL DEFAULT 'primary', fio TEXT NOT NULL DEFAULT '',
    created_by INTEGER, created_at TEXT NOT NULL,
    used_at TEXT NOT NULL DEFAULT '', used_tg_id TEXT NOT NULL DEFAULT ''
);
-- the last, optional question of the bot: a confidential message for the Ministry of Health. Only the super administrator reads it (never regional staff), it is not part of
-- the report, not in exports and not in the audit log.
CREATE TABLE IF NOT EXISTS ministry_messages (
    id INTEGER PRIMARY KEY,
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    report_date TEXT NOT NULL,
    tg_id TEXT NOT NULL, sender TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL, created_at TEXT NOT NULL,
    read_at TEXT NOT NULL DEFAULT '', read_by INTEGER,
    thread_id INTEGER, direction TEXT NOT NULL DEFAULT 'in', staff_id INTEGER, error TEXT NOT NULL DEFAULT '', hidden INTEGER NOT NULL DEFAULT 0
);
-- proposals of the people of the bot to add or to remove a facility; nothing changes until a person with the section «Территории» of that region decides on the site
CREATE TABLE IF NOT EXISTS facility_proposals (
    id INTEGER PRIMARY KEY,
    region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                                       -- add | remove
    name TEXT NOT NULL,                                       -- the proposed name (add) or the name of the facility when it was proposed (remove)
    facility_id INTEGER,                                      -- remove: the facility; add: the facility created when the proposal was accepted
    comment TEXT NOT NULL DEFAULT '',
    tg_id TEXT NOT NULL, created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',                       -- new | done | rejected
    handled_by INTEGER, handled_at TEXT NOT NULL DEFAULT '', handled_comment TEXT NOT NULL DEFAULT ''
);
-- broadcasts written on the site and sent to the people of the bot; one log row per recipient
CREATE TABLE IF NOT EXISTS broadcasts (
    id INTEGER PRIMARY KEY, created_by INTEGER, created_at TEXT NOT NULL,
    text_ru TEXT NOT NULL DEFAULT '', text_uz TEXT NOT NULL DEFAULT '', audience TEXT NOT NULL DEFAULT '{}',
    total INTEGER NOT NULL DEFAULT 0, sent INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'sending', finished_at TEXT NOT NULL DEFAULT '', heartbeat TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS broadcast_log (
    broadcast_id INTEGER NOT NULL REFERENCES broadcasts(id) ON DELETE CASCADE, tg_id TEXT NOT NULL, lang TEXT NOT NULL DEFAULT 'uz',
    status TEXT NOT NULL DEFAULT 'queued', error TEXT NOT NULL DEFAULT '', at TEXT NOT NULL DEFAULT '', PRIMARY KEY (broadcast_id, tg_id)
);
-- texts of broadcasts that people saved to use again (with the audience they were written for); the ready-made ones live in the code (app/broadcast.py)
CREATE TABLE IF NOT EXISTS broadcast_templates (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, text_ru TEXT NOT NULL DEFAULT '', text_uz TEXT NOT NULL DEFAULT '', audience TEXT NOT NULL DEFAULT '{}',
    created_by INTEGER, created_at TEXT NOT NULL
);
-- broadcasts that go by themselves: once, every day or on weekdays at a time; the audience and the figures in the text are taken at the moment of sending
CREATE TABLE IF NOT EXISTS broadcast_schedules (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL,
    audience TEXT NOT NULL DEFAULT '{}', text_ru TEXT NOT NULL DEFAULT '', text_uz TEXT NOT NULL DEFAULT '',
    repeat TEXT NOT NULL DEFAULT 'once', at_time TEXT NOT NULL DEFAULT '18:00', run_date TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1, last_run_date TEXT NOT NULL DEFAULT '', last_broadcast_id INTEGER, last_result TEXT NOT NULL DEFAULT ''
);
-- profile photos fetched from Telegram (the bot token never leaves the server): found=0 means the person has none or hides it
CREATE TABLE IF NOT EXISTS tg_avatars (tg_id TEXT PRIMARY KEY, data BLOB, fetched_at TEXT NOT NULL, found INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS access_requests (
    id INTEGER PRIMARY KEY,
    tg_id TEXT NOT NULL REFERENCES tg_users(tg_id),
    region_id INTEGER, district_id INTEGER, facility_id INTEGER REFERENCES facilities(id),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    created_at TEXT NOT NULL, decided_by INTEGER, decided_at TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT ''
);

-- the list of reported figures is data, not code (§5.5)
CREATE TABLE IF NOT EXISTS indicators (
    code TEXT PRIMARY KEY,
    grp TEXT NOT NULL DEFAULT 'extra',
    name_ru TEXT NOT NULL, name_uz TEXT NOT NULL DEFAULT '',
    hint_ru TEXT NOT NULL DEFAULT '', hint_uz TEXT NOT NULL DEFAULT '',
    agg TEXT NOT NULL DEFAULT 'sum' CHECK (agg IN ('sum','last','max')),
    sort INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    core INTEGER NOT NULL DEFAULT 0,
    required INTEGER NOT NULL DEFAULT 1,
    parent_code TEXT NOT NULL DEFAULT ''                      -- «of them»: the question this one is an addition to (its answer cannot be larger); shown with it in the bot
);
CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL DEFAULT 'error' CHECK (kind IN ('error','warning')),
    expr TEXT NOT NULL,
    message_ru TEXT NOT NULL, message_uz TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0, core INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    report_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'sent' CHECK (status IN ('sent','returned')),
    version INTEGER NOT NULL DEFAULT 1,
    corrected INTEGER NOT NULL DEFAULT 0,
    locked INTEGER NOT NULL DEFAULT 0,
    late INTEGER NOT NULL DEFAULT 0,
    submitted_by TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    return_reason TEXT NOT NULL DEFAULT '',
    UNIQUE (facility_id, report_date)
);
CREATE TABLE IF NOT EXISTS report_values (report_id INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE, code TEXT NOT NULL, value INTEGER NOT NULL, PRIMARY KEY (report_id, code));
CREATE TABLE IF NOT EXISTS report_versions (
    id INTEGER PRIMARY KEY,
    report_id INTEGER NOT NULL REFERENCES reports(id),
    version INTEGER NOT NULL,
    action TEXT NOT NULL,
    by_kind TEXT NOT NULL DEFAULT 'system',
    by_id TEXT NOT NULL DEFAULT '',
    by_name TEXT NOT NULL DEFAULT '',
    at TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    vals TEXT NOT NULL DEFAULT '{}',
    changes TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notify_log (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, tg_id TEXT NOT NULL DEFAULT '', day TEXT NOT NULL DEFAULT '', slot TEXT NOT NULL DEFAULT '',
    ok INTEGER NOT NULL DEFAULT 1, detail TEXT NOT NULL DEFAULT '', at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bot_state (tg_id TEXT PRIMARY KEY, state TEXT NOT NULL DEFAULT '', data TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, staff_id INTEGER, actor TEXT NOT NULL DEFAULT '', action TEXT NOT NULL, entity TEXT NOT NULL DEFAULT '', entity_id TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '{}', ip TEXT NOT NULL DEFAULT '', at TEXT NOT NULL
);
"""
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_reports_date ON reports(report_date);
CREATE INDEX IF NOT EXISTS idx_reports_fac ON reports(facility_id, report_date);
CREATE INDEX IF NOT EXISTS idx_vals_report ON report_values(report_id);
CREATE INDEX IF NOT EXISTS idx_fac_district ON facilities(district_id);
CREATE INDEX IF NOT EXISTS idx_dist_region ON districts(region_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_preapp ON preapproved(username, region_id, ifnull(facility_id, 0)) WHERE used_at = '';
CREATE INDEX IF NOT EXISTS idx_assign_fac ON assignments(facility_id);
CREATE INDEX IF NOT EXISTS idx_regacc_tg ON region_access(tg_id);
CREATE INDEX IF NOT EXISTS idx_versions_report ON report_versions(report_id, id);
CREATE INDEX IF NOT EXISTS idx_rcontacts ON region_contacts(region_id);
CREATE INDEX IF NOT EXISTS idx_fcontacts ON facility_contacts(facility_id);
CREATE INDEX IF NOT EXISTS idx_ems_rep ON ems_reports(report_date, region_id);
CREATE INDEX IF NOT EXISTS idx_ems_acc ON ems_access(tg_id);
CREATE INDEX IF NOT EXISTS idx_notify ON notify_log(kind, day, tg_id, slot);
"""
TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS versions_no_update BEFORE UPDATE ON report_versions BEGIN SELECT RAISE(ABORT, 'История версий неизменяема'); END;
CREATE TRIGGER IF NOT EXISTS versions_no_delete BEFORE DELETE ON report_versions BEGIN SELECT RAISE(ABORT, 'История версий неизменяема'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT, 'Журнал неизменяем'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT, 'Журнал неизменяем'); END;
"""

REGIONS = [("Республика Каракалпакстан", "Қорақалпоғистон Республикаси"), ("Андижанская область", "Андижон вилояти"), ("Бухарская область", "Бухоро вилояти"),
           ("Джизакская область", "Жиззах вилояти"), ("Кашкадарьинская область", "Қашқадарё вилояти"), ("Навоийская область", "Навоий вилояти"),
           ("Наманганская область", "Наманган вилояти"), ("Самаркандская область", "Самарқанд вилояти"), ("Сурхандарьинская область", "Сурхондарё вилояти"),
           ("Сырдарьинская область", "Сирдарё вилояти"), ("Ташкентская область", "Тошкент вилояти"), ("Ферганская область", "Фарғона вилояти"),
           ("Хорезмская область", "Хоразм вилояти"), ("город Ташкент", "Тошкент шаҳри")]

# The questionnaire (the order is the order of the questions in the bot). code, group, name_ru, name_uz, hint_ru, hint_uz, aggregation
# (sum = a flow added over days, last = a state taken on the latest day). The Uzbek text is the official wording of the questions, in Latin.
INDICATORS = [
    ('beds_total', 'beds', 'Общее количество коек', 'Jami o‘rinlar soni',
     'Все койки учреждения, в том числе не отведённые под грипп и ОРВИ.', 'Muassasadagi barcha o‘rinlar (koykalar) soni, gripp va ORVI uchun ajratilmaganlari ham.', 'last'),
    ('beds_flu', 'beds', 'Из них выделено для больных гриппом и ОРВИ', 'Shundan gripp va ORVI bilan kasallangan bemorlar uchun ajratilgan o‘rinlar soni',
     'Из общего числа коек — те, что отведены больным гриппом и ОРВИ.', 'Jami o‘rinlardan gripp va ORVI bilan kasallangan bemorlar uchun ajratilganlari.', 'last'),
    ('beds_children', 'beds', 'Из них коек для детей', 'Shundan nechtasi bolalar uchun',
     'Из коек, отведённых больным гриппом и ОРВИ, — те, что предназначены для детей.', 'Gripp va ORVI uchun ajratilgan o‘rinlardan bolalar uchun mo‘ljallanganlari.', 'last'),
    ('visits', 'visits', 'Общее количество обращений', 'Jami murojaatlar soni',
     'Сколько всего человек обратились за отчётный день.', 'Hisobot kuni davomida murojaat qilgan bemorlarning umumiy soni.', 'sum'),
    ('visits_flu', 'visits', 'Из них обращений больных гриппом и ОРВИ', 'Shundan gripp va ORVI bilan kasallangan bemorlar murojaatlari soni',
     'Из общего числа обращений — обращения больных гриппом и ОРВИ.', 'Jami murojaatlardan gripp va ORVI bilan kasallangan bemorlar murojaatlari.', 'sum'),
    ('hosp', 'hosp', 'Количество пациентов, госпитализированных за отчётный день', 'Hisobot kuni davomida shifoxonaga yotqizilgan bemorlar soni',
     'Сколько пациентов поступило в стационар за отчётный день.', 'Hisobot kuni davomida shifoxonaga yangi yotqizilgan bemorlar.', 'sum'),
    ('hosp_flu', 'hosp', 'Из них больных гриппом и ОРВИ', 'Shundan gripp va ORVI bilan kasallangan bemorlar soni',
     'Из госпитализированных за отчётный день — больные гриппом и ОРВИ.', 'Hisobot kuni yotqizilganlardan gripp va ORVI bilan kasallangan bemorlar.', 'sum'),
    ('occ_pregnant', 'hosp', 'Из них беременные женщины', 'Shundan homilador ayollar',
     'Из госпитализированных с гриппом и ОРВИ — беременные женщины.', 'Gripp va ORVI bilan yotqizilganlardan homilador ayollar.', 'sum'),
    ('occ_children', 'hosp', 'Из них дети', 'Shundan bolalar',
     'Из госпитализированных с гриппом и ОРВИ — дети.', 'Gripp va ORVI bilan yotqizilganlardan bolalar.', 'sum'),
    ('severe', 'visits', 'Количество пациентов в тяжёлом состоянии', 'Og‘ir ahvoldagi bemorlar soni',
     'Сколько пациентов в тяжёлом состоянии.', 'Og‘ir ahvoldagi bemorlar soni.', 'last'),
    ('extreme', 'visits', 'Количество пациентов в крайне тяжёлом состоянии', 'O‘ta og‘ir ahvoldagi bemorlar soni',
     'Сколько пациентов в крайне тяжёлом состоянии.', 'O‘ta og‘ir ahvoldagi bemorlar soni.', 'last'),
    ('extreme_pregnant', 'visits', 'Из них беременные в крайне тяжёлом состоянии', 'Shundan o‘ta og‘ir ahvoldagi homilador ayollar',
     'Из крайне тяжёлых — беременные женщины.', 'O‘ta og‘ir ahvoldagi bemorlardan homilador ayollar.', 'last'),
    ('extreme_children', 'visits', 'Из них дети в крайне тяжёлом состоянии', 'Shundan o‘ta og‘ir ahvoldagi bolalar',
     'Из крайне тяжёлых — дети.', 'O‘ta og‘ir ahvoldagi bemorlardan bolalar.', 'last'),
    ('disch', 'hosp', 'Количество пациентов, выписанных из стационара за отчётный день', 'Hisobot kuni davomida shifoxonadan chiqarilgan bemorlar soni',
     'Сколько пациентов выписано из стационара за отчётный день.', 'Hisobot kuni davomida shifoxonadan chiqarilgan bemorlar.', 'sum'),
]
RETIRED = ("severe_pregnant", "severe_children")   # asked before the questionnaire of v2; kept (hidden) so that the old reports still show them

RULES = [
    ("error", "beds_flu <= beds_total", "Коек для больных гриппом и ОРВИ ({beds_flu}) больше общего числа коек ({beds_total}).", "Грипп ва ОРВИ учун ажратилган ўринлар ({beds_flu}) жами ўринлардан ({beds_total}) кўп."),
    ("error", "beds_children <= beds_flu", "Коек для детей ({beds_children}) больше коек для больных гриппом и ОРВИ ({beds_flu}).", "Bolalar uchun o‘rinlar ({beds_children}) gripp va ORVI uchun ajratilgan o‘rinlardan ({beds_flu}) ko‘p."),
    ("error", "visits_flu <= visits", "Обращений больных гриппом и ОРВИ ({visits_flu}) больше, чем всего обращений ({visits}).", "Gripp va ORVI bilan kasallangan bemorlar murojaatlari ({visits_flu}) jami murojaatlardan ({visits}) ko‘p."),
    ("error", "hosp_flu <= hosp", "Госпитализированных с гриппом и ОРВИ ({hosp_flu}) больше, чем всего госпитализированных ({hosp}).", "Gripp va ORVI bilan yotqizilganlar ({hosp_flu}) jami yotqizilganlardan ({hosp}) ko‘p."),
    ("error", "occ_pregnant <= hosp_flu", "Беременных ({occ_pregnant}) больше, чем госпитализированных с гриппом и ОРВИ ({hosp_flu}).", "Homilador ayollar ({occ_pregnant}) gripp va ORVI bilan yotqizilganlardan ({hosp_flu}) ko‘p."),
    ("error", "occ_children <= hosp_flu", "Детей ({occ_children}) больше, чем госпитализированных с гриппом и ОРВИ ({hosp_flu}).", "Bolalar ({occ_children}) gripp va ORVI bilan yotqizilganlardan ({hosp_flu}) ko‘p."),
    ("error", "severe <= visits", "Тяжёлых пациентов ({severe}) больше, чем обращений ({visits}).", "Оғир беморлар ({severe}) мурожаатлардан ({visits}) кўп."),
    ("error", "extreme <= visits", "Крайне тяжёлых пациентов ({extreme}) больше, чем обращений ({visits}).", "Ўта оғир беморлар ({extreme}) мурожаатлардан ({visits}) кўп."),
    ("error", "extreme_pregnant <= extreme", "Беременных в крайне тяжёлом состоянии ({extreme_pregnant}) больше, чем крайне тяжёлых ({extreme}).", "Ўта оғир аҳволдаги ҳомиладорлар ({extreme_pregnant}) ўта оғир беморлардан ({extreme}) кўп."),
    ("error", "extreme_children <= extreme", "Детей в крайне тяжёлом состоянии ({extreme_children}) больше, чем крайне тяжёлых ({extreme}).", "Ўта оғир аҳволдаги болалар ({extreme_children}) ўта оғир беморлардан ({extreme}) кўп."),
    ("warning", "hosp <= visits", "Госпитализаций ({hosp}) больше, чем обращений ({visits}). Проверьте данные.", "Ётқизилганлар ({hosp}) мурожаатлардан ({visits}) кўп. Маълумотларни текширинг."),
    ("warning", "severe + extreme <= visits", "Тяжёлых и крайне тяжёлых вместе ({severe} + {extreme}) больше, чем обращений ({visits}).", "Оғир ва ўта оғир беморлар биргаликда ({severe} + {extreme}) мурожаатлардан ({visits}) кўп."),
]
SETTINGS = {
    "deadline_time": "18:00", "deadline_day_offset": "0", "backfill_days": "2",
    "webapp_url": "", "remind_enabled": "1", "remind_times": "15:00,17:30", "remind_weekdays": "1,2,3,4,5,6,7", "admin_summary_time": "18:30", "admin_overdue_time": "20:00",
    "allow_user_edit": "1", "edit_window_hours": "24", "lock_after_days": "3",
    "occ_elevated": "70", "occ_critical": "85", "fac_occ_warn": "90",
    "growth_warn_pct": "30", "growth_crit_pct": "60", "severe_growth_pct": "25", "hosp_growth_pct": "30",
    "note_enabled": "1", "q_hints": "0", "default_lang": "uz", "org_title": "Министерство здравоохранения Республики Узбекистан",
}


def connect() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=5000")
    return c


@contextmanager
def tx():
    c = connect()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init_db() -> None:
    from . import auth

    with tx() as c:
        c.executescript(TABLES)
        c.executescript(INDEXES)
        c.executescript(TRIGGERS)
        if not c.execute("SELECT 1 FROM regions LIMIT 1").fetchone():
            for i, (ru, uz) in enumerate(REGIONS, 1):
                c.execute("INSERT INTO regions(id, name_ru, name_uz, sort) VALUES (?,?,?,?)", (i, ru, lat(uz), i))
        if not c.execute("SELECT 1 FROM indicators LIMIT 1").fetchone():
            for i, (code, grp, ru, uz, hru, huz, agg) in enumerate(INDICATORS, 1):
                c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, hint_ru, hint_uz, agg, sort, core) VALUES (?,?,?,?,?,?,?,?,1)", (code, grp, ru, uz, hru, huz, agg, i))
        if not c.execute("SELECT 1 FROM rules LIMIT 1").fetchone():
            for i, (kind, expr, ru, uz) in enumerate(RULES, 1):
                c.execute("INSERT INTO rules(kind, expr, message_ru, message_uz, sort, core) VALUES (?,?,?,?,?,1)", (kind, expr, ru, lat(uz), i))
        for k, v in SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?,?)", (k, v))
        for col, ddl in (("thread_id", "INTEGER"), ("direction", "TEXT NOT NULL DEFAULT 'in'"), ("staff_id", "INTEGER"), ("error", "TEXT NOT NULL DEFAULT ''"), ("hidden", "INTEGER NOT NULL DEFAULT 0")):     # a database made before the dialogues
            if col not in {r["name"] for r in c.execute("PRAGMA table_info(ministry_messages)")}:
                c.execute(f"ALTER TABLE ministry_messages ADD COLUMN {col} {ddl}")
        c.execute("UPDATE ministry_messages SET thread_id=id WHERE thread_id IS NULL")
        if "facility_id" not in {r["name"] for r in c.execute("PRAGMA table_info(tg_users)")}:                # a database made before the facility was remembered for the person
            c.execute("ALTER TABLE tg_users ADD COLUMN facility_id INTEGER")
        if "can_manage_territories" not in {r["name"] for r in c.execute("PRAGMA table_info(staff)")}:      # a database made before the territories of the administrators
            c.execute("ALTER TABLE staff ADD COLUMN can_manage_territories INTEGER NOT NULL DEFAULT 0")
        if "required" not in {r["name"] for r in c.execute("PRAGMA table_info(indicators)")}:                # a database made before the editor of the questionnaire
            c.execute("ALTER TABLE indicators ADD COLUMN required INTEGER NOT NULL DEFAULT 1")
        if "parent_code" not in {r["name"] for r in c.execute("PRAGMA table_info(indicators)")}:
            c.execute("ALTER TABLE indicators ADD COLUMN parent_code TEXT NOT NULL DEFAULT ''")
        for col in ("short_ru", "short_uz"):                                                                  # a short name of a question: the head of a column in the tables
            if col not in {r["name"] for r in c.execute("PRAGMA table_info(indicators)")}:
                c.execute(f"ALTER TABLE indicators ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
        if "beds" not in {r["name"] for r in c.execute("PRAGMA table_info(facilities)")}:                  # a database made before the editor of territories
            c.execute("ALTER TABLE facilities ADD COLUMN beds INTEGER")
        if "heartbeat" not in {r["name"] for r in c.execute("PRAGMA table_info(broadcasts)")}:
            c.execute("ALTER TABLE broadcasts ADD COLUMN heartbeat TEXT NOT NULL DEFAULT ''")
        questionnaire_v2(c)
        region_heads_v1(c)
        questionnaire_texts_v3(c)
        questionnaire_v4(c)
        questionnaire_short_v1(c)
        questionnaire_v5(c)
        ems_v1(c)
        ems_v2(c)
        occupied_unbounded_v4(c)
        occupied_back_v1(c)
        questionnaire_v7(c)
        questionnaire_v8(c)
        if not c.execute("SELECT 1 FROM settings WHERE key='default_lang_uz_v1'").fetchone():     # one time: a database made earlier still has the old default
            c.execute("UPDATE settings SET value='uz' WHERE key='default_lang'")
            c.execute("INSERT INTO settings(key, value) VALUES ('default_lang_uz_v1', ?)", (now(),))
        auth.ensure_admin(c)


def questionnaire_v2(c) -> None:
    """One time, for a database made before the new questionnaire: the twelve questions in the new order and wording (Uzbek in Latin), the two new
    questions about pregnant women and children among the occupied beds, the old «severe: pregnant / children» hidden (their reports stay), the rules and
    the Uzbek names of the regions in Latin."""
    if c.execute("SELECT 1 FROM settings WHERE key='questionnaire_v2'").fetchone():
        return
    for i, (code, grp, ru, uz, hru, huz, agg) in enumerate(INDICATORS, 1):
        if c.execute("SELECT 1 FROM indicators WHERE code=?", (code,)).fetchone():
            c.execute("UPDATE indicators SET grp=?, name_ru=?, name_uz=?, hint_ru=?, hint_uz=?, agg=?, sort=?, active=1, core=1 WHERE code=?", (grp, ru, uz, hru, huz, agg, i, code))
        else:
            c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, hint_ru, hint_uz, agg, sort, core) VALUES (?,?,?,?,?,?,?,?,1)", (code, grp, ru, uz, hru, huz, agg, i))
    for code in RETIRED:
        c.execute("UPDATE indicators SET active=0, sort=?, core=0 WHERE code=?", (900 + RETIRED.index(code), code))
    for r in c.execute("SELECT id, expr FROM rules WHERE core=1").fetchall():
        if any(x in r["expr"] for x in RETIRED):
            c.execute("DELETE FROM rules WHERE id=?", (r["id"],))
    have = {r["expr"] for r in c.execute("SELECT expr FROM rules")}
    mx = c.execute("SELECT COALESCE(MAX(sort),0) FROM rules").fetchone()[0]
    for kind, expr, ru, uz in RULES:
        if expr in have:
            c.execute("UPDATE rules SET message_uz=? WHERE expr=? AND core=1", (lat(uz), expr))
        else:
            mx += 1
            c.execute("INSERT INTO rules(kind, expr, message_ru, message_uz, sort, core) VALUES (?,?,?,?,?,1)", (kind, expr, ru, lat(uz), mx))
    for ru, uz in REGIONS:
        c.execute("UPDATE regions SET name_uz=? WHERE name_ru=? AND name_uz=?", (lat(uz), ru, uz))
    c.execute("INSERT INTO settings(key, value) VALUES ('questionnaire_v2', ?)", (now(),))


def questionnaire_texts_v3(c) -> None:
    """One time: the wording «gripp va ORVI» (flu and acute respiratory infections) in the names and hints of the questions and in the messages of the rules."""
    if c.execute("SELECT 1 FROM settings WHERE key='questionnaire_v3'").fetchone():
        return
    for code, grp, ru, uz, hru, huz, agg in INDICATORS:
        c.execute("UPDATE indicators SET name_ru=?, name_uz=?, hint_ru=?, hint_uz=? WHERE code=? AND core=1", (ru, uz, hru, huz, code))
    for kind, expr, ru, uz in RULES:
        c.execute("UPDATE rules SET message_ru=?, message_uz=? WHERE expr=? AND core=1", (ru, lat(uz), expr))
    c.execute("INSERT INTO settings(key, value) VALUES ('questionnaire_v3', ?)", (now(),))


def occupied_unbounded_v4(c) -> None:
    """One time: the rule «occupied beds <= beds for flu and ARVI» is removed (the number of the occupied beds is no longer limited by the number of the beds)."""
    if c.execute("SELECT 1 FROM settings WHERE key='occupied_unbounded_v4'").fetchone():
        return
    c.execute("DELETE FROM rules WHERE core=1 AND expr='beds_occupied <= beds_flu'")
    c.execute("INSERT INTO settings(key, value) VALUES ('occupied_unbounded_v4', ?)", (now(),))


def occupied_back_v1(c) -> None:
    """One time: the question «how many beds are occupied by patients with flu and ARVI at the end of the day» is asked again, as the last question of the questionnaire
    (the estimate from the admissions was too rough). No rule limits it: the number of the occupied beds may be above the number of the beds. It can be switched off or moved again in the editor."""
    if c.execute("SELECT 1 FROM settings WHERE key='occupied_back_v1'").fetchone():
        return
    if c.execute("SELECT 1 FROM indicators WHERE code='beds_occupied'").fetchone():
        last = c.execute("SELECT COALESCE(MAX(sort), 0) FROM indicators WHERE sort < 900 AND code != 'beds_occupied'").fetchone()[0]
        c.execute("UPDATE indicators SET active=1, required=1, parent_code='', sort=? WHERE code='beds_occupied'", (last + 1,))
    c.execute("INSERT INTO settings(key, value) VALUES ('occupied_back_v1', ?)", (now(),))


# The questionnaire of the Ministry, version 7 (22 questions in four groups): the beds; the visits of the report day; the patients who are in hospital now (a stock,
# not a flow) with the severity blocks; the discharged and the free beds. code: (group, parent, agg, Russian, Uzbek (Cyrillic), short Russian, short Uzbek, hint Russian)
Q7 = [
    ("beds_total", "beds", "", "last", "Всего коек", "Жами ўринлар сони", "Коек всего", "Jami o‘rin", "Сколько всего коек в учреждении."),
    ("beds_icu", "beds", "beds_total", "last", "Из них реанимационных коек", "Шундан реанимацион ўринлар", "Реанимационные", "Reanimatsiya", "Из общего числа коек — реанимационные."),
    ("beds_flu", "beds", "beds_total", "last", "Коек, выделенных для больных гриппом и ОРВИ", "Грипп ва ОРВИ учун ажратилган ўринлар сони", "Для гриппа и ОРВИ", "Gripp va ORVI uchun", "Из общего числа коек — те, что отведены больным гриппом и ОРВИ."),
    ("beds_children", "beds", "beds_flu", "last", "Из них коек для детей", "Шундан болалар учун ажратилган ўринлар", "Коек для детей", "Bolalar uchun o‘rin", "Из коек, отведённых больным гриппом и ОРВИ, — те, что предназначены для детей."),
    ("visits", "visits", "", "sum", "Всего обращений за отчётный день", "Ҳисобот кунидаги жами мурожаатлар сони", "Обращения", "Murojaatlar", "Сколько всего человек обратились за отчётный день."),
    ("visits_flu", "visits", "visits", "sum", "Из них обращений с гриппом и ОРВИ", "Шундан грипп ва ОРВИ билан мурожаатлар сони", "Обращения: грипп и ОРВИ", "Murojaat: gripp va ORVI", "Из всех обращений — обращения больных гриппом и ОРВИ."),
    ("visits_flu_amb", "visits", "visits_flu", "sum", "Из них амбулаторно", "Шундан амбулатор", "Амбулаторно", "Ambulatoriya", "Больные гриппом и ОРВИ, оставленные на амбулаторное лечение."),
    ("visits_flu_inp", "visits", "visits_flu", "sum", "Из них стационарно (госпитализированы)", "Шундан стационар", "Госпитализированы", "Yotqizilgan", "Больные гриппом и ОРВИ, госпитализированные за отчётный день."),
    ("visits_inp_pregnant", "visits", "visits_flu_inp", "sum", "Из госпитализированных — беременные женщины", "Шундан ҳомиладор аёллар", "Госпит.: беременные", "Yotqizilgan: homiladorlar", "Из госпитализированных за отчётный день — беременные женщины."),
    ("visits_inp_children", "visits", "visits_flu_inp", "sum", "Из госпитализированных — дети", "Шундан болалар", "Госпит.: дети", "Yotqizilgan: bolalar", "Из госпитализированных за отчётный день — дети."),
    ("beds_occupied", "inpatients", "", "last", "Сейчас в стационаре с гриппом и ОРВИ — всего больных", "Стационарда ҳозир грипп ва ОРВИ билан даволанаётган жами беморлар сони", "В стационаре", "Statsionarda", "Сколько больных гриппом и ОРВИ лежат в стационаре на конец отчётного дня (все, не только поступившие сегодня)."),
    ("extreme", "inpatients", "beds_occupied", "last", "Из них в крайне тяжёлом состоянии", "Шундан ўта оғир", "Крайне тяжёлые", "O‘ta og‘ir", "Из лежащих в стационаре — в крайне тяжёлом состоянии."),
    ("extreme_pregnant", "inpatients", "extreme", "last", "Из них беременные женщины", "Шундан ҳомиладор аёллар", "Крайне тяжёлые: беременные", "O‘ta og‘ir: homiladorlar", "Из крайне тяжёлых — беременные женщины."),
    ("extreme_children", "inpatients", "extreme", "last", "Из них дети", "Шундан болалар", "Крайне тяжёлые: дети", "O‘ta og‘ir: bolalar", "Из крайне тяжёлых — дети."),
    ("severe", "inpatients", "beds_occupied", "last", "Из них в тяжёлом состоянии", "Шундан оғир", "Тяжёлые", "Og‘ir", "Из лежащих в стационаре — в тяжёлом состоянии."),
    ("severe_pregnant", "inpatients", "severe", "last", "Из них беременные женщины", "Шундан ҳомиладор аёллар", "Тяжёлые: беременные", "Og‘ir: homiladorlar", "Из тяжёлых — беременные женщины."),
    ("severe_children", "inpatients", "severe", "last", "Из них дети", "Шундан болалар", "Тяжёлые: дети", "Og‘ir: bolalar", "Из тяжёлых — дети."),
    ("moderate", "inpatients", "beds_occupied", "last", "Из них в состоянии средней тяжести", "Шундан ўрта", "Средней тяжести", "O‘rta og‘irlikda", "Из лежащих в стационаре — в состоянии средней тяжести."),
    ("moderate_pregnant", "inpatients", "moderate", "last", "Из них беременные женщины", "Шундан ҳомиладор аёллар", "Средние: беременные", "O‘rta: homiladorlar", "Из состояния средней тяжести — беременные женщины."),
    ("moderate_children", "inpatients", "moderate", "last", "Из них дети", "Шундан болалар", "Средние: дети", "O‘rta: bolalar", "Из состояния средней тяжести — дети."),
    ("disch", "outcome", "", "sum", "Выписано из стационара за отчётный день", "Шифохонадан чиқарилган беморлар сони", "Выписки", "Chiqarilganlar", "Сколько больных выписано из стационара за отчётный день (все, не только с гриппом)."),
    ("beds_vacant", "outcome", "", "last", "Свободных коек для больных гриппом и ОРВИ", "Грипп ва ОРВИ беморлар учун бўш ўринлар сони", "Свободно", "Bo‘sh", "Сколько коек для больных гриппом и ОРВИ свободно на конец отчётного дня."),
]
Q7_OFF = ("hosp", "hosp_flu", "occ_pregnant", "occ_children")       # the questions of the old questionnaire: switched off, their figures stay

Q7_RULES = [
    ("error", "beds_icu <= beds_total", "Реанимационных коек ({beds_icu}) больше общего числа коек ({beds_total}).", "Реанимацион ўринлар ({beds_icu}) жами ўринлардан ({beds_total}) кўп."),
    ("error", "beds_flu <= beds_total", "Коек для больных гриппом и ОРВИ ({beds_flu}) больше общего числа коек ({beds_total}).", "Грипп ва ОРВИ учун ажратилган ўринлар ({beds_flu}) жами ўринлардан ({beds_total}) кўп."),
    ("error", "beds_children <= beds_flu", "Коек для детей ({beds_children}) больше коек для больных гриппом и ОРВИ ({beds_flu}).", "Болалар учун ўринлар ({beds_children}) грипп ва ОРВИ учун ажратилган ўринлардан ({beds_flu}) кўп."),
    ("error", "visits_flu <= visits", "Обращений с гриппом и ОРВИ ({visits_flu}) больше, чем всего обращений ({visits}).", "Грипп ва ОРВИ билан мурожаатлар ({visits_flu}) жами мурожаатлардан ({visits}) кўп."),
    ("error", "visits_flu_amb + visits_flu_inp == visits_flu", "Амбулаторных ({visits_flu_amb}) и стационарных ({visits_flu_inp}) вместе должно быть столько, сколько обращений с гриппом и ОРВИ ({visits_flu}).", "Амбулатор ({visits_flu_amb}) ва стационар ({visits_flu_inp}) йиғиндиси грипп ва ОРВИ билан мурожаатларга ({visits_flu}) тенг бўлиши керак."),
    ("error", "visits_inp_pregnant <= visits_flu_inp", "Беременных среди госпитализированных ({visits_inp_pregnant}) больше, чем госпитализированных ({visits_flu_inp}).", "Ётқизилганлар орасидаги ҳомиладорлар ({visits_inp_pregnant}) ётқизилганлардан ({visits_flu_inp}) кўп."),
    ("error", "visits_inp_children <= visits_flu_inp", "Детей среди госпитализированных ({visits_inp_children}) больше, чем госпитализированных ({visits_flu_inp}).", "Ётқизилганлар орасидаги болалар ({visits_inp_children}) ётқизилганлардан ({visits_flu_inp}) кўп."),
    ("error", "extreme + severe + moderate <= beds_occupied", "Больных по степени тяжести вместе ({extreme} + {severe} + {moderate}) больше, чем лежит в стационаре ({beds_occupied}).", "Оғирлик даражаси бўйича беморлар йиғиндиси ({extreme} + {severe} + {moderate}) стационардаги беморлардан ({beds_occupied}) кўп."),
    ("error", "extreme_pregnant <= extreme", "Беременных в крайне тяжёлом состоянии ({extreme_pregnant}) больше, чем крайне тяжёлых ({extreme}).", "Ўта оғир аҳволдаги ҳомиладорлар ({extreme_pregnant}) ўта оғир беморлардан ({extreme}) кўп."),
    ("error", "extreme_children <= extreme", "Детей в крайне тяжёлом состоянии ({extreme_children}) больше, чем крайне тяжёлых ({extreme}).", "Ўта оғир аҳволдаги болалар ({extreme_children}) ўта оғир беморлардан ({extreme}) кўп."),
    ("error", "severe_pregnant <= severe", "Беременных в тяжёлом состоянии ({severe_pregnant}) больше, чем тяжёлых ({severe}).", "Оғир аҳволдаги ҳомиладорлар ({severe_pregnant}) оғир беморлардан ({severe}) кўп."),
    ("error", "severe_children <= severe", "Детей в тяжёлом состоянии ({severe_children}) больше, чем тяжёлых ({severe}).", "Оғир аҳволдаги болалар ({severe_children}) оғир беморлардан ({severe}) кўп."),
    ("error", "moderate_pregnant <= moderate", "Беременных в состоянии средней тяжести ({moderate_pregnant}) больше, чем больных средней тяжести ({moderate}).", "Ўрта оғирликдаги ҳомиладорлар ({moderate_pregnant}) ўрта оғирликдаги беморлардан ({moderate}) кўп."),
    ("error", "moderate_children <= moderate", "Детей в состоянии средней тяжести ({moderate_children}) больше, чем больных средней тяжести ({moderate}).", "Ўрта оғирликдаги болалар ({moderate_children}) ўрта оғирликдаги беморлардан ({moderate}) кўп."),
    ("error", "beds_vacant <= beds_flu", "Свободных коек ({beds_vacant}) больше, чем коек для больных гриппом и ОРВИ ({beds_flu}).", "Бўш ўринлар ({beds_vacant}) грипп ва ОРВИ учун ажратилган ўринлардан ({beds_flu}) кўп."),
    ("warning", "beds_vacant + beds_occupied <= beds_flu + 5 or beds_vacant == 0", "Свободных коек ({beds_vacant}) и больных в стационаре ({beds_occupied}) вместе больше, чем коек для гриппа и ОРВИ ({beds_flu}). Проверьте данные.", "Бўш ўринлар ({beds_vacant}) ва стационардаги беморлар ({beds_occupied}) биргаликда грипп ва ОРВИ учун ажратилган ўринлардан ({beds_flu}) кўп. Маълумотларни текширинг."),
]


def questionnaire_v7(c) -> None:
    """One time: the questionnaire of 22 questions (see Q7). The codes whose meaning is the same stay (their old figures stay comparable); «beds_occupied» becomes the number of the patients
    who are in hospital now; the questions of the old questionnaire about the admissions are switched off (not deleted: the old reports keep them); the rules are replaced."""
    if c.execute("SELECT 1 FROM settings WHERE key='questionnaire_v7'").fetchone():
        return
    for i, (code, grp, parent, agg, ru, uz, sru, suz, hint) in enumerate(Q7, 1):
        if c.execute("SELECT 1 FROM indicators WHERE code=?", (code,)).fetchone():
            c.execute("UPDATE indicators SET grp=?, name_ru=?, name_uz=?, hint_ru=?, hint_uz=?, short_ru=?, short_uz=?, agg=?, sort=?, active=1, core=1, required=1, parent_code=? WHERE code=?",
                      (grp, ru, lat(uz), hint, "", sru, suz, agg, i, parent, code))
        else:
            c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, hint_ru, hint_uz, short_ru, short_uz, agg, sort, core, required, parent_code) VALUES (?,?,?,?,?,?,?,?,?,?,1,1,?)",
                      (code, grp, ru, lat(uz), hint, "", sru, suz, agg, i, parent))
    for code in Q7_OFF:
        c.execute("UPDATE indicators SET active=0, parent_code='', sort=900 WHERE code=?", (code,))
    c.execute("DELETE FROM rules WHERE core=1")                                                       # the rules of the old questionnaire; the ones added on the site (core=0) stay
    for i, (kind, expr, ru, uz) in enumerate(Q7_RULES, 1):
        c.execute("INSERT INTO rules(kind, expr, message_ru, message_uz, sort, core) VALUES (?,?,?,?,?,1)", (kind, expr, ru, lat(uz), i))
    c.execute("INSERT INTO settings(key, value) VALUES ('questionnaire_v7', ?)", (now(),))


def questionnaire_v8(c) -> None:
    """One time: the questionnaire about yesterday (see q8.py): the beds once and 15 daily questions. The old questions are switched off, not deleted, and the old reports stay as they are;
    the codes whose meaning is the same (all the beds, the intensive care beds, the visits, the visits with flu) go on. The deadline becomes 10:00 of the next day. The reports that are already in
    for today (the old questionnaire asked about today) are returned: tomorrow morning they are asked again, about the whole day."""
    from . import q8
    if c.execute("SELECT 1 FROM settings WHERE key='questionnaire_v8'").fetchone():
        return
    marks = ",".join("?" * len(q8.CODES))
    c.execute(f"UPDATE indicators SET active=0, sort=900 WHERE core=1 AND code NOT IN ({marks})", q8.CODES)
    c.execute(f"UPDATE indicators SET sort=sort+100 WHERE core=0 AND active=1 AND sort<900 AND code NOT IN ({marks})", q8.CODES)       # the questions added on the site stay, after the new ones
    for i, (code, grp, parent, agg, ru, uz, sru, suz, yru, nru, yuz, nuz) in enumerate(q8.Q8, 1):
        hru, huz = q8.hint(yru, nru), lat(q8.hint(yuz, nuz))
        if c.execute("SELECT 1 FROM indicators WHERE code=?", (code,)).fetchone():
            c.execute("UPDATE indicators SET grp=?, name_ru=?, name_uz=?, hint_ru=?, hint_uz=?, short_ru=?, short_uz=?, agg=?, sort=?, active=1, core=1, required=1, parent_code=? WHERE code=?",
                      (grp, ru, lat(uz), hru, huz, sru, suz, agg, i, parent, code))
        else:
            c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, hint_ru, hint_uz, short_ru, short_uz, agg, sort, core, required, parent_code) VALUES (?,?,?,?,?,?,?,?,?,?,1,1,?)",
                      (code, grp, ru, lat(uz), hru, huz, sru, suz, agg, i, parent))
    c.execute("DELETE FROM rules WHERE core=1")
    for i, (kind, expr, ru, uz) in enumerate(q8.Q8_RULES, 1):
        c.execute("INSERT INTO rules(kind, expr, message_ru, message_uz, sort, core) VALUES (?,?,?,?,?,1)", (kind, expr, ru, lat(uz), i))
    for k, v in q8.SETTINGS_V8.items():
        c.execute("INSERT INTO settings(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, v))
    c.execute("UPDATE reports SET status='returned', return_reason=?, updated_at=? WHERE report_date>=? AND status!='returned'", (q8.RETURN_REASON, now(), today().isoformat()))
    c.execute("INSERT INTO settings(key, value) VALUES ('questionnaire_v8', ?)", (now(),))


# the heads of the regional health departments (ССБ), as the administrator gave them: the region (as written in the list), the full name, the phones
REGION_HEADS = [
    ("Қорақалпоғистон Республикаси", "Курбанов Мурад Исмайлович", "97-789-70-77"),
    ("Андижон вилояти", "Умиджон", "90-380-55-90"),
    ("Бухоро вилояти", "Ражабов Мухсин Мансурович", "97-301-25-00"),
    ("Жиззах вилояти", "Умаров Мамарасул Дўстматович", "94-449-44-15"),
    ("Қашқадарё вилояти", "в.в.б. Қурбонов Низом Азизович", "90-195-07-18"),
    ("Навоий вилояти", "Сафоев Нурали Неъматуллоевич", "94-372-30-00"),
    ("Наманган вилояти", "Алижанов Аброр Алижанович", "91-293-05-55"),
    ("Самарқанд вилояти", "Зайниев Сухроб Собирович", "91-535-51-56"),
    ("Сурхондарё вилояти", "Абдувохидов Комил Муртазаевич", "91-574-44-43"),
    ("Сирдарё вилояти", "Вохид Ёрқулович", "97-394-22-99"),
    ("Тошкент вилояти", "Арзикулов Тўрақул Содиқович", "95-833-44-45\n94-612-46-37"),
    ("Фарғона вилояти", "Анвар Азимжонович", "975950528"),
    ("Хоразм вилояти", "Тангрибердиев Кўпалбай Раимбердиевич", "99-601-80-75"),
    ("Тошкент шаҳар", "Исабеков Ботирбек Абдуллаевич", "99-811-54-55"),
]


def region_heads_v1(c) -> None:
    """One time: the heads of the regional health departments are attached to their regions (only to a region that has no head yet)."""
    if c.execute("SELECT 1 FROM settings WHERE key='region_heads_v1'").fetchone():
        return
    from . import editor
    regions = [dict(r) for r in c.execute("SELECT id, name_ru, name_uz FROM regions")]
    for text, fio, phone in REGION_HEADS:
        reg = editor.match_region(regions, text)
        if reg and not c.execute("SELECT 1 FROM region_contacts WHERE region_id=?", (reg["id"],)).fetchone():
            c.execute("INSERT INTO region_contacts(region_id, kind, fio, phone, created_at, updated_at) VALUES (?,?,?,?,?,?)", (reg["id"], "main", fio, ",".join(editor.phones(phone)), now(), now()))
    c.execute("INSERT INTO settings(key, value) VALUES ('region_heads_v1', ?)", (now(),))


# The questionnaire of the Ministry (13 questions): two new ones (flu visits, flu hospitalized), the discharged moved to the end, «of them» questions tied to the one they add to;
# the question about the occupied beds is no longer asked (it stays, switched off, with its figures).
PARENT = {"beds_flu": "beds_total", "beds_children": "beds_flu", "visits_flu": "visits", "hosp_flu": "hosp", "occ_pregnant": "hosp_flu", "occ_children": "hosp_flu", "extreme_pregnant": "extreme", "extreme_children": "extreme"}
OCCUPIED = ("beds_occupied", "beds", "Количество коек, занятых больными гриппом и ОРВИ на конец отчётного дня",
            "Hisobot kuni yakunida gripp va ORVI bilan kasallangan bemorlar band qilgan o‘rinlar soni", "Сколько коек занято больными гриппом и ОРВИ на конец дня.",
            "Hisobot kuni oxirida gripp va ORVI bilan kasallangan bemorlar yotgan o‘rinlar.", "last")


SHORT = {                                   # code: (Russian, Uzbek): the heads of the columns of the tables
    "beds_total": ("Коек всего", "Jami o‘rin"), "beds_children": ("Коек для детей", "Bolalar uchun o‘rin"), "beds_flu": ("Для гриппа и ОРВИ", "Gripp va ORVI uchun"), "visits": ("Обращения", "Murojaatlar"),
    "visits_flu": ("Обращения: грипп и ОРВИ", "Murojaat: gripp va ORVI"), "hosp": ("Госпитализации", "Yotqizilganlar"), "hosp_flu": ("Госпитализ.: грипп и ОРВИ", "Yotqizilgan: gripp va ORVI"),
    "occ_pregnant": ("Беременные", "Homiladorlar"), "occ_children": ("Дети", "Bolalar"), "severe": ("Тяжёлые", "Og‘ir"), "extreme": ("Крайне тяжёлые", "O‘ta og‘ir"),
    "extreme_pregnant": ("Крайне тяжёлые: беременные", "O‘ta og‘ir: homiladorlar"), "extreme_children": ("Крайне тяжёлые: дети", "O‘ta og‘ir: bolalar"),
    "disch": ("Выписки", "Chiqarilganlar"), "beds_occupied": ("Занято", "Band"),
}


def questionnaire_short_v1(c) -> None:
    """One time: the short names of the known questions (empty ones only: a name written on the site is never overwritten)."""
    if c.execute("SELECT 1 FROM settings WHERE key='questionnaire_short_v1'").fetchone():
        return
    for code, (ru, uz) in SHORT.items():
        c.execute("UPDATE indicators SET short_ru=?, short_uz=? WHERE code=? AND short_ru='' AND short_uz=''", (ru, uz, code))
    c.execute("INSERT INTO settings(key, value) VALUES ('questionnaire_short_v1', ?)", (now(),))


EMS_QUESTIONS = [          # code, Russian, Uzbek (Latin), short Russian, short Uzbek, the question it adds to
    ("ems_calls", "Общее число вызовов", "Jami chaqiruvlar soni", "Вызовов всего", "Jami chaqiruvlar", ""),
    ("ems_orvi", "Из них вызовов по ОРВИ и температуре", "Shundan ORVI va harorat bo‘yicha chaqiruvlar soni", "ОРВИ и температура", "ORVI va harorat", "ems_calls"),
    ("ems_orvi_children", "Из них дети", "Shundan bolalar", "Дети", "Bolalar", "ems_orvi"),
    ("ems_orvi_pregnant", "Из них беременные", "Shundan homilador ayollar", "Беременные", "Homiladorlar", "ems_orvi"),
    ("ems_hosp", "Число госпитализаций по ОРВИ и температуре", "ORVI va harorat bo‘yicha shifoxonaga yotqizilganlar soni", "Госпитализации", "Yotqizilganlar", ""),
    ("ems_hosp_children", "Из них дети", "Shundan bolalar", "Госп.: дети", "Yotq.: bolalar", "ems_hosp"),
    ("ems_hosp_pregnant", "Из них беременные", "Shundan homilador ayollar", "Госп.: беременные", "Yotq.: homiladorlar", "ems_hosp"),
]
EMS_RULES = [("ems_orvi", "ems_calls"), ("ems_orvi_children", "ems_orvi"), ("ems_orvi_pregnant", "ems_orvi"), ("ems_hosp", "ems_orvi"), ("ems_hosp_children", "ems_hosp"), ("ems_hosp_pregnant", "ems_hosp")]


def ems_v1(c) -> None:
    """One time: the questions of the ambulance service (a person sends them for a region, in the bot)."""
    if c.execute("SELECT 1 FROM settings WHERE key='ems_v1'").fetchone():
        return
    for i, (code, ru, uz, sru, suz, parent) in enumerate(EMS_QUESTIONS, 1):
        if not c.execute("SELECT 1 FROM ems_indicators WHERE code=?", (code,)).fetchone():
            c.execute("INSERT INTO ems_indicators(code, name_ru, name_uz, short_ru, short_uz, sort, parent_code) VALUES (?,?,?,?,?,?,?)", (code, ru, uz, sru, suz, i, parent))
    c.execute("INSERT INTO settings(key, value) VALUES ('ems_v1', ?)", (now(),))


def ems_v2(c) -> None:
    """One time: the ambulance summary is sent by one person for all the regions, not by one person per region. What was written per region (phones) becomes the list of the senders."""
    if c.execute("SELECT 1 FROM settings WHERE key='ems_v2'").fetchone():
        return
    from . import editor
    seen = {r["phone"] for r in c.execute("SELECT phone FROM ems_senders")}
    for k in c.execute("SELECT fio, phone FROM ems_contacts ORDER BY id").fetchall():
        for ph in editor.phones(k["phone"]):
            if ph not in seen:
                seen.add(ph)
                u = c.execute("SELECT tg_id FROM tg_users WHERE phone=? AND active=1", (ph,)).fetchone()
                c.execute("INSERT INTO ems_senders(fio, phone, tg_id, created_at) VALUES (?,?,?,?)", (k["fio"], ph, u["tg_id"] if u else "", now()))
    c.execute("INSERT INTO settings(key, value) VALUES ('ems_v2', ?)", (now(),))


def questionnaire_v5(c) -> None:
    """One time, for a database that has already had questionnaire_v4: the question «of them for children» right after the beds for flu and ARVI (it adds to that question)."""
    if c.execute("SELECT 1 FROM settings WHERE key='questionnaire_v5'").fetchone():
        return
    if not c.execute("SELECT 1 FROM indicators WHERE code='beds_children'").fetchone():
        row = c.execute("SELECT sort FROM indicators WHERE code='beds_flu'").fetchone() or c.execute("SELECT sort FROM indicators WHERE code='beds_total'").fetchone()
        at = (row["sort"] if row else 0) + 1
        c.execute("UPDATE indicators SET sort=sort+1 WHERE sort>=? AND sort<900", (at,))
        code, grp, ru, uz, hru, huz, agg = next(x for x in INDICATORS if x[0] == "beds_children")
        short = SHORT["beds_children"]
        c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, hint_ru, hint_uz, short_ru, short_uz, agg, sort, core, required, parent_code) VALUES (?,?,?,?,?,?,?,?,?,?,1,1,'beds_flu')",
                  (code, grp, ru, uz, hru, huz, short[0], short[1], agg, at))
    have = {r["expr"] for r in c.execute("SELECT expr FROM rules")}
    for kind, expr, ru, uz in RULES:
        if expr == "beds_children <= beds_flu" and expr not in have:
            c.execute("INSERT INTO rules(kind, expr, message_ru, message_uz, sort, core) VALUES (?,?,?,?,(SELECT COALESCE(MAX(sort),0)+1 FROM rules),1)", (kind, expr, ru, lat(uz)))
    c.execute("INSERT INTO settings(key, value) VALUES ('questionnaire_v5', ?)", (now(),))


def questionnaire_v4(c) -> None:
    """One time: the questionnaire of the Ministry (see INDICATORS): texts, order, the «of them» links, the new questions, the rules; the occupied beds switched off."""
    if c.execute("SELECT 1 FROM settings WHERE key='questionnaire_v4'").fetchone():
        return
    for i, (code, grp, ru, uz, hru, huz, agg) in enumerate(INDICATORS, 1):
        if c.execute("SELECT 1 FROM indicators WHERE code=?", (code,)).fetchone():
            c.execute("UPDATE indicators SET grp=?, name_ru=?, name_uz=?, hint_ru=?, hint_uz=?, agg=?, sort=?, active=1, core=1, required=1, parent_code=? WHERE code=?",
                      (grp, ru, uz, hru, huz, agg, i, PARENT.get(code, ""), code))
        else:
            c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, hint_ru, hint_uz, agg, sort, core, required, parent_code) VALUES (?,?,?,?,?,?,?,?,1,1,?)", (code, grp, ru, uz, hru, huz, agg, i, PARENT.get(code, "")))
    code, grp, ru, uz, hru, huz, agg = OCCUPIED
    if c.execute("SELECT 1 FROM indicators WHERE code=?", (code,)).fetchone():
        c.execute("UPDATE indicators SET active=0, sort=900, parent_code='' WHERE code=?", (code,))
    else:
        c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, hint_ru, hint_uz, agg, sort, active, core, required) VALUES (?,?,?,?,?,?,?,900,0,1,1)", (code, grp, ru, uz, hru, huz, agg))
    for r in c.execute("SELECT id, expr FROM rules WHERE core=1").fetchall():                  # the rules about the occupied beds go
        if "beds_occupied" in r["expr"]:
            c.execute("DELETE FROM rules WHERE id=?", (r["id"],))
    have = {r["expr"] for r in c.execute("SELECT expr FROM rules")}
    mx = c.execute("SELECT COALESCE(MAX(sort),0) FROM rules").fetchone()[0]
    for kind, expr, ru, uz in RULES:
        if expr not in have:
            mx += 1
            c.execute("INSERT INTO rules(kind, expr, message_ru, message_uz, sort, core) VALUES (?,?,?,?,?,1)", (kind, expr, ru, lat(uz), mx))
    c.execute("INSERT INTO settings(key, value) VALUES ('questionnaire_v4', ?)", (now(),))


def all_settings(c=None) -> dict:
    own = c is None
    c = c or connect()
    try:
        out = dict(SETTINGS)
        out.update({r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")})
        return out
    finally:
        if own:
            c.close()


def audit(c, action: str, entity: str = "", entity_id="", details: dict | None = None, actor: str = "") -> None:
    from . import auth

    u = auth.CURRENT.get()
    c.execute("INSERT INTO audit(staff_id, actor, action, entity, entity_id, details, ip, at) VALUES (?,?,?,?,?,?,?,?)",
              (u["id"] if u else None, actor or (u["name"] or u["login"] if u else "система"), action, entity, str(entity_id),
               json.dumps(details or {}, ensure_ascii=False), auth.CURRENT_IP.get(), now()))


@contextlib.contextmanager
def history_unlocked(c):
    """Deleting a report has to remove its immutable version history: the guard triggers are dropped and put back inside the same transaction (DDL is transactional in SQLite)."""
    sqls = [r["sql"] for r in c.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name IN ('versions_no_delete','versions_no_update')")]
    c.execute("DROP TRIGGER IF EXISTS versions_no_delete")
    c.execute("DROP TRIGGER IF EXISTS versions_no_update")
    try:
        yield
    finally:
        for q in sqls:
            c.execute(q)


def delete_reports(c, ids: list[int], reason: str = "") -> int:
    """Removes reports with values and versions; the audit log keeps a snapshot of each (who, where, which date, the figures)."""
    n = 0
    with history_unlocked(c):
        for rid in ids:
            r = c.execute("""SELECT rep.id, rep.report_date, rep.version, f.name_ru AS facility, d.name_ru AS district, rg.name_ru AS region FROM reports rep JOIN facilities f ON f.id=rep.facility_id
                             JOIN districts d ON d.id=f.district_id JOIN regions rg ON rg.id=d.region_id WHERE rep.id=?""", (rid,)).fetchone()
            if not r:
                continue
            vals = {v["code"]: v["value"] for v in c.execute("SELECT code, value FROM report_values WHERE report_id=?", (rid,))}
            audit(c, "report.delete", "report", rid, {"facility": r["facility"], "district": r["district"], "region": r["region"], "date": r["report_date"], "version": r["version"], "values": vals, "reason": reason})
            c.execute("DELETE FROM report_versions WHERE report_id=?", (rid,))
            c.execute("DELETE FROM report_values WHERE report_id=?", (rid,))
            c.execute("DELETE FROM reports WHERE id=?", (rid,))
            n += 1
    return n


def delete_facilities(c, ids: list[int], reason: str = "") -> dict:
    """Removes facilities with their reports and the links of responsible people (the people themselves stay in the bot)."""
    rep = [r["id"] for i in ids for r in c.execute("SELECT id FROM reports WHERE facility_id=?", (i,))]
    nrep = delete_reports(c, rep, reason or "удаление учреждения")
    for i in ids:
        f = c.execute("SELECT name_ru FROM facilities WHERE id=?", (i,)).fetchone()
        if not f:
            continue
        c.execute("DELETE FROM assignments WHERE facility_id=?", (i,))
        c.execute("DELETE FROM facility_contacts WHERE facility_id=?", (i,))
        c.execute("UPDATE access_requests SET facility_id=NULL WHERE facility_id=?", (i,))
        c.execute("DELETE FROM preapproved WHERE facility_id=?", (i,))
        c.execute("DELETE FROM ministry_messages WHERE facility_id=?", (i,))
        c.execute("DELETE FROM facilities WHERE id=?", (i,))
        audit(c, "facility.delete", "facility", i, {"name": f["name_ru"], "reports_removed": len(rep)})
    return {"reports": nrep, "facilities": len(ids)}
