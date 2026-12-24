"""The questionnaire about yesterday (version 8): the change itself, the rules, the days, the beds asked once, the chat, the Web App, the totals of two questionnaires side by side, the files."""
import io

import pytest
from conftest import FULL, make_facility, put_report
from test_bot import DOCS, NOTE_SKIP, SENT, assign, bot, cb, last, msg  # noqa: F401  (bot is a fixture)
from test_tgapp import call, person, web  # noqa: F401  (web is a fixture)

q8t = pytest.mark.q8
BEDS = dict(beds_total=200, beds_som=50, beds_surg=20, beds_icu=16, beds_icu_ch=6)
DAY = dict(visits=100, visits_flu=30, visits_som=40, beds_reserve=5, som_new=8, som_now=44, som_severe=4, som_extreme=1, surg_now=12, icu_now=3, icu_som=2, preg_new=1, preg_now=4, preg_severe=1, preg_extreme=0)
NEW = {**BEDS, **DAY}
SU = {"id": 1, "role": "super_admin", "regions": None}
BY = {"kind": "staff", "id": 1, "name": "admin"}


def put(fid, d, **v):
    from app import reports
    from app.db import tx
    with tx() as c:
        return reports.admin_save(c, fid, d, {**NEW, **v}, "тест", BY)


def check(**v):
    from app import rules
    from app.db import connect
    r = rules.validate(connect(), {**NEW, **v})
    return r["errors"], r["warnings"]


# ---------- the change of the questionnaire
def switch(db):
    with db.tx() as c:
        db.real_v8(c)


def test_the_change_keeps_the_old_reports_and_asks_today_again(env):
    from app import db, reports, stats
    a = make_facility()
    put_report(a, "2026-02-08")
    put_report(a, "2026-02-09")
    put_report(a, "2026-02-10")
    before = stats.kpis(db.connect(), SU, "2026-02-09", "2026-02-09")["totals"]
    switch(db)
    c = db.connect()
    act = [r["code"] for r in c.execute("SELECT code FROM indicators WHERE active=1 ORDER BY sort")]
    assert len(act) == 20 and act[:5] == ["beds_total", "beds_som", "beds_surg", "beds_icu", "beds_icu_ch"] and act[-1] == "preg_extreme"
    st = {r["report_date"]: (r["status"], r["return_reason"]) for r in c.execute("SELECT * FROM reports")}
    assert st["2026-02-08"][0] == st["2026-02-09"][0] == "sent" and st["2026-02-10"][0] == "returned" and "новым вопросам" in st["2026-02-10"][1] and "savollar" in st["2026-02-10"][1]
    assert c.execute("SELECT COUNT(*) FROM report_values WHERE code='beds_flu'").fetchone()[0] == 3                     # nothing is deleted
    after = stats.kpis(c, SU, "2026-02-09", "2026-02-09")["totals"]
    assert after["basis"] == "flu" and after["occupancy"] == before["occupancy"] == 50.0 and after["beds_free"] == before["beds_free"]      # the old days are counted as before
    s = db.all_settings(c)
    assert (s["deadline_time"], s["deadline_day_offset"], s["remind_times"]) == ("10:00", "1", "08:30,09:30")
    n = c.execute("SELECT COUNT(*) FROM rules").fetchone()[0]
    c.execute("UPDATE settings SET value='11:00' WHERE key='deadline_time'"); c.commit()
    switch(db)                                                                                                          # a second start of the program changes nothing
    assert db.all_settings(c)["deadline_time"] == "11:00" and c.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == n
    assert reports.due_day(db.all_settings(c)).isoformat() == "2026-02-09"


def test_a_question_added_on_the_site_stays_after_the_new_ones(env):
    from app import db
    with db.tx() as c:
        c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, agg, sort, core, active) VALUES ('oxygen','other','Кислород, баллонов','Kislorod','last',50,0,1)")
    switch(db)
    act = [r["code"] for r in db.connect().execute("SELECT code FROM indicators WHERE active=1 ORDER BY sort")]
    assert len(act) == 21 and act[-1] == "oxygen"


