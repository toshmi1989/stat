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
    full = dict(beds_total=100, beds_children=5, beds_flu=40, beds_occupied=20, visits=50, severe=5, occ_pregnant=1, occ_children=1, extreme=1, extreme_pregnant=0, extreme_children=0, hosp=10, disch=6, visits_flu=1, hosp_flu=1)
    res = rules.validate(c, full | {must: 1}, "ru", None, None)
    assert res["errors"] == []                                                                         # the optional one is absent, and that is fine
    res = rules.validate(c, full, "ru", None, None)
    assert res["errors"] and must in res["fields"] and code not in res["fields"]                       # the required one is absent: an error


def test_the_dashboard_and_the_lists_still_work_when_core_questions_are_switched_off(client):
    f = make_facility(1)
    put_report(f, "2026-02-10")
    for code in ("occ_pregnant", "occ_children", "extreme_pregnant", "extreme_children"):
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
    assert r["lang"] == "uz" and len(r["items"]) == 16 and r["items"][0]["code"] == "beds_total" and "1-savol / 16" in r["items"][0]["text"] and r["items"][-1]["code"] == "__note"
    assert "Jami o‘rinlar" in r["items"][0]["text"] and "Hozir" not in r["items"][0]["text"]
    sev = next(x for x in r["items"] if x["code"] == "severe")["text"]
    assert "Ko‘pi bilan" in sev and "(2-savol)" not in sev and "…" in sev                              # a limit that comes from a rule: «not more than the answer to question N»
    client.put("/api/settings", json={"q_hints": "1", "note_enabled": "0"})
    r = client.get("/api/questionnaire/preview?lang=ru").json()
    assert len(r["items"]) == 15 and r["items"][-1]["code"] != "__note" and "Все койки учреждения" in r["items"][0]["text"] and "Вопрос 1 из 15" in r["items"][0]["text"]
    assert client.get("/api/questionnaire/preview").status_code == 200


def test_short_names_of_the_questions_head_the_columns(client):
    from app.db import connect
    items = {i["code"]: i for i in client.get("/api/indicators").json()["items"]}
    assert items["visits_flu"]["short_uz"] == "Murojaat: gripp va ORVI" and items["occ_pregnant"]["short_ru"] == "Беременные"
    assert all(i["short_ru"] for c, i in items.items() if i["core"])                       # every question of the Ministry has a short name
    meta = {i["code"]: i for i in client.get("/api/meta").json()["indicators"]}
    assert meta["hosp"]["short_ru"] == "Госпитализации" and meta["hosp_flu"]["parent_code"] == "hosp"   # the table is drawn from this
    assert client.patch("/api/indicators/hosp", json={"short_ru": "Госп.", "short_uz": "Yotq."}).status_code == 200
    r = client.post("/api/indicators", json={"name_ru": "Новый вопрос", "short_ru": "Новый", "agg": "sum"}).json()
    row = connect().execute("SELECT short_ru, short_uz FROM indicators WHERE code=?", (r["code"],)).fetchone()
    assert row["short_ru"] == "Новый" and row["short_uz"] == ""
    assert connect().execute("SELECT short_ru FROM indicators WHERE code='hosp'").fetchone()["short_ru"] == "Госп."
    from app.db import init_db, connect as cn, tx
    with tx() as c:
        c.execute("DELETE FROM settings WHERE key='questionnaire_short_v1'")
    init_db()
    assert cn().execute("SELECT short_ru FROM indicators WHERE code='hosp'").fetchone()["short_ru"] == "Госп."      # a name written on the site is not overwritten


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
    put_report(f, "2026-02-09", visits_flu=7, hosp_flu=3)
    wb = _book(client)
    detail = _heads(wb["Детальная информация"])
    assert detail[:8] == ["№", "Регион", "Район", "Учреждение", "Коек всего", "Для гриппа и ОРВИ", "Коек для детей", "Обращения"] and "Обращения: грипп и ОРВИ" in detail and "Госпитализ.: грипп и ОРВИ" in detail
    assert "Занято" in detail and "Занятость, %" in detail                                       # the occupied beds have data in this period: their block is shown
    q = [[c.value for c in r] for r in wb["Вопросы"].iter_rows()]
    assert any(r[1] == "Обращения: грипп и ОРВИ" and r[2].startswith("Из них обращений больных гриппом") and r[3] == 4 for r in q if len(r) > 3 and isinstance(r[3], int))   # the number of the question it adds to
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
    assert "Занято (расч.)" in detail and "Занятость, % (расч.)" in detail          # no reported occupied beds, but the admissions of the flu patients are known: the block is counted and says so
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
    assert r["beds"] is None and "visits_flu" in r["metrics"] and "hosp_flu" in r["metrics"]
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


