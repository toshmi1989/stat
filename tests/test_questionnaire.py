import pytest
from conftest import make_facility, put_report


def codes(client):
    return [i["code"] for i in client.get("/api/indicators").json()["items"] if i["active"]]


def test_questions_are_added_edited_ordered_and_removed_from_the_site(client):
    r = client.post("/api/indicators", json={"name_ru": "Обращения детей", "name_uz": "Bolalar murojaatlari", "hint_ru": "до 14 лет", "hint_uz": "14 yoshgacha", "agg": "sum", "required": False})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    assert code.startswith("q_") and code.isascii()                                                    # the code is made from the name
    again = client.post("/api/indicators", json={"name_ru": "Обращения детей", "agg": "sum"}).json()["code"]
    assert again != code and again.startswith(code)                                                    # and it is unique
    item = next(i for i in client.get("/api/indicators").json()["items"] if i["code"] == code)
    assert item["required"] == 0 and item["hint_uz"] == "14 yoshgacha" and item["core"] == 0 and item["grp"] == "extra"
    assert client.patch(f"/api/indicators/{code}", json={"name_ru": "Обращения детей до 14", "hint_uz": "14 yoshgacha, jami", "required": True}).status_code == 200
    item = next(i for i in client.get("/api/indicators").json()["items"] if i["code"] == code)
    assert item["name_ru"] == "Обращения детей до 14" and item["required"] == 1
    # the order: the given codes go first, in that order
    before = codes(client)
    assert client.post("/api/indicators/reorder", json={"codes": [code, "visits"]}).status_code == 200
    after = codes(client)
    assert after[:2] == [code, "visits"] and set(after) == set(before)
    assert client.post("/api/indicators/reorder", json={"codes": ["no_such_code"]}).status_code == 400
    assert client.post("/api/indicators/reorder", json={"codes": [code, code]}).status_code == 400
    # removing: a question added later and never answered is deleted, a core one only switched off
    assert client.delete(f"/api/indicators/{again}").status_code == 200 and client.delete(f"/api/indicators/{again}").status_code == 404
    assert client.delete("/api/indicators/visits").status_code == 409
    assert client.patch("/api/indicators/visits", json={"active": False}).status_code == 200 and "visits" not in codes(client)
    # a question with a figure in a report or in a rule is not deleted
    f = make_facility(1)
    put_report(f, "2026-02-10", **{code: 3})
    assert client.delete(f"/api/indicators/{code}").status_code == 409
    other = client.post("/api/indicators", json={"name_ru": "Для правила", "agg": "last"}).json()["code"]
    assert client.post("/api/rules", json={"expr": f"{other} <= beds_total", "kind": "error", "message_ru": "m"}).status_code == 200
    assert client.delete(f"/api/indicators/{other}").status_code == 200                                # the rule written for it (its limit) goes with it
    assert not [r for r in client.get("/api/indicators").json()["rules"] if other in r["expr"]]


def test_an_optional_question_may_stay_empty_and_a_required_one_may_not(client):
    from app import rules
    from app.db import connect
    code = client.post("/api/indicators", json={"name_ru": "Необязательный", "agg": "sum", "required": False}).json()["code"]
    must = client.post("/api/indicators", json={"name_ru": "Обязательный", "agg": "sum"}).json()["code"]
    c = connect()
    from conftest import FULL as full
    res = rules.validate(c, full | {must: 1}, "ru", None, None)
    assert res["errors"] == []                                                                         # the optional one is absent, and that is fine
    res = rules.validate(c, full, "ru", None, None)
    assert res["errors"] and must in res["fields"] and code not in res["fields"]                       # the required one is absent: an error