# ---------- the rules
@q8t
def test_every_rule_of_the_new_questionnaire(env):
    assert check() == ([], [])
    for bad in (dict(beds_som=190), dict(beds_icu_ch=17), dict(visits_flu=101), dict(visits_som=101), dict(beds_reserve=115), dict(som_severe=44), dict(icu_som=4), dict(preg_severe=5)):
        assert len(check(**bad)[0]) == 1, bad
    for odd in (dict(visits_flu=100), dict(visits_flu=0), dict(som_now=56), dict(surg_now=21), dict(icu_now=7), dict(som_new=47), dict(preg_new=5)):
        e, w = check(**odd)
        assert not e and len(w) == 1, (odd, e, w)


@q8t
def test_zero_answers_skip_what_cannot_be(env):
    from app import q8
    act = set(q8.CODES)
    z = lambda code, parent, **v: q8.is_zero(code, parent, v, act)
    assert z("som_severe", "som_now", som_now=0) and not z("som_severe", "som_now", som_now=3) and not z("som_severe", "som_now")
    assert z("som_now", "", beds_som=0, beds_reserve=0) and not z("som_now", "", beds_som=0, beds_reserve=4)                 # the reserve beds alone are beds too
    assert z("surg_now", "", beds_surg=0) and z("icu_now", "", beds_icu_ch=0) and not z("preg_now", "")
    from datetime import date
    assert q8.when("Сколько лежало вчера в 24:00?", "2026-02-07", "ru", date(2026, 2, 10)) == "Сколько лежало 07.02 в 24:00?"
    assert q8.when("Сколько лежало вчера в 24:00?", "2026-02-09", "ru", date(2026, 2, 10)) == "Сколько лежало вчера в 24:00?"


# ---------- the Web App
@q8t
def test_the_web_app_asks_about_yesterday_and_remembers_the_beds(web, monkeypatch):
    f = make_facility()
    person(1, f)
    s = call(web, "start", 1).json()
    assert s["dates"][0] == s["yesterday"] == "2026-02-09" and s["today"] not in s["dates"] and s["passport"] == list(BEDS)
    q = {x["code"]: x for x in s["questions"]}
    assert q["som_new"]["flow"] and not q["som_now"]["flow"] and q["som_now"]["zero"] == ["beds_som", "beds_reserve"] and q["som_severe"]["zero"] == ["som_now"] and q["visits"]["zero"] == []
    assert "✅" in q["som_new"]["hint"] and "❌" in q["som_new"]["hint"]
    assert not call(web, "form", 1, facility_id=f, date="2026-02-09").json()["beds_date"]
    assert call(web, "submit", 1, facility_id=f, date="2026-02-10", values=NEW).status_code == 422                       # today is not over yet
    r = call(web, "submit", 1, facility_id=f, date="2026-02-09", values=NEW)
    assert r.status_code == 200, r.text
    monkeypatch.setenv("FLU_TODAY", "2026-02-11")
    form = call(web, "form", 1, facility_id=f, date="2026-02-10").json()
    assert form["beds"] == BEDS and form["beds_date"] == "2026-02-09" and not form["beds_check"] and form["prev"]["som_now"] == 44
    monkeypatch.setenv("FLU_TODAY", "2026-03-02")
    assert call(web, "form", 1, facility_id=f, date="2026-03-01").json()["beds_check"]                                    # once a month the beds are looked at again


@q8t
def test_the_deadline_is_ten_in_the_morning_of_the_next_day(env, monkeypatch):
    from app import db, reports
    f, late = make_facility(), {}
    for hh, d in (("09:59", "2026-02-09"), ("10:01", "2026-02-08")):
        monkeypatch.setenv("FLU_NOW", hh)
        monkeypatch.setenv("FLU_TODAY", "2026-02-10" if hh == "09:59" else "2026-02-09")
        with db.tx() as c:
            late[hh] = reports.submit_new_by_admin(c, f, d, NEW, BY, "тест")["late"]
    assert late == {"09:59": False, "10:01": True}


# ---------- the chat
def answers(bot, uid, values):
    for v in values:
        msg(bot, uid, str(v))


