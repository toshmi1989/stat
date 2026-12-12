"""The ambulance service: the sender of a region is recognised by his phone, sends seven numbers in the bot, the figures are shown beside the hospitals and never added to them."""
from datetime import timedelta

import pytest
from conftest import make_facility, put_report
from test_bot import SENT, bot, cb, last, msg  # noqa: F401  (the fixture `bot` and the helpers of the bot tests)

SU = {"id": 1, "role": "super_admin", "regions": None}


def contact(client, phone="90 123 45 67", fio="Каримов А."):
    """The administrator writes the sender into the section «Доступы»: one person for all the regions."""
    return client.put("/api/ems-senders", json={"items": [{"fio": fio, "phone": phone}]})


def sender(bot, uid=770001, phone="998901234567"):
    """The person writes to the bot and sends his own contact: Telegram confirms the phone."""
    msg(bot, uid, "/start")
    bot.handle_update({"message": {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "first_name": "Али"}, "contact": {"user_id": uid, "phone_number": phone}}})


def test_the_phone_of_the_sender_makes_him_the_ambulance_of_all_the_regions(client, bot):
    from app import ems
    from app.db import connect
    assert contact(client).status_code == 200
    sender(bot)
    c = connect()
    assert len(ems.user_regions(c, "770001")) == 14 and c.execute("SELECT tg_id FROM ems_senders").fetchone()["tg_id"] == "770001"
    assert not c.execute("SELECT 1 FROM assignments WHERE tg_id='770001'").fetchall() and not c.execute("SELECT 1 FROM region_access WHERE tg_id='770001'").fetchall()   # no access to the facilities
    assert client.get("/api/ems-senders").json()["items"][0]["linked"] is True
    assert contact(client, phone="12").status_code == 400                                      # a wrong phone is refused
    client.put("/api/ems-senders", json={"items": []})                                           # the phone is removed: the access goes at once
    assert ems.user_regions(connect(), "770001") == []


def test_a_phone_written_after_the_person_came_links_him_too(client, bot):
    from app import ems
    from app.db import connect
    sender(bot)                                                                                  # he wrote first: no access yet
    assert not ems.user_regions(connect(), "770001")
    contact(client)
    assert len(ems.user_regions(connect(), "770001")) == 14


def test_the_bot_asks_seven_questions_with_limits_and_saves_the_report(client, bot):
    from app import ems
    from app.db import connect
    contact(client)
    sender(bot)
    from app.bot import t
    msg(bot, 770001, t("ru", "m_submit"))
    from app import ems as _e
    _d = _e.due_date()
    assert "Выберите регион" in last(770001) and "0 из 14" in last(770001) and f"<b>{_d[8:10]}.{_d[5:7]}.{_d[:4]}</b>" in last(770001)        # all the regions as buttons, for yesterday
    cb(bot, 770001, "em:r:1")
    assert "За какой день" in last(770001)
    d = ems.due_date()                                                                           # the summary is collected for yesterday
    cb(bot, 770001, f"em:d:1:{d}")
    assert "Вопрос 1 из 7" in last(770001) and "Общее число вызовов" in last(770001)
    msg(bot, 770001, "100")
    q2 = last(770001)
    assert "Вопрос 2 из 7" in q2 and "Уточнение к вопросу 1" in q2 and "<b>100</b>" in q2
    SENT.clear()
    msg(bot, 770001, "120")                                                                      # more than the calls
    assert "Вопрос 2 из 7" in last(770001) and any("100" in tt for c, tt, m in SENT)
    for a in ["40", "10", "3", "12", "4", "1"]:
        msg(bot, 770001, a)
    assert "Проверьте цифры" in last(770001) and "<b>40</b>" in last(770001)
    cb(bot, 770001, "em:ok")
    assert any("принята" in tt for c, tt, m in SENT if c == "770001") and "1 из 14" in last(770001)        # accepted; the list of the regions again, ✅ at this one
    rep = ems.get_report(connect(), 1, d)
    assert rep["values"] == {"ems_calls": 100, "ems_orvi": 40, "ems_orvi_children": 10, "ems_orvi_pregnant": 3, "ems_hosp": 12, "ems_hosp_children": 4, "ems_hosp_pregnant": 1} and rep["version"] == 1
    msg(bot, 770001, t("ru", "m_submit"))                                                       # the second report of the day replaces the first
    cb(bot, 770001, "em:r:1")
    cb(bot, 770001, f"em:d:1:{d}")
    for i in range(7):
        msg(bot, 770001, f"↩️ Оставить: {[100, 40, 10, 3, 12, 4, 1][i]}" if i != 1 else "50")
    cb(bot, 770001, "em:ok")
    assert any("обновлена" in tt for c, tt, m in SENT if c == "770001") and ems.get_report(connect(), 1, d)["version"] == 2 and ems.get_report(connect(), 1, d)["values"]["ems_orvi"] == 50
    msg(bot, 770001, t("ru", "m_status"))
    assert "отправлена" in last(770001) and "ещё не отправлена" in last(770001)                  # the status lists the regions: one sent, the others not