def test_occupancy_is_counted_from_the_discharges_until_the_occupied_beds_are_reported(client):
    from conftest import make_facility, put_report
    f = make_facility(1, "Район А", "Больница 1")
    g = make_facility(1, "Район А", "Больница 2")
    days = ("2026-02-04", "2026-02-05", "2026-02-06", "2026-02-07", "2026-02-08", "2026-02-09", "2026-02-10")
    for d in days:
        put_report(f, d, hosp=20, hosp_flu=5, disch=12, beds_flu=40)                                           # a quarter of those who come have flu; 12 leave a day
    _drop_occupied(f, *days)
    put_report(g, "2026-02-10", hosp_flu=1, beds_flu=10, beds_occupied=7)                                       # this one reports the occupied beds itself
    one = _agg("facility")[f]
    assert one["beds_occupied"] == 15 and one["occ_est"] == 15 and one["occ_rep"] == 0 and one["occupancy"] == 37.5     # 12 a day x 0.25 with flu x 5 days of the stay
    t = _agg()["all"]
    assert t["beds_occupied"] == 22 and t["occ_rep"] == 7 and t["occ_est"] == 15 and t["occ_estimated"] is True and t["occupancy"] == 44.0      # two columns: reported and counted
    assert _agg("facility")[g]["occ_est"] == 0 and not _agg("facility")[g]["occ_estimated"]                    # a reported figure is never replaced
    assert _agg("facility", "2026-02-04", "2026-02-10")[f]["occ_est"] == 15                                     # a week: the state of the latest day
    assert client.get("/api/me").json()["thresholds"]["stay_days"] == 5
    client.put("/api/settings", json={"stay_days": "10"})
    assert _agg("facility")[f]["occ_est"] == 30
    assert not [a for a in client.get("/api/alerts").json()["items"] if a["kind"] in ("occupancy", "facility_occupancy")]   # an estimate gives no alarm


def test_the_figure_of_the_facility_replaces_the_estimate_when_it_starts_to_report(client):
    from conftest import make_facility, put_report
    f = make_facility(1, "Район А", "Больница 1")
    put_report(f, "2026-02-10", hosp=20, hosp_flu=5, disch=12, beds_flu=40)
    _drop_occupied(f, "2026-02-10")
    assert _agg("facility")[f]["occ_est"] == 15
    put_report(f, "2026-02-10", hosp=20, hosp_flu=5, disch=12, beds_flu=40, beds_occupied=25)
    one = _agg("facility")[f]
    assert one["beds_occupied"] == 25 and one["occ_est"] == 0 and one["occ_rep"] == 25 and not one["occ_estimated"]