def test_the_dashboard_and_the_lists_still_work_when_core_questions_are_switched_off(client):
    f = make_facility(1)
    put_report(f, "2026-02-10")
    for code in ("visits_inp_pregnant", "visits_inp_children", "extreme_pregnant", "extreme_children"):
        assert client.patch(f"/api/indicators/{code}", json={"active": False}).status_code == 200
    for path in ("/api/dashboard", "/api/regions-table?level=region", "/api/forecast", "/api/alerts", "/api/reports?size=5", "/api/control", "/api/export?fmt=xlsx&kind=custom&d1=2026-02-01&d2=2026-02-10", "/api/export?fmt=csv&kind=custom&d1=2026-02-01&d2=2026-02-10"):
        assert client.get(path).status_code == 200, path


def test_the_note_and_the_hints_are_switches_in_the_settings(client):
    s = client.get("/api/settings").json()["settings"]
    assert s["note_enabled"] == "1" and s["q_hints"] == "0"
    assert client.put("/api/settings", json={"note_enabled": "0", "q_hints": "true"}).status_code == 200
    s = client.get("/api/settings").json()["settings"]
    assert s["note_enabled"] == "0" and s["q_hints"] == "1"


def test_the_preview_shows_what_the_bot_sends(client):
    from app.db import connect
    r = client.get("/api/questionnaire/preview?lang=uz").json()
    assert r["lang"] == "uz" and len(r["items"]) == 23 and r["items"][0]["code"] == "beds_total" and "1-savol / 23" in r["items"][0]["text"] and r["items"][-1]["code"] == "__note"
    assert "Jami o‘rinlar" in r["items"][0]["text"] and "Hozir" not in r["items"][0]["text"]
    sev = next(x for x in r["items"] if x["code"] == "beds_vacant")["text"]
    assert "Ko‘pi bilan" in sev and "(3-savol)" in sev and "…" in sev                              # a limit that comes from a rule: «not more than the answer to question N»
    client.put("/api/settings", json={"q_hints": "1", "note_enabled": "0"})
    r = client.get("/api/questionnaire/preview?lang=ru").json()
    assert len(r["items"]) == 22 and r["items"][-1]["code"] != "__note" and "Сколько всего коек в учреждении" in r["items"][0]["text"] and "Вопрос 1 из 22" in r["items"][0]["text"]
    assert client.get("/api/questionnaire/preview").status_code == 200


def test_short_names_of_the_questions_head_the_columns(client):
    from app.db import connect
    items = {i["code"]: i for i in client.get("/api/indicators").json()["items"]}
    assert items["visits_flu"]["short_uz"] == "Murojaat: gripp va ORVI" and items["severe_pregnant"]["short_ru"] == "Тяжёлые: беременные"
    assert all(i["short_ru"] for c, i in items.items() if i["core"])                       # every question of the Ministry has a short name
    meta = {i["code"]: i for i in client.get("/api/meta").json()["indicators"]}
    assert meta["disch"]["short_ru"] == "Выписки" and meta["visits_flu_inp"]["parent_code"] == "visits_flu"   # the table is drawn from this
    assert client.patch("/api/indicators/disch", json={"short_ru": "Вып.", "short_uz": "Chiq."}).status_code == 200
    r = client.post("/api/indicators", json={"name_ru": "Новый вопрос", "short_ru": "Новый", "agg": "sum"}).json()
    row = connect().execute("SELECT short_ru, short_uz FROM indicators WHERE code=?", (r["code"],)).fetchone()
    assert row["short_ru"] == "Новый" and row["short_uz"] == ""
    assert connect().execute("SELECT short_ru FROM indicators WHERE code='disch'").fetchone()["short_ru"] == "Вып."
    from app.db import init_db, connect as cn, tx
    with tx() as c:
        c.execute("DELETE FROM settings WHERE key='questionnaire_short_v1'")
    init_db()
    assert cn().execute("SELECT short_ru FROM indicators WHERE code='disch'").fetchone()["short_ru"] == "Вып."      # a name written on the site is not overwritten