def test_a_report_with_a_part_bigger_than_the_whole_is_refused(client):
    from app import ems
    from app.db import connect, tx
    base = {"ems_calls": 10, "ems_orvi": 5, "ems_orvi_children": 2, "ems_orvi_pregnant": 1, "ems_hosp": 3, "ems_hosp_children": 1, "ems_hosp_pregnant": 0}
    with tx() as c:
        with pytest.raises(ems.EmsError):
            ems.save_report(c, 1, "2026-02-10", base | {"ems_orvi": 11})
        with pytest.raises(ems.EmsError):
            ems.save_report(c, 1, "2026-02-10", base | {"ems_hosp_children": 4})
        with pytest.raises(ems.EmsError):
            ems.save_report(c, 1, "2026-02-10", {k: v for k, v in base.items() if k != "ems_calls"})
        ems.save_report(c, 1, "2026-02-10", base)


def _rep(rid, d, calls, orvi, hosp=1):
    from app import ems
    from app.db import tx
    with tx() as c:
        ems.save_report(c, rid, d, {"ems_calls": calls, "ems_orvi": orvi, "ems_orvi_children": 0, "ems_orvi_pregnant": 0, "ems_hosp": hosp, "ems_hosp_children": 0, "ems_hosp_pregnant": 0})


def test_the_page_shows_the_regions_beside_the_hospitals_and_does_not_mix_them(client):
    from app.db import today
    f = make_facility(1, "Район А", "Больница 1")
    t0 = today()
    d = t0.isoformat()
    put_report(f, d, visits_flu_inp=7, visits_flu_amb=2, visits_flu=9)
    _rep(1, d, 200, 80, 5)
    _rep(1, (t0 - timedelta(days=1)).isoformat(), 100, 20, 2)
    r = client.get(f"/api/ems?d1={(t0 - timedelta(days=1)).isoformat()}&d2={d}").json()
    row = next(x for x in r["rows"] if x["id"] == 1)
    assert row["values"]["ems_orvi"] == 100 and row["values"]["ems_calls"] == 300 and row["reported_days"] == 2 and row["sent_due"] is True and row["share"] == 33.3
    assert row["hospital"]["hosp_flu"] == 7                                                     # the hospitals of the region beside, not added
    assert r["total"]["ems_hosp"] == 7 and r["reported"] == 1 and r["regions"] == 14 and r["sent_due"] == 1 and r["due_date"] == (t0 - timedelta(days=1)).isoformat()
    assert [x for x in r["series"] if x["date"] == d][0]["values"]["ems_orvi"] == 80
    dash = client.get(f"/api/dashboard?date={d}").json()["kpis"]["totals"]
    assert dash.get("visits") == 50 and "ems_calls" not in dash                                   # the hospital figures are the hospital ones


def test_growing_calls_raise_an_alert_before_the_admissions(client):
    from app.db import today
    t0 = today()
    for i, (calls, orvi) in enumerate([(100, 10), (100, 10), (100, 10), (100, 30), (100, 40), (100, 50)]):          # the last three days against the three before
        _rep(1, (t0 - timedelta(days=5 - i)).isoformat(), calls, orvi, 1)
    al = [a for a in client.get("/api/alerts").json()["items"] if a["kind"] == "growth_ems_orvi"]
    assert al and al[0]["region_id"] == 1 and al[0]["value"] > 100 and "скорой" in al[0]["text"]


