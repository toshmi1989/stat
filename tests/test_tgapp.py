"""The Web App of the daily report: the signature of Telegram, who may do what, the same rules as in the chat, the page itself."""
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest
from conftest import FULL, make_facility, put_report

TOKEN = "123456:TEST-TOKEN"
BASE = 700000                                                   # the ids of Telegram are big numbers; the tests write only the last digits


def signed(uid, token=TOKEN, age=0, tamper=False, **extra):
    user = {"id": uid, "first_name": "Али", "language_code": "ru"}
    f = {"auth_date": str(int(time.time()) - age), "query_id": "AAH", "user": json.dumps(user, separators=(",", ":"), ensure_ascii=False), **extra}
    check = "\n".join(f"{k}={v}" for k, v in sorted(f.items()))
    f["hash"] = hmac.new(hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest(), check.encode(), hashlib.sha256).hexdigest()
    if tamper:
        f["user"] = f["user"].replace("Али", "Вали")
    return urlencode(f)


@pytest.fixture()
def web(env, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, base_url="http://testserver") as c:       # nobody is logged in: the page and its calls are open, the signature is the only key
        yield c


def person(uid, fid, lang="ru"):
    from app import people
    from app.db import tx
    with tx() as c:
        people.add_tg_user(c, str(BASE + uid), "Али")
        people.assign(c, {"id": 1, "role": "super_admin", "regions": None}, str(BASE + uid), fid)
        c.execute("UPDATE tg_users SET lang=? WHERE tg_id=?", (lang, str(BASE + uid)))


def call(web, path, uid, **body):
    return web.post("/tg/api/" + path, json={"init_data": signed(BASE + uid), **body})


def test_the_signature_of_telegram_is_checked(env, monkeypatch):
    from app import tgapp
    assert tgapp.verify(signed(5), TOKEN)["id"] == 5
    for bad, why in ((signed(5, tamper=True), "tampered"), (signed(5, token="1:other"), "other bot"), (signed(5, age=3 * 86400), "old"), ("", "empty"), ("hash=abc", "no fields")):
        with pytest.raises(tgapp.TgAuthError):
            tgapp.verify(bad, TOKEN)
    with pytest.raises(tgapp.TgAuthError) as e:
        tgapp.verify(signed(5), "")
    assert e.value.status == 503                                                          # the bot has no token: nothing can be checked


def test_the_page_and_its_calls_are_open_without_a_login_but_not_without_a_signature(web):
    r = web.get("/tg")
    assert r.status_code == 200 and "tg.js" in r.text and "telegram.org" in r.headers["content-security-policy"] and "x-frame-options" not in r.headers
    assert "web.telegram.org" in r.headers["content-security-policy"]
    assert web.get("/static/tg/tg.js").status_code == 200
    assert web.post("/tg/api/start", json={}).status_code == 401
    assert web.post("/tg/api/start", json={"init_data": signed(7, tamper=True)}).status_code == 401
    assert web.get("/api/dashboard").status_code == 401                                   # the rest of the site is still closed
    assert web.get("/").status_code in (303, 307) or "login" in str(web.get("/", follow_redirects=False).headers.get("location", ""))


def test_a_person_who_is_not_registered_or_has_no_access_gets_nothing(web):
    r = call(web, "start", 900)
    assert r.status_code == 403 and "зарегистр" in r.json()["error"]
    from app import people
    from app.db import tx
    with tx() as c:
        people.add_tg_user(c, str(BASE + 901), "Без доступа")
    r = call(web, "start", 901)
    assert r.status_code == 200 and r.json()["facilities"] == []


def test_start_gives_the_questions_the_facilities_and_the_dates(web):
    f = make_facility(1, "Район А", "Больница 1")
    make_facility(1, "Район А", "Чужая больница")
    person(910, f)
    r = call(web, "start", 910).json()
    assert [x["name"] for x in r["facilities"]] == ["Больница 1"] and r["lang"] == "ru" and r["today"] == "2026-02-10" and r["dates"][0] == "2026-02-10"
    q = r["questions"]
    assert len(q) == 22 and q[0]["code"] == "beds_total" and q[-1]["code"] == "beds_vacant" and {x["grp"] for x in q} == {"beds", "visits", "inpatients", "outcome"}
    assert next(x for x in q if x["code"] == "visits_inp_children")["parent"] == "visits_flu_inp" and r["note"]["enabled"] is True
    person(911, f, "uz")
    uz = call(web, "start", 911).json()
    assert uz["lang"] == "uz" and uz["questions"][0]["name"] == "Jami o‘rinlar soni"


def test_a_regional_person_sees_every_facility_of_the_region(web):
    from app import people
    from app.db import tx
    a, b, other = make_facility(1, "Район А", "А1"), make_facility(1, "Район Б", "Б1"), make_facility(2, "Район В", "В1")
    with tx() as c:
        people.add_tg_user(c, str(BASE + 920), "Региональный")
        c.execute("INSERT INTO region_access(tg_id, region_id, kind, active, created_at) VALUES ('700920', 1, 'primary', 1, datetime('now'))")
    names = [x["name"] for x in call(web, "start", 920).json()["facilities"]]
    assert names == ["А1", "Б1"] and "В1" not in names
    assert call(web, "form", 920, facility_id=other, date="2026-02-10").status_code == 403