def _book(client, q="d1=2026-02-09&d2=2026-02-09&lang=ru"):
    import io, openpyxl
    r = client.get(f"/api/export?fmt=xlsx&{q}")
    assert r.status_code == 200
    return openpyxl.load_workbook(io.BytesIO(r.content))


def _heads(ws):
    row = next(r for r in ws.iter_rows() if r[0].value == "№")
    return [c.value for c in row if c.value]


def test_excel_follows_the_questionnaire(client):
    from conftest import make_facility, put_report
    f = make_facility(1, "Район А", "Больница 1")
    put_report(f, "2026-02-09", visits_flu=7, visits_flu_amb=4, visits_flu_inp=3)
    wb = _book(client)
    detail = _heads(wb["Детальная информация"])
    assert detail[:8] == ["№", "Регион", "Район", "Учреждение", "Коек всего", "Реанимационные", "Для гриппа и ОРВИ", "Коек для детей"] and "Обращения: грипп и ОРВИ" in detail and "Госпитализированы" in detail
    assert "В стационаре" in detail and "Занятость, %" in detail                                       # the occupied beds have data in this period: their block is shown
    q = [[c.value for c in r] for r in wb["Вопросы"].iter_rows()]
    assert any(r[1] == "Обращения: грипп и ОРВИ" and r[2].startswith("Из них обращений с гриппом") and r[3] == 5 for r in q if len(r) > 3 and isinstance(r[3], int))   # the number of the question it adds to
    # the questionnaire is edited on the site: a question switched off disappears from the files, a new one appears with its short name
    client.patch("/api/indicators/severe", json={"active": False})
    client.post("/api/indicators", json={"name_ru": "Новый показатель", "short_ru": "Новый", "agg": "sum"})
    detail = _heads(_book(client)["Детальная информация"])
    assert "Тяжёлые" not in detail and "Новый" in detail
    # the occupied beds are not asked any more and the period has no such data: no empty columns and no failure
    from app.db import tx
    with tx() as c:
        c.execute("DELETE FROM report_values WHERE code='beds_occupied'")
    wb = _book(client)
    detail = _heads(wb["Детальная информация"])
    assert client.get("/api/export?fmt=csv&d1=2026-02-09&d2=2026-02-09&lang=ru").status_code == 200 and client.get("/api/export?fmt=pdf&d1=2026-02-09&d2=2026-02-09&lang=ru").content[:4] == b"%PDF"
    assert "None" not in [c.value for ws in wb for row in ws.iter_rows() for c in row]


def test_no_bed_forecast_without_occupied_beds(client):
    from conftest import make_facility, put_report
    from app.db import tx
    f = make_facility(1, "Район А", "Больница 1")
    for d in ("2026-02-05", "2026-02-06", "2026-02-07", "2026-02-08", "2026-02-09"):
        put_report(f, d)
    with tx() as c:
        c.execute("DELETE FROM report_values WHERE code='beds_occupied'")
    r = client.get("/api/forecast?ref=2026-02-09").json()
    assert r["beds"] is None and "visits_flu" in r["metrics"] and "visits_flu_inp" in r["metrics"]
    assert client.get("/api/alerts").status_code == 200


def test_the_sheet_for_the_heads_shows_who_sent_the_reports(client):
    from conftest import make_facility, put_report
    a, b = make_facility(1, "Район А", "Больница 1"), make_facility(1, "Район А", "Больница 2")
    make_facility(2, "Район Б", "Больница 3")
    put_report(a, "2026-02-09"); put_report(a, "2026-02-10"); put_report(b, "2026-02-10")
    wb = _book(client, "d1=2026-02-09&d2=2026-02-10&lang=ru")
    assert wb.sheetnames[0] == "Сводка для руководства" and "Основные показатели" not in [c.value for ws in wb for row in ws.iter_rows() for c in row]
    ws = wb.worksheets[0]
    assert len(ws._charts) == 3                                                                       # the share by region, sent / not sent, the days
    rows = [[c.value for c in r] for r in ws.iter_rows()]
    reg = next(r for r in rows if r[1] == "Республика Каракалпакстан")
    assert reg[2:5] == [2, 2, 0] and reg[5] == 100.0                                                   # facilities, sent, not sent, share
    other = next(r for r in rows if r[1] and "Больница 3" in str(r))                                   # the facility that sent nothing is in the list
    assert other and any(r[4] == "Больница 3" for r in rows if len(r) > 4)
    one = _book(client, "d1=2026-02-10&d2=2026-02-10&lang=ru").worksheets[0]
    assert len(one._charts) == 3                                                                      # one day: the ring instead of the course by days