def test_the_sender_gets_a_reminder_until_the_report_of_the_day_is_in(client, bot):
    from datetime import datetime
    from app import notify
    from app.db import today
    contact(client)
    sender(bot)
    res = [r for r in notify.run_due(datetime.fromisoformat(today().isoformat() + "T15:00:00"), force=True, dry=True) if r["kind"] == "ems_remind"]
    assert res and res[0]["tg_id"] == "770001" and res[0]["status"] == "would_send" and len(res[0]["regions"]) == 14
    for rid in range(1, 15):
        _rep(rid, today().isoformat(), 10, 5, 1)                                                # today's date is not what is due
    assert [r for r in notify.run_due(datetime.fromisoformat(today().isoformat() + "T15:00:00"), force=True, dry=True) if r["kind"] == "ems_remind"]
    for rid in range(1, 15):
        _rep(rid, (today() - timedelta(days=1)).isoformat(), 10, 5, 1)                          # yesterday's: now nobody owes
    assert not [r for r in notify.run_due(datetime.fromisoformat(today().isoformat() + "T15:00:00"), force=True, dry=True) if r["kind"] == "ems_remind"]


def test_phones_written_per_region_before_become_the_list_of_senders(client):
    """The first version took one person per region: those phones become the senders of all the regions, once."""
    from app.db import connect, init_db, tx
    with tx() as c:
        c.execute("INSERT INTO ems_contacts(region_id, fio, phone) VALUES (1, 'Каримов А.', '998901234567'), (2, 'Каримов А.', '998901234567'), (3, 'Саидов Б.', '998931112233')")
        c.execute("DELETE FROM ems_senders")
        c.execute("DELETE FROM settings WHERE key='ems_v2'")
    init_db(); init_db()
    assert sorted(x["phone"] for x in connect().execute("SELECT phone FROM ems_senders")) == ["998901234567", "998931112233"]


def _filled(client, d=None, rows=None):
    """The template of the site, filled as a person would: the date at the top and the numbers in the rows."""
    import io
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(client.get("/api/ems/template.xlsx").content))
    ws = wb.worksheets[0]
    if d is not None:
        ws["C2"] = d
    for row, vals in (rows or {}).items():
        for j, v in enumerate(vals, 3):
            ws.cell(row=row, column=j, value=v)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_the_template_has_the_date_on_top_and_a_row_per_region(client):
    import io
    import openpyxl
    from app import ems
    r = client.get("/api/ems/template.xlsx")
    assert r.status_code == 200 and "skoraya_shablon.xlsx" in r.headers["content-disposition"] or "tez_yordam" in r.headers["content-disposition"]
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).worksheets[0]
    assert ws["C2"].value.date().isoformat() == ems.due_date()                                  # yesterday, by default
    assert [c.value for c in ws[4]][2:9] == ["ems_calls", "ems_orvi", "ems_orvi_children", "ems_orvi_pregnant", "ems_hosp", "ems_hosp_children", "ems_hosp_pregnant"] and ws.row_dimensions[4].hidden
    assert [ws.cell(row=r, column=2).value for r in range(6, 20)][0] == "Республика Каракалпакстан" and ws.cell(row=19, column=2).value and not ws.cell(row=20, column=2).value


def test_the_filled_file_goes_to_the_bot_and_makes_the_reports_of_the_day_in_its_cell(client, bot, monkeypatch):
    from app import ems, tg
    from app.db import connect
    contact(client)
    sender(bot)
    due = ems.due_date()
    data = _filled(client, rows={6: [100, 40, 10, 3, 12, 4, 1], 7: [50, 20, 5, 1, 6, 2, 0], 8: [10, 5, 2, None, None, None, None], 9: [30, 40, 1, 1, 1, 1, 1]})   # 8: half filled, 9: a part bigger than the whole
    monkeypatch.setattr(tg, "download_file", lambda fid, limit=0: data)
    bot.handle_update({"message": {"chat": {"id": 770001, "type": "private"}, "from": {"id": 770001, "first_name": "Али"}, "document": {"file_id": "f1", "file_name": "svodka.xlsx", "file_size": len(data)}}})
    ans = last(770001)
    assert "принята" in ans and "регионов 2" in ans and f"{due[8:10]}.{due[5:7]}.{due[:4]}" in ans
    assert "Не принято (2)" in ans and "не заполнено" in ans and "больше" in ans and "Пустые строки" in ans         # the half filled row and the wrong one are told; the empty ones are skipped
    c = connect()
    assert ems.get_report(c, 1, due)["values"]["ems_calls"] == 100 and ems.get_report(c, 2, due)["values"]["ems_orvi"] == 20 and ems.get_report(c, 3, due) is None
    assert client.get("/api/ems").json()["due_date"] == due
    # the same file again replaces, and a date in the cell is the date of the summary
    d2 = (ems_date := __import__("datetime").date.fromisoformat(due) - __import__("datetime").timedelta(days=3))
    data2 = _filled(client, d=d2, rows={6: [9, 3, 1, 0, 1, 0, 0]})
    monkeypatch.setattr(tg, "download_file", lambda fid, limit=0: data2)
    bot.handle_update({"message": {"chat": {"id": 770001, "type": "private"}, "from": {"id": 770001, "first_name": "Али"}, "document": {"file_id": "f2", "file_name": "svodka.xlsx", "file_size": len(data2)}}})
    assert ems.get_report(connect(), 1, d2.isoformat())["values"]["ems_calls"] == 9 and ems.get_report(connect(), 1, due)["version"] == 1