def test_the_form_offers_yesterdays_beds_and_the_report_that_is_already_there(web):
    f = make_facility(1, "Район А", "Больница 1")
    person(930, f)
    put_report(f, "2026-02-09", beds_total=120)
    r = call(web, "form", 930, facility_id=f, date="2026-02-10").json()
    assert r["exists"] is False and r["prev"]["beds_total"] == 120 and r["prev_date"] == "2026-02-09" and r["can_edit"] is True
    assert call(web, "form", 930, facility_id=f, date="2026-02-01").status_code == 422        # outside the days that may be sent
    put_report(f, "2026-02-10", beds_total=130)
    r = call(web, "form", 930, facility_id=f, date="2026-02-10").json()
    assert r["exists"] is True and r["values"]["beds_total"] == 130 and r["can_edit"] is True


def test_validate_uses_the_rules_of_the_system(web):
    f = make_facility(1, "Район А", "Больница 1")
    person(940, f)
    r = call(web, "validate", 940, facility_id=f, date="2026-02-10", values={"beds_total": 10, "beds_flu": 20}).json()
    assert r["errors"] == ["Коек для больных гриппом и ОРВИ (20) больше общего числа коек (10)."]
    ok = call(web, "validate", 940, facility_id=f, date="2026-02-10", values={"beds_total": 100, "beds_flu": 20}).json()
    assert ok["errors"] == [] and ok["fields"] == {}                                           # what is not typed yet is not an error
    bad = call(web, "validate", 940, facility_id=f, date="2026-02-10", values={"visits_flu": 10, "visits_flu_amb": 7, "visits_flu_inp": 2}).json()
    assert any("Амбулаторных" in e for e in bad["errors"])


def test_submit_saves_the_report_once_corrects_it_and_keeps_the_note(web):
    from app.db import connect
    f = make_facility(1, "Район А", "Больница 1")
    person(950, f)
    vals = dict(FULL)
    r = call(web, "submit", 950, facility_id=f, date="2026-02-10", values=vals, note="Нужны тест-системы")
    assert r.status_code == 200 and r.json()["created"] is True and r.json()["version"] == 1 and r.json()["note_sent"] is True and r.json()["facility"] == "Больница 1"
    c = connect()
    assert c.execute("SELECT COUNT(*) FROM reports WHERE facility_id=?", (f,)).fetchone()[0] == 1
    assert c.execute("SELECT value FROM report_values WHERE code='beds_occupied'").fetchone()["value"] == 20
    m = c.execute("SELECT text, tg_id, facility_id FROM ministry_messages").fetchone()
    assert m["text"] == "Нужны тест-системы" and m["tg_id"] == "700950" and m["facility_id"] == f
    r2 = call(web, "submit", 950, facility_id=f, date="2026-02-10", values=dict(vals, visits=60))                     # inside the window: a correction, version 2
    assert r2.status_code == 200 and r2.json()["created"] is False and r2.json()["version"] == 2
    assert connect().execute("SELECT COUNT(*) FROM ministry_messages").fetchone()[0] == 1                             # no note: nothing new


def test_submit_refuses_wrong_figures_other_facilities_and_forged_input(web):
    f, other = make_facility(1, "Район А", "Больница 1"), make_facility(1, "Район А", "Чужая")
    person(960, f)
    r = call(web, "submit", 960, facility_id=f, date="2026-02-10", values=dict(FULL, beds_flu=500))
    assert r.status_code == 422 and "больше общего числа коек" in r.json()["error"] and r.json()["details"]["errors"]
    assert call(web, "submit", 960, facility_id=f, date="2026-02-10", values={"beds_total": 1}).status_code == 422       # the others are missing
    assert call(web, "submit", 960, facility_id=other, date="2026-02-10", values=FULL).status_code == 403
    r = call(web, "submit", 960, facility_id=f, date="2026-02-10", values=dict(FULL, beds_total="100", hosp=5, visits=True))      # text, a switched-off question and a boolean are not figures
    assert r.status_code == 422
    from app.db import connect
    assert connect().execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0


def test_a_report_that_is_past_its_window_cannot_be_changed_from_the_page(web):
    from app.db import tx
    f = make_facility(1, "Район А", "Больница 1")
    person(970, f)
    assert call(web, "submit", 970, facility_id=f, date="2026-02-10", values=FULL).status_code == 200
    with tx() as c:
        c.execute("UPDATE reports SET locked=1")
    assert call(web, "form", 970, facility_id=f, date="2026-02-10").json()["can_edit"] is False
    assert call(web, "submit", 970, facility_id=f, date="2026-02-10", values=dict(FULL, visits=70)).status_code == 409