def _drop_occupied(fid, *dates):
    from app.db import tx
    with tx() as c:
        c.execute("DELETE FROM report_values WHERE code='beds_occupied' AND report_id IN (SELECT id FROM reports WHERE facility_id=? AND report_date IN (%s))" % ",".join("?" * len(dates)), (fid, *dates))


def _agg(group="all", d1="2026-02-10", d2="2026-02-10"):
    from app import stats
    from app.db import connect
    return stats.aggregate(connect(), {"id": 1, "role": "super_admin", "regions": None}, d1, d2, group)


def test_children_beds_question_is_added_after_the_flu_beds_on_an_existing_database(client):
    """A database that already had the questionnaire of the Ministry (without the question) gets «of them for children» right after the beds for flu, once."""
    from app.db import connect, init_db, tx
    with tx() as c:                                                                                   # as the production database was before: no such question, no rule, no marker
        c.execute("DELETE FROM indicators WHERE code='beds_children'")
        c.execute("DELETE FROM rules WHERE expr LIKE 'beds_children%'")
        c.execute("DELETE FROM settings WHERE key='questionnaire_v5'")
        c.execute("UPDATE indicators SET sort=sort-1 WHERE sort>3 AND sort<900")
        c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, agg, sort, required) VALUES ('mine','extra','Мой вопрос','',  'sum', 99, 0)")   # a question added on the site
    init_db(); init_db()                                                                              # once: the second start changes nothing
    rows = [r["code"] for r in connect().execute("SELECT code FROM indicators WHERE active=1 ORDER BY sort")]
    assert rows[:5] == ["beds_total", "beds_icu", "beds_flu", "beds_children", "visits"] and rows[-1] == "mine"
    ch = connect().execute("SELECT * FROM indicators WHERE code='beds_children'").fetchone()
    assert ch["parent_code"] == "beds_flu" and ch["name_uz"] == "Shundan nechtasi bolalar uchun" and ch["required"] == 1 and ch["short_uz"]
    assert connect().execute("SELECT COUNT(*) FROM rules WHERE expr='beds_children <= beds_flu'").fetchone()[0] == 1
    assert len({r["sort"] for r in connect().execute("SELECT sort FROM indicators WHERE sort<900")}) == len(rows)           # no two questions share a place