def test_a_file_without_a_date_or_from_a_stranger_is_refused(client, bot, monkeypatch):
    from app import tg
    contact(client)
    sender(bot)
    nodate = _filled(client, d="не знаю", rows={6: [1, 1, 0, 0, 0, 0, 0]})
    monkeypatch.setattr(tg, "download_file", lambda fid, limit=0: nodate)
    doc = lambda uid, n: {"message": {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "first_name": "Али"}, "document": {"file_id": "f", "file_name": "a.xlsx", "file_size": n}}}
    bot.handle_update(doc(770001, len(nodate)))
    assert "дата сводки" in last(770001).lower() and "C2" in last(770001)
    bot.handle_update(doc(880002, len(nodate)))                                                  # somebody who is not the ambulance
    assert "доступ" in last(880002).lower() or "прав" in last(880002).lower()
    from app.db import connect
    assert not connect().execute("SELECT 1 FROM ems_reports").fetchall()


def test_a_phone_typed_by_hand_is_not_accepted_and_the_bot_says_what_to_press(client, bot):
    from app import ems
    from app.db import connect
    contact(client, phone="97 660 24 42")
    msg(bot, 770010, "/start")
    msg(bot, 770010, "976602442")                                                              # what the sender really did: he typed the number
    assert "вручную" in last(770010) and "Отправить мой номер" in last(770010)
    mk = [m for c, t, m in SENT if c == "770010" and m][-1]
    assert any(x.get("request_contact") for row in mk["keyboard"] for x in row)                # the button that Telegram confirms is on the screen
    assert ems.user_regions(connect(), "770010") == []                                         # and the typed number gave no access


def test_the_administrator_can_link_the_sender_to_a_person_of_the_bot_by_hand(client, bot):
    from app import ems
    from app.db import connect
    contact(client, phone="97 660 24 42")
    msg(bot, 770011, "/start")                                                                 # he wrote, but never sent a verified number
    sid = client.get("/api/ems-senders").json()["items"][0]["id"]
    assert client.post(f"/api/ems-senders/{sid}/link", json={"tg_id": "999"}).status_code == 404            # nobody of that id
    assert client.post(f"/api/ems-senders/{sid}/link", json={"tg_id": "770011"}).status_code == 200
    assert len(ems.user_regions(connect(), "770011")) == 14 and client.get("/api/ems-senders").json()["items"][0]["linked"] is True
    client.put("/api/ems-senders", json={"items": [{"fio": "Алтинбек", "phone": "97 660 24 42"}]})   # saving the list keeps the link
    assert len(ems.user_regions(connect(), "770011")) == 14
    assert client.post(f"/api/ems-senders/{sid}/link", json={"tg_id": ""}).status_code == 200
    assert ems.user_regions(connect(), "770011") == []


def test_a_deleted_person_loses_everything_and_registers_again(client, bot):
    """Deleting a person of the bot: no accesses, no phone, no state; what he sent stays; the next message is a first one."""
    from conftest import make_facility, put_report
    from app import people
    from app.db import connect, tx
    from test_api import mk_staff
    f = make_facility(1, "Район А", "Больница 1")
    with tx() as c:
        people.add_tg_user(c, "770020", "Али")
        people.assign(c, SU, "770020", f)
        people.assign_region(c, SU, "770020", 1)
        c.execute("UPDATE tg_users SET phone='998901112233' WHERE tg_id='770020'")
    put_report(f, "2026-02-10")
    assert client.delete("/api/tg-users/770020").status_code == 200
    c = connect()
    assert not c.execute("SELECT 1 FROM tg_users WHERE tg_id='770020'").fetchall() and not c.execute("SELECT 1 FROM assignments WHERE tg_id='770020'").fetchall()
    assert not c.execute("SELECT 1 FROM region_access WHERE tg_id='770020'").fetchall()
    assert c.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 1                      # the reports stay
    assert any(r["action"] == "tguser.delete" for r in c.execute("SELECT action FROM audit"))
    SENT.clear()
    msg(bot, 770020, "/start")                                                                 # the first message again: the phone is asked, no access
    assert "номер" in last(770020).lower() and c.execute("SELECT phone FROM tg_users WHERE tg_id='770020'").fetchone()["phone"] == ""
    assert client.delete("/api/tg-users/999999").status_code == 404