@q8t
def test_the_chat_asks_the_beds_once_and_skips_the_impossible(bot, monkeypatch):
    from app import db
    f = make_facility()
    assign(700100, f)
    cb(bot, 700100, "send")
    cb(bot, 700100, f"sd:{f}:2026-02-09")
    assert "beds" not in last(700100) and "/ 20" in last(700100) + "/ 20"
    answers(bot, 700100, [200, 50, 0, 16, 6])                                                                             # no surgery for children
    assert "вчера" in last(700100)
    answers(bot, 700100, [100, 30, 40, 5, 8, 44, 4, 1])
    assert "хирург" not in last(700100).lower().split("❌")[0] and "реанимац" in last(700100).lower()                       # the question about the surgery is skipped
    answers(bot, 700100, [3, 2, 0, 0])                                                                                    # nobody pregnant is in: the two questions «of them» are skipped
    msg(bot, 700100, NOTE_SKIP)
    cb(bot, 700100, "ok")
    c = db.connect()
    r = c.execute("SELECT id FROM reports WHERE facility_id=? AND report_date='2026-02-09' AND status='sent'", (f,)).fetchone()
    assert r, last(700100)
    v = {x["code"]: x["value"] for x in c.execute("SELECT * FROM report_values WHERE report_id=?", (r["id"],))}
    assert len(v) == 20 and v["surg_now"] == v["preg_severe"] == v["preg_extreme"] == 0 and v["som_now"] == 44
    monkeypatch.setenv("FLU_TODAY", "2026-02-11")
    SENT.clear()
    cb(bot, 700100, "send")
    cb(bot, 700100, f"sd:{f}:2026-02-10")
    texts = [t for ch, t, m in SENT if ch == "700100"]
    assert any("Койки взяты из отчёта" in t and "200" in t for t in texts) and "обратилось" in texts[-1].lower() or "обращ" in texts[-1].lower()


# ---------- the totals
@q8t
def test_the_totals_of_a_region_are_sums_first_and_percentages_after(env):
    from app import db, stats
    a, b = make_facility(), make_facility(fac="Больница 2")
    put(a, "2026-02-08")
    put(a, "2026-02-09", som_now=40, som_new=6, icu_som=3)
    put(b, "2026-02-09", beds_som=10, beds_reserve=0, som_now=10, som_severe=0, som_extreme=0, beds_icu_ch=4, icu_now=4, icu_som=0)
    c = db.connect()
    t = stats.kpis(c, SU, "2026-02-09", "2026-02-09")["totals"]
    assert t["basis"] == "ch" and (t["load_now"], t["load_beds"], t["occupancy"]) == (50, 65, 76.9) and t["icu_load"] == 70.0 and t["som_total"] == 53 and t["som_heavy"] == 8
    t2 = stats.kpis(c, SU, "2026-02-08", "2026-02-09")["totals"]
    assert t2["visits"] == 300 and t2["load_now"] == 50                                                                   # the visits of the days add up, the patients do not
    row = stats.hosp_disch(c, SU, "2026-02-08", "2026-02-09")["rows"][-1]
    assert (row["adm"], row["left"], row["balance"], row["n_like"]) == (6, 9, -3, 1)                                      # 46 were in, 6 came, 43 are in: 9 left; hospital 2 has no day before
    beds = stats.bed_balance(c, SU, "2026-02-09", "2026-02-09")
    x = [r for r in beds["rows"] if r["id"] == 1][0]
    assert beds["basis"] == "ch" and (x["occupied"], x["beds_flu"], x["icu_now"], x["icu_beds"]) == (50, 65, 7, 10)


def test_two_questionnaires_are_never_one_load(env):
    from app import db, forecast, stats
    a = make_facility()
    for d in range(1, 9):
        put_report(a, f"2026-02-0{d}")
    switch(db)
    put(a, "2026-02-09")
    c = db.connect()
    dyn = stats.dynamics(c, SU, "2026-02-07", "2026-02-09", ["occupancy", "visits"], [])
    s = {x["metric"]: x["points"] for x in dyn["series"]}
    assert s["occupancy"][:2] == [None, None] and s["occupancy"][2] == 80.0 and s["visits"] == [50, 50, 100]             # the visits go on, the load starts anew
    f = forecast.overview(c, SU, "2026-02-10")
    assert f["metrics"]["visits"]["ok"] and not (f["beds"] or {}).get("days")
    rows = stats.hosp_disch(c, SU, "2026-02-08", "2026-02-09")["rows"]
    assert rows[-1]["basis"] == "ch" and rows[0]["basis"] == "flu" and rows[-1]["balance"] is None