def test_the_questionnaire_of_22_questions_replaces_the_old_one_and_keeps_the_old_figures(client):
    from app.db import connect, init_db, tx
    from conftest import make_facility, put_report
    c = connect()
    codes = [r["code"] for r in c.execute("SELECT code FROM indicators WHERE active=1 ORDER BY sort")]
    assert codes == ["beds_total", "beds_icu", "beds_flu", "beds_children", "visits", "visits_flu", "visits_flu_amb", "visits_flu_inp", "visits_inp_pregnant", "visits_inp_children",
                     "beds_occupied", "extreme", "extreme_pregnant", "extreme_children", "severe", "severe_pregnant", "severe_children", "moderate", "moderate_pregnant", "moderate_children", "disch", "beds_vacant"]
    assert {r["code"] for r in c.execute("SELECT code FROM indicators WHERE active=0 AND core=1")} == {"hosp", "hosp_flu", "occ_pregnant", "occ_children"}     # asked no more, their figures stay
    assert all(r["required"] for r in c.execute("SELECT required FROM indicators WHERE active=1"))
    assert c.execute("SELECT parent_code FROM indicators WHERE code='visits_inp_children'").fetchone()[0] == "visits_flu_inp" and c.execute("SELECT parent_code FROM indicators WHERE code='moderate_children'").fetchone()[0] == "moderate"
    assert not [r for r in c.execute("SELECT expr FROM rules") if r["expr"].startswith("beds_occupied <=")]                      # the patients in hospital are not limited by the beds
    f = make_facility(1, "Район А", "Больница 1")
    put_report(f, "2026-02-10", beds_flu=40, beds_occupied=95, moderate=89, beds_vacant=0)                              # a real figure above the beds is accepted
    from app import stats
    t = stats.aggregate(connect(), {"id": 1, "role": "super_admin", "regions": None}, "2026-02-10", "2026-02-10", "all")["all"]
    assert t["beds_occupied"] == 95 and t["occupancy"] == 237.5 and t["beds_free"] == 0                                  # the occupancy may be above 100%
    with tx() as c:                                                                                                     # the production database before the migration: the old questions are active, the marker is absent
        c.execute("DELETE FROM settings WHERE key='questionnaire_v7'")
        c.execute("UPDATE indicators SET active=1 WHERE code IN ('hosp','hosp_flu','occ_pregnant','occ_children')")
        c.execute("INSERT INTO indicators(code, grp, name_ru, name_uz, agg, sort, required) VALUES ('mine','extra','Мой вопрос','','sum', 99, 0)")
    init_db(); init_db()                                                                                                # once: the second start changes nothing
    c = connect()
    assert [r["code"] for r in c.execute("SELECT code FROM indicators WHERE active=1 ORDER BY sort")][:2] == ["beds_total", "beds_icu"] and not c.execute("SELECT active FROM indicators WHERE code='hosp'").fetchone()[0]
    assert c.execute("SELECT COUNT(*) FROM rules WHERE expr='visits_flu_amb + visits_flu_inp == visits_flu'").fetchone()[0] == 1 and c.execute("SELECT COUNT(*) FROM indicators WHERE code='mine' AND active=1").fetchone()[0] == 1


def test_return_old_form_returns_only_the_reports_sent_before_the_update(client):
    from app import cli
    from app.db import tx
    old, new = make_facility(1, fac="Старая"), make_facility(1, fac="Новая")
    put_report(old, "2026-02-10")
    put_report(new, "2026-02-10")
    with tx() as c:
        c.execute("UPDATE reports SET submitted_at='2026-02-10 07:00:00' WHERE facility_id=?", (old,))
        c.execute("UPDATE reports SET submitted_at='2026-02-10 10:00:00' WHERE facility_id=?", (new,))
        c.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('questionnaire_v7', '2026-02-10 09:00:00')")

    def status(f):
        with tx() as c:
            return c.execute("SELECT status, return_reason FROM reports WHERE facility_id=?", (f,)).fetchone()
    assert cli.return_old_form("2026-02-10") == 0                                  # the dry run changes nothing
    assert status(old)["status"] == "sent"
    assert cli.return_old_form("2026-02-10", apply=True) == 0
    assert status(old)["status"] == "returned" and "заново" in status(old)["return_reason"]
    assert status(new)["status"] == "sent"                                          # sent after the update: stays
    assert cli.return_old_form("2026-02-10", apply=True) == 0                       # a second run finds nothing more