def test_deleting_is_limited_to_the_regions_of_the_administrator_and_unlinks_the_ambulance(client, bot):
    from conftest import make_facility
    from app import people
    from app.db import connect, tx
    from test_api import mk_staff
    fa, fb = make_facility(1, "Район А", "Больница 1"), make_facility(2, "Район Б", "Больница 2")
    with tx() as c:
        for t, f in (("770021", fa), ("770022", fb)):
            people.add_tg_user(c, t, "Тест")
            people.assign(c, SU, t, f)
        people.assign(c, SU, "770022", fa, "reserve")                                            # this one works in two regions
    reg = mk_staff(client, "reg_del", "admin", [1])
    from app.db import tx as _tx
    with _tx() as c2:
        c2.execute("UPDATE staff SET can_manage_users=1 WHERE login='reg_del'")                # the right to manage the people of the bot, in his own region
    assert reg.delete("/api/tg-users/770022").status_code == 403                             # access outside his region
    r21 = reg.delete("/api/tg-users/770021")
    assert r21.status_code == 200, r21.text                                                  # a person whose accesses are all in his region
    contact(client, phone="97 660 24 42")
    sid = client.get("/api/ems-senders").json()["items"][0]["id"]
    msg(bot, 770023, "/start")
    client.post(f"/api/ems-senders/{sid}/link", json={"tg_id": "770023"})
    assert client.delete("/api/tg-users/770023").status_code == 200                           # the super administrator deletes the sender of the ambulance
    assert client.get("/api/ems-senders").json()["items"][0]["linked"] is False and len(client.get("/api/ems-senders").json()["items"]) == 1   # the line of the list stays, unlinked


def test_a_period_of_only_today_shows_the_day_that_is_due(client):
    """The summary is collected for yesterday: «today» in the filter must not give an empty page (it did, until the period was set to 7 days)."""
    from app.db import today
    t0 = today()
    _rep(1, (t0 - timedelta(days=1)).isoformat(), 100, 40, 5)
    d = t0.isoformat()
    r = client.get(f"/api/ems?d1={d}&d2={d}").json()
    assert r["shifted"] is True and r["d1"] == r["d2"] == (t0 - timedelta(days=1)).isoformat()
    assert r["total"]["ems_calls"] == 100 and r["reported"] == 1 and r["sent_due"] == 1
    week = client.get(f"/api/ems?d1={(t0 - timedelta(days=6)).isoformat()}&d2={d}").json()
    assert week["shifted"] is False and week["total"]["ems_calls"] == 100                         # a longer period is as it was
    old = client.get(f"/api/ems?d1={(t0 - timedelta(days=3)).isoformat()}&d2={(t0 - timedelta(days=3)).isoformat()}").json()
    assert old["shifted"] is False and old["total"]["ems_calls"] == 0                               # a day in the past is that day


def test_the_excel_of_the_page_has_the_sums_by_region_and_the_days(client):
    import io
    import openpyxl
    from app.db import today
    t0 = today()
    d0, d1 = (t0 - timedelta(days=2)).isoformat(), (t0 - timedelta(days=1)).isoformat()
    _rep(1, d0, 100, 20, 2)
    _rep(1, d1, 200, 80, 5)
    _rep(2, d1, 50, 10, 1)
    r = client.get(f"/api/ems/export.xlsx?d1={d0}&d2={d1}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats") and f"skoraya_{d0}_{d1}.xlsx" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Скорая помощь", "Динамика"]
    rows = [[c for c in row] for row in wb["Скорая помощь"].iter_rows(values_only=True)]
    reg = next(x for x in rows if x[1] == "Республика Каракалпакстан")
    assert reg[2] == 2 and reg[3] == 300 and reg[4] == 100 and reg[-1] == 33.3                   # the days with a report, the calls, the ARVI calls, the share
    total = next(x for x in rows if x[1] == "ИТОГО")
    assert total[3] == 350 and total[4] == 110
    days = [x for x in wb["Динамика"].iter_rows(values_only=True) if x[0] in (d0, d1)]
    assert [(x[0], x[1], x[2]) for x in days] == [(d0, 1, 100), (d1, 2, 250)]                   # by days: how many regions sent and the calls
    assert client.get(f"/api/ems/export.xlsx?d1={d0}&d2={d1}&region_id=2").status_code == 200   # a single region
    client.cookies.set("lang", "uz")
    uz = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/ems/export.xlsx?d1={d0}&d2={d1}").content))
    assert uz.sheetnames == ["Tez yordam", "Dinamika"]