def test_the_button_of_the_bot_opens_the_page_when_the_address_is_set(client, env, monkeypatch):
    from app import bot, tg
    from app.db import tx
    a = make_facility(1, "Район А", "А1")
    person(950, a)
    sent = []
    monkeypatch.setattr(tg, "send", lambda chat, text, markup=None: sent.append((text, markup)) or (True, ""))
    assert "web_app" not in str(bot.main_kb("ru", True))                                   # the menu is a keyboard: a page opened from it gets no data about the person, so it never carries the page
    with tx() as c:
        bot.begin_submit(c, c.execute("SELECT * FROM tg_users WHERE tg_id=?", (str(BASE + 950),)).fetchone(), str(BASE + 950), True)
    assert "web_app" not in str(sent[-1][1])                                               # no address: the chat questions as before
    assert client.put("/api/settings", json={"webapp_url": "http://insecure.example"}).status_code == 400
    assert client.put("/api/settings", json={"webapp_url": "https://flu.example.uz/tg"}).status_code == 200
    with tx() as c:
        bot.begin_submit(c, c.execute("SELECT * FROM tg_users WHERE tg_id=?", (str(BASE + 950),)).fetchone(), str(BASE + 950), True)
    assert sent[-1][1]["inline_keyboard"][0][0]["web_app"] == {"url": "https://flu.example.uz/tg"}       # the inline button of a message does hand the data over
    assert client.put("/api/settings", json={"webapp_url": ""}).status_code == 200


def test_the_facility_picked_is_pinned_to_the_person_opened_next_time_and_gets_the_reminders(web):
    from app import broadcast, notify, people
    from app.db import all_settings, today, tx
    a, b, c3 = make_facility(1, "Район А", "А1"), make_facility(1, "Район Б", "Б1"), make_facility(1, "Район В", "В1")
    with tx() as c:
        for uid in (930, 931):
            people.add_tg_user(c, str(BASE + uid), "Региональный")
            c.execute("INSERT INTO region_access(tg_id, region_id, kind, active, created_at) VALUES (?, 1, 'primary', 1, datetime('now'))", (str(BASE + uid),))
    d = today().isoformat()
    assert call(web, "start", 930).json()["current"] == 0                                 # nothing picked yet: the page shows the list
    pin = call(web, "form", 930, facility_id=a, date=d).json()["pin"]
    assert pin == {"changed": True, "via_region": True}
    assert call(web, "form", 930, facility_id=a, date=d).json()["pin"]["changed"] is False
    assert call(web, "start", 930).json()["current"] == a                                 # the next visit opens it at once; the others are still in the list
    assert len(call(web, "start", 930).json()["facilities"]) == 3
    with tx() as c:
        st = all_settings(c)
        owe = notify.unsent_by_person(c, d, st)
        assert [f["fid"] for f in owe[str(BASE + 930)]] == [a]                            # reminded about the picked facility only…
        assert sorted(f["fid"] for f in owe[str(BASE + 931)]) == sorted([a, b, c3])       # …and the one who picked nothing, as before, about the region
        assert len(notify.unsent_by_person(c, d, st, regional=True)[str(BASE + 930)]) == 3
        who = lambda: {r["tg_id"] for r in broadcast.recipients(c, {"id": 1, "role": "super_admin", "regions": None}, {"roles": "responsibles", "report": "unsent"})}
        assert str(BASE + 930) in who()
    assert call(web, "submit", 930, facility_id=a, date=d, values=FULL).status_code == 200
    with tx() as c:                                                                       # his facility has reported: no more reminders, though the region still owes
        assert str(BASE + 930) not in notify.unsent_by_person(c, d, all_settings(c))
        assert str(BASE + 930) not in {r["tg_id"] for r in broadcast.recipients(c, {"id": 1, "role": "super_admin", "regions": None}, {"roles": "responsibles", "report": "unsent"})}
        assert str(BASE + 931) in {r["tg_id"] for r in broadcast.recipients(c, {"id": 1, "role": "super_admin", "regions": None}, {"roles": "responsibles", "report": "unsent"})}
    assert call(web, "form", 930, facility_id=b, date=d).json()["pin"]["changed"] is True   # a different choice moves the pin
    assert call(web, "start", 930).json()["current"] == b
    assert call(web, "form", 930, facility_id=999, date=d).status_code == 403             # no right: nothing is pinned
    assert call(web, "start", 930).json()["current"] == b


def test_a_person_with_one_facility_opens_it_at_once_and_a_lost_right_drops_the_pin(web):
    from app.db import today, tx
    a = make_facility(1, "Район А", "А1")
    person(940, a)
    assert call(web, "start", 940).json()["current"] == a
    with tx() as c:
        c.execute("UPDATE assignments SET active=0 WHERE tg_id=?", (str(BASE + 940),))
        c.execute("UPDATE tg_users SET facility_id=? WHERE tg_id=?", (a, str(BASE + 940)))
    assert call(web, "start", 940).json()["facilities"] == []                             # no right any more: nothing is opened for him