def test_return_old_form_conflicts_only(client):
    from app import cli
    from app.db import tx
    bad, ok = make_facility(1, fac="Противоречие"), make_facility(1, fac="Без противоречия")
    put_report(bad, "2026-02-11")
    put_report(ok, "2026-02-11")
    with tx() as c:
        c.execute("UPDATE reports SET submitted_at='2026-02-11 07:00:00'")
        c.execute("UPDATE report_values SET value=999 WHERE code='severe' AND report_id=(SELECT id FROM reports WHERE facility_id=?)", (bad,))
        c.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('questionnaire_v7', '2026-02-11 09:00:00')")
    assert cli.return_old_form("2026-02-11", apply=True, conflicts_only=True) == 0
    with tx() as c:
        st = {r["facility_id"]: r["status"] for r in c.execute("SELECT facility_id, status FROM reports")}
    assert st[bad] == "returned" and st[ok] == "sent"


def test_decades_facts_and_the_forecast_of_the_next_ones(client):
    """Visits and hospitalised by the decades of the months; the decade that is going is facts + forecast of its rest; the next ones follow the trend; the beds stay as they are."""
    from datetime import date, timedelta
    from app import forecast
    from app.db import connect, today
    f = make_facility(1)
    ref = today()
    d = ref - timedelta(days=75)
    k = 0
    while d < ref:                                                                  # 75 days of growing visits, one facility that reports every day
        put_report(f, d.isoformat(), visits_flu=10 + k, visits=100 + k, visits_flu_amb=5, visits_flu_inp=5 + k, beds_occupied=20 + k // 5, beds_flu=60, beds_total=120, beds_vacant=10)
        d, k = d + timedelta(days=1), k + 1
    c = connect()
    SU = {"id": 1, "role": "super_admin", "regions": None}
    r = forecast.decades(c, SU, ref.isoformat())
    assert r["ok"] and r["rows"] and "first" not in r
    done, fc = [x for x in r["rows"] if not x["forecast"]], [x for x in r["rows"] if x["forecast"]]
    assert len(fc) == forecast.DEC_HORIZON and all(not x["complete"] for x in fc)
    assert [x["start"] for x in r["rows"]] == sorted(x["start"] for x in r["rows"])             # one row per decade, in order, no decade twice
    assert len({x["start"] for x in r["rows"]}) == len(r["rows"])
    full = next(x for x in done if x["complete"] and x["days"] == 10)
    day0 = ref - timedelta(days=75)
    want = sum(10 + (date.fromisoformat(full["start"]) + timedelta(days=i) - day0).days for i in range(10))
    assert full["visits_flu"] == want and full["coverage"] == 100.0                                      # a full decade: the sum of its ten days, all of them reported
    assert fc[0]["partial"] or fc[0]["days"] == 0
    if fc[0]["partial"]:
        assert fc[0]["visits_flu"] >= fc[0]["days"] * 10 and fc[0]["visits_flu_low"] <= fc[0]["visits_flu"] <= fc[0]["visits_flu_high"]
    assert fc[-1]["visits_flu"] >= fc[1]["visits_flu"] > done[-1]["visits_flu"] * 0.5               # the visits grow: the forecast goes on growing
    assert all(x["visits_flu_low"] <= x["visits_flu"] <= x["visits_flu_high"] for x in fc)
    assert all(0 <= x["occupancy"] <= 150 for x in fc if x["occupancy"] is not None)
    assert {x["beds_flu"] for x in fc} == {60}                                                         # the beds are not guessed
    assert r["fits"]["visits_flu"]["ok"] and r["reliability"] in ("medium", "high")
    assert forecast.decades(connect(), SU, ref.isoformat(), region_id=2)["rows"] == []                  # a region with no reports: an empty answer, no error


def test_decades_api_and_the_excel_sheet(client):
    import io
    import openpyxl
    from datetime import timedelta
    from app.db import today
    f = make_facility(1)
    ref = today()
    d, k = ref - timedelta(days=60), 0
    while d < ref:
        put_report(f, d.isoformat(), visits_flu=10 + k, visits=100 + k, visits_flu_amb=5, visits_flu_inp=5 + k, beds_occupied=20 + k // 5, beds_flu=60, beds_total=120, beds_vacant=10)
        d, k = d + timedelta(days=1), k + 1
    r = client.get("/api/forecast/decades").json()
    assert r["ok"] and any(x["forecast"] for x in r["rows"]) and "fits" in r and "first" not in r
    assert client.get("/api/forecast/decades?region_id=2").json()["rows"] == []                          # a region with no reports
    x = client.get("/api/forecast/decades.xlsx")
    assert x.status_code == 200 and "prognoz_" in x.headers["content-disposition"]
    ws = openpyxl.load_workbook(io.BytesIO(x.content))["Прогноз"]
    cells = [c for row in ws.iter_rows(values_only=True) for c in row if c is not None]
    assert "Прогноз" in cells and "Факт" in cells and "Прогноз по декадам месяцев: факт и прогноз" in cells and len(ws._charts) == 3
    assert not any("1-я декада" in str(c) for c in cells)                                               # no first-decade framing any more
    full = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/export?fmt=xlsx&d1={(ref - timedelta(days=5)).isoformat()}&d2={ref.isoformat()}").content))
    assert "Прогноз" in full.sheetnames                                                                  # the sheet is in the general export too


def test_decades_without_enough_history_say_not_enough_data(client):
    import io
    import openpyxl
    from datetime import timedelta
    from app import forecast
    from app.db import connect, today
    f = make_facility(1)
    d = today() - timedelta(days=4)
    while d < today():
        put_report(f, d.isoformat())
        d += timedelta(days=1)
    r = forecast.decades(connect(), {"id": 1, "role": "super_admin", "regions": None}, today().isoformat())
    assert r["rows"] and not r["ok"] and not any(x["forecast"] for x in r["rows"])                     # facts only: no rows of the forecast with empty figures
    assert all(not v["ok"] for v in r["fits"].values())
    x = client.get("/api/forecast/decades.xlsx")
    ws = openpyxl.load_workbook(io.BytesIO(x.content))["Прогноз"]
    cells = [c for row in ws.iter_rows(values_only=True) for c in row if c is not None]
    assert "Не хватает данных для прогноза" in cells and len(ws._charts) == 0


def test_flu_balance_is_counted_like_for_like(client):
    """left = patients yesterday + admitted today - patients today, over the facilities that told the patients on both days; a facility that came only today does not make a «growth»."""
    from app import stats
    from app.db import connect
    a, b, late = make_facility(1, fac="А"), make_facility(1, fac="Б"), make_facility(1, fac="Поздний")
    base = dict(visits=100, visits_flu_amb=5, beds_flu=60, beds_total=120, beds_vacant=10, extreme=0, severe=0, moderate=0, severe_children=0, moderate_children=0, moderate_pregnant=0, visits_inp_pregnant=0, visits_inp_children=0)
    rep = lambda f, d, inp, occ: put_report(f, d, visits_flu=inp + 5, visits_flu_inp=inp, beds_occupied=occ, **base)
    rep(a, "2026-03-01", 2, 10)
    rep(b, "2026-03-01", 2, 20)
    rep(a, "2026-03-02", 5, 12)      # 10 + 5 - 12 = 3 left
    rep(b, "2026-03-02", 4, 18)      # 20 + 4 - 18 = 6 left
    rep(late, "2026-03-02", 7, 30)   # nothing the day before: not in the balance
    rows = {r["date"]: r for r in stats.hosp_disch(connect(), {"id": 1, "role": "super_admin", "regions": None}, "2026-03-01", "2026-03-02")["rows"]}
    d2 = rows["2026-03-02"]
    assert (d2["adm"], d2["left"], d2["balance"], d2["n_like"]) == (9, 9, 0, 2)
    assert d2["hosp"] == 16 and d2["occupied"] == 60                              # the plain totals still count everybody
    assert rows["2026-03-01"]["adm"] is None and rows["2026-03-01"]["n_like"] == 0  # the first day has no day before it