def test_no_estimate_without_discharges_or_without_flu_beds(client):
    from conftest import make_facility, put_report
    f = make_facility(1, "Район А", "Больница 1")
    g = make_facility(1, "Район А", "Больница 2")
    put_report(g, "2026-02-10", hosp=30, hosp_flu=30, disch=10, beds_flu=0, beds_children=0)                  # discharges, but the beds for flu and ARVI are not known
    _drop_occupied(f, "2026-02-10"); _drop_occupied(g, "2026-02-10")
    from app.db import tx
    put_report(f, "2026-02-10", hosp=6, hosp_flu=6, disch=2, beds_flu=20)
    _drop_occupied(f, "2026-02-10")
    t = _agg()["all"]
    assert t["beds_occupied"] == 10 and t["occupancy"] == 50.0                                                  # only the facility with the beds: 2 x 1 x 5 = 10 of 20
    with tx() as c:
        c.execute("DELETE FROM report_values WHERE code='disch'")
    assert _agg()["all"]["occupancy"] is None                                                                   # no discharges: no figure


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
    assert rows[:4] == ["beds_total", "beds_flu", "beds_children", "visits"] and rows[-1] == "mine"
    ch = connect().execute("SELECT * FROM indicators WHERE code='beds_children'").fetchone()
    assert ch["parent_code"] == "beds_flu" and ch["name_uz"] == "Shundan nechtasi bolalar uchun" and ch["required"] == 1 and ch["short_uz"]
    assert connect().execute("SELECT COUNT(*) FROM rules WHERE expr='beds_children <= beds_flu'").fetchone()[0] == 1
    assert len({r["sort"] for r in connect().execute("SELECT sort FROM indicators WHERE sort<900")}) == len(rows)           # no two questions share a place


def test_the_occupied_beds_question_is_asked_again_as_the_last_one_without_a_limit(client):
    from app.db import connect, tx
    from conftest import make_facility
    c = connect()
    q = c.execute("SELECT active, required, sort, parent_code FROM indicators WHERE code='beds_occupied'").fetchone()
    last = c.execute("SELECT MAX(sort) FROM indicators WHERE sort < 900 AND code != 'beds_occupied'").fetchone()[0]
    assert q["active"] == 1 and q["required"] == 1 and q["sort"] == last + 1 and q["parent_code"] == ""      # the last question of the questionnaire
    assert not [r for r in c.execute("SELECT expr FROM rules") if "beds_occupied" in r["expr"]]                 # no rule: the occupied beds may be above the beds
    f = make_facility(1, "Район А", "Больница 1")
    from conftest import put_report
    put_report(f, "2026-02-10", beds_flu=40, beds_occupied=95, hosp=100, hosp_flu=60)                          # a real figure above the beds is accepted
    t = __import__("app.stats", fromlist=["x"]).aggregate(connect(), {"id": 1, "role": "super_admin", "regions": None}, "2026-02-10", "2026-02-10", "all")["all"]
    assert t["beds_occupied"] == 95 and not t["occ_estimated"] and t["beds_free"] == 0                          # reported, so no estimate


def test_the_stay_is_calibrated_by_the_facilities_that_report_the_occupied_beds(client):
    from conftest import make_facility, put_report
    days = ("2026-02-04", "2026-02-05", "2026-02-06", "2026-02-07", "2026-02-08", "2026-02-09", "2026-02-10")
    fs = [make_facility(1, "Район А", f"Больница {i}") for i in range(1, 5)]
    for f in fs:
        for d in days:
            put_report(f, d, hosp=20, hosp_flu=5, disch=12, beds_flu=40, beds_occupied=9)                      # 12 a day x 0.25 with flu = 3 leave a day; 9 lie: the stay is 3 days
    _drop_occupied(fs[2], *days); _drop_occupied(fs[3], *days)                                                  # only two facilities report the occupied beds
    one = _agg("facility")[fs[3]]
    assert one["occ_est"] == 15 and one["stay_used"] == 5.0 and one["stay_auto"] is False                         # too few: the stay of the settings (5 days)
    for d in days:
        put_report(fs[2], d, hosp=20, hosp_flu=5, disch=12, beds_flu=40, beds_occupied=9)                      # the third one starts to report
    one = _agg("facility")[fs[3]]
    assert one["stay_used"] == 3.0 and one["stay_auto"] is True and one["stay_n"] == 3 and one["occ_est"] == 9      # the stay is calibrated by them: 27 lying / 9 leaving a day = 3 days
    t = _agg()["all"]
    assert t["beds_occupied"] == 4 * 9 and t["occ_rep"] == 27 and t["occ_est"] == 9                             # the others are never touched
    client.put("/api/settings", json={"stay_days": "10"})
    assert _agg("facility")[fs[3]]["occ_est"] == 9                                                              # the setting is only the starting value