def test_the_table_of_the_regions_tells_the_two_questionnaires_apart(env):
    from app import db, stats
    a, b = make_facility(), make_facility(fac="Больница 2")
    put_report(b, "2026-02-09")
    switch(db)
    put(a, "2026-02-09")
    x = [r for r in stats.regions_table(db.connect(), SU, "2026-02-09", "2026-02-09")["rows"] if r["reported"]][0]
    v = x["values"]
    assert (x["reported"], x["reported_new"]) == (2, 1)
    assert v["som_load"] == round(100 * v["som_now"] / v["som_beds"], 1) and v["kids_now"] == v["som_now"] + v["surg_now"] and v["kids_beds"] == v["beds_som"] + v["beds_surg"]
    assert v["beds_occupied"] and v["load_now"] == v["som_now"]                                                          # the patients of the old questionnaire are still there, for its own table


@q8t
def test_alerts_speak_about_the_children(env):
    from app import db, forecast
    a = make_facility()
    put(a, "2026-02-09", som_now=54, som_extreme=2)
    c = db.connect()
    al = forecast.alerts(c, SU, "2026-02-10")
    text = " ".join(x["text"] for x in al)
    assert "соматических" in text and "вне реанимации" in text and "гриппом и ОРВИ коек" not in text


# ---------- the site and the files
@q8t
def test_the_site_opens_on_yesterday(client):
    f = make_facility()
    put(f, "2026-02-09")
    me = client.get("/api/me").json()
    assert (me["today"], me["day"], me["basis"]) == ("2026-02-10", "2026-02-09", "ch")
    d = client.get("/api/dashboard").json()
    assert d["used_date"] == "2026-02-09" and d["kpis"]["totals"]["occupancy"] == 80.0
    assert client.get("/api/control?date=2026-02-09").json()["counts"]["sent"] == 1
    for u in ("/api/forecast", "/api/forecast/decades", "/api/alerts", "/api/beds?d1=2026-02-09&d2=2026-02-09", "/api/regions-table?d1=2026-02-09&d2=2026-02-09&level=region", "/api/hosp-disch?d1=2026-02-01&d2=2026-02-09"):
        assert client.get(u).status_code == 200, u


def sheet_text(data):
    from openpyxl import load_workbook
    return "\n".join(str(v) for ws in load_workbook(io.BytesIO(data)).worksheets for r in ws.iter_rows(values_only=True) for v in r if v is not None)


def test_the_files_of_the_old_the_new_and_the_mixed_period(client):
    from app import db
    f = make_facility()
    for d in ("2026-02-07", "2026-02-08"):
        put_report(f, d)
    switch(db)
    put(f, "2026-02-09")
    x = lambda a, b: client.get(f"/api/export?fmt=xlsx&d1={a}&d2={b}")
    old, new, mix, uz = x("2026-02-07", "2026-02-08"), x("2026-02-09", "2026-02-09"), x("2026-02-07", "2026-02-09"), None
    client.cookies.set("lang", "uz")
    uz = x("2026-02-09", "2026-02-09")
    client.cookies.set("lang", "ru")
    assert [r.status_code for r in (old, new, mix, uz)] == [200] * 4, old.text[:200]
    assert client.get("/api/export?fmt=csv&d1=2026-02-07&d2=2026-02-09").status_code == 200
    o, n = sheet_text(old.content), sheet_text(new.content)
    assert "соматик" not in o.lower() and "Загрузка соматических коек, %" in n and "Загрузка детской реанимации, %" in n
    assert "Somatik o‘rinlar bandligi, %" in sheet_text(uz.content) and "Загрузка" not in sheet_text(uz.content)
    p = client.get("/api/export?fmt=pdf&d1=2026-02-09&d2=2026-02-09")
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    assert client.get("/api/forecast/decades.xlsx").status_code == 200


@q8t
def test_the_word_report_is_about_the_children(client):
    from docx import Document
    for k in range(3):
        f = make_facility(region=k + 1, fac=f"Больница {k}")
        for d in range(1, 10):
            put(f, f"2026-02-0{d}", visits=100 + d * 5, som_now=40 + d, som_extreme=k)
    r = client.get("/api/report.docx?d1=2026-01-11&d2=2026-02-09")
    assert r.status_code == 200, r.text[:300]
    text = "\n".join(p.text for p in Document(io.BytesIO(r.content)).paragraphs)
    assert "соматик" in text and "реанимация" in text and "Биринчидан" in text and "None" not in text


@q8t
def test_the_demo_data_are_within_the_rules(env):
    from app import cli, db
    assert cli.demo() == 0
    assert db.connect().execute("SELECT COUNT(DISTINCT facility_id) FROM reports").fetchone()[0] == 42
