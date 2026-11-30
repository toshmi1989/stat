"""The ambulance service: the sender of a region is recognised by his phone, sends seven numbers in the bot, the figures are shown beside the hospitals and never added to them."""
from datetime import timedelta

import pytest
from conftest import make_facility, put_report
from test_bot import SENT, bot, cb, last, msg  # noqa: F401  (the fixture `bot` and the helpers of the bot tests)

SU = {"id": 1, "role": "super_admin", "regions": None}


def contact(client, rid=1, phone="90 123 45 67", fio="Каримов А."):
    return client.put(f"/api/regions/{rid}/ems-contact", json={"fio": fio, "phone": phone})


def sender(bot, uid=770001, phone="998901234567"):
    """The person writes to the bot and sends his own contact: Telegram confirms the phone."""
    msg(bot, uid, "/start")
    bot.handle_update({"message": {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "first_name": "Али"}, "contact": {"user_id": uid, "phone_number": phone}}})


def test_the_phone_of_the_sender_makes_him_the_ambulance_of_the_region(client, bot):
    from app.db import connect
    assert contact(client).status_code == 200
    sender(bot)
    c = connect()
    assert c.execute("SELECT region_id, active FROM ems_access WHERE tg_id='770001'").fetchone()["region_id"] == 1
    assert "Скорая" in last(770001) or "Республика" in last(770001) or "ответствен" in last(770001).lower()
    assert not c.execute("SELECT 1 FROM assignments WHERE tg_id='770001'").fetchall() and not c.execute("SELECT 1 FROM region_access WHERE tg_id='770001'").fetchall()   # no access to the facilities
    assert client.get("/api/ems-contacts").json()["items"]["1"]["linked"] is True
    assert contact(client, phone="12").status_code == 400                                      # a wrong phone is refused


def test_a_phone_written_after_the_person_came_links_him_too(client, bot):
    from app.db import connect
    sender(bot)                                                                                  # he wrote first: no access yet
    assert not connect().execute("SELECT 1 FROM ems_access").fetchall()
    contact(client)
    assert connect().execute("SELECT region_id FROM ems_access WHERE tg_id='770001'").fetchone()["region_id"] == 1


def test_the_bot_asks_seven_questions_with_limits_and_saves_the_report(client, bot):
    from app import ems
    from app.db import connect, today
    contact(client)
    sender(bot)
    from app.bot import t
    msg(bot, 770001, t("ru", "m_submit"))
    assert "За какой день" in last(770001)
    d = today().isoformat()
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
    assert "принята" in last(770001)
    rep = ems.get_report(connect(), 1, d)
    assert rep["values"] == {"ems_calls": 100, "ems_orvi": 40, "ems_orvi_children": 10, "ems_orvi_pregnant": 3, "ems_hosp": 12, "ems_hosp_children": 4, "ems_hosp_pregnant": 1} and rep["version"] == 1
    msg(bot, 770001, t("ru", "m_submit"))                                                       # the second report of the day replaces the first
    cb(bot, 770001, f"em:d:1:{d}")
    for i in range(7):
        msg(bot, 770001, f"↩️ Оставить: {[100, 40, 10, 3, 12, 4, 1][i]}" if i != 1 else "50")
    cb(bot, 770001, "em:ok")
    assert "обновлена" in last(770001) and ems.get_report(connect(), 1, d)["version"] == 2 and ems.get_report(connect(), 1, d)["values"]["ems_orvi"] == 50
    msg(bot, 770001, t("ru", "m_status"))
    assert "отправлена" in last(770001)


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
    put_report(f, d, hosp_flu=7, visits_flu=9)
    _rep(1, d, 200, 80, 5)
    _rep(1, (t0 - timedelta(days=1)).isoformat(), 100, 20, 2)
    r = client.get(f"/api/ems?d1={(t0 - timedelta(days=1)).isoformat()}&d2={d}").json()
    row = next(x for x in r["rows"] if x["id"] == 1)
    assert row["values"]["ems_orvi"] == 100 and row["values"]["ems_calls"] == 300 and row["reported_days"] == 2 and row["sent_today"] is True and row["share"] == 33.3
    assert row["hospital"]["hosp_flu"] == 7                                                     # the hospitals of the region beside, not added
    assert r["total"]["ems_hosp"] == 7 and r["reported"] == 1 and r["regions"] == 14 and r["sent_today"] == 1
    assert [x for x in r["series"] if x["date"] == d][0]["values"]["ems_orvi"] == 80
    dash = client.get(f"/api/dashboard?date={d}").json()["kpis"]["totals"]
    assert dash.get("hosp") == 10 and "ems_calls" not in dash                                   # the hospital figures are the hospital ones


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
    assert res and res[0]["tg_id"] == "770001" and res[0]["status"] == "would_send"
    _rep(1, today().isoformat(), 10, 5, 1)
    assert not [r for r in notify.run_due(datetime.fromisoformat(today().isoformat() + "T15:00:00"), force=True, dry=True) if r["kind"] == "ems_remind"]