def test_the_workbook_of_the_reports_has_a_sheet_per_day_with_a_report(client):
    import io
    import openpyxl
    from app.db import today
    t0 = today()
    d0, d1, d2 = (t0 - timedelta(days=3)).isoformat(), (t0 - timedelta(days=2)).isoformat(), (t0 - timedelta(days=1)).isoformat()
    _rep(1, d0, 100, 20, 2)
    _rep(1, d2, 200, 80, 5)
    _rep(3, d2, 50, 10, 1)                                                                          # d1 has no report at all
    r = client.get(f"/api/ems/reports.xlsx?d1={d0}&d2={d2}")
    assert r.status_code == 200 and f"skoraya_otchety_{d0}_{d2}.xlsx" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Сводка по дням", d0, d2]                                               # a sheet only for a day on which something was sent
    first = [[c for c in row if c is not None] for row in wb["Сводка по дням"].iter_rows(values_only=True)]
    day = next(x for x in first if d2 in x)
    assert day[2] == "2/14" and day[3] == 250 and day[4] == 90                                      # regions sent, calls, ARVI calls
    rows = [list(row) for row in wb[d2].iter_rows(values_only=True)]
    sent = next(x for x in rows if x[1] == "Республика Каракалпакстан")
    assert sent[2] == "Сдан" and sent[3] == 200 and sent[4] == 80
    assert next(x for x in rows if x[1] and "Андижан" in str(x[1]))[2] == "Не сдан"                  # the region that did not send is marked
    assert next(x for x in rows if x[1] == "ИТОГО")[3] == 250
    one = client.get(f"/api/ems/reports.xlsx?d1={d1}&d2={d1}")                                       # a period with no report: a friendly note, not an error
    assert one.status_code == 200 and openpyxl.load_workbook(io.BytesIO(one.content)).sheetnames == ["Сводка по дням"]
    client.cookies.set("lang", "uz")
    assert openpyxl.load_workbook(io.BytesIO(client.get(f"/api/ems/reports.xlsx?d1={d0}&d2={d2}").content)).sheetnames[0] == "Kunlar bo‘yicha xulosa"


def test_the_dynamics_of_the_ambulance_service_for_the_whole_territory_and_per_region(client):
    from app.db import today
    t0 = today()
    d0, d1, d2 = (t0 - timedelta(days=3)).isoformat(), (t0 - timedelta(days=2)).isoformat(), (t0 - timedelta(days=1)).isoformat()
    _rep(1, d0, 100, 20, 2)
    _rep(1, d2, 200, 80, 5)
    _rep(3, d2, 50, 10, 1)                                                                          # d1: nobody sent anything
    r = client.get(f"/api/ems/dynamics?d1={d0}&d2={d2}&metrics=ems_orvi,ems_share").json()
    s = {x["metric"]: x["points"] for x in r["series"]}
    assert r["dates"] == [d0, d1, d2] and s["ems_orvi"] == [20, None, 90] and s["ems_share"] == [20.0, None, 36.0]     # the sum of the regions; a day without reports is a gap, not a zero
    cmp_ = client.get(f"/api/ems/dynamics?d1={d0}&d2={d2}&metrics=ems_orvi&regions=1,3").json()["series"]
    assert [(x["region_id"], x["points"]) for x in cmp_] == [(1, [20, None, 80]), (3, [None, None, 10])]
    assert client.get(f"/api/ems/dynamics?d1={d0}&d2={d2}&metrics=ems_orvi&region_id=3").json()["series"][0]["points"] == [None, None, 10]     # the region chosen on the page
    assert client.get(f"/api/ems/dynamics?d1={d0}&d2={d2}&metrics=nope").json()["series"][0]["metric"] == "ems_orvi"                       # an unknown figure is dropped
