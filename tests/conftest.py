import importlib
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


def pytest_configure(config):
    config.addinivalue_line("markers", "q8: the test works with the questionnaire about yesterday (version 8)")


@pytest.fixture()
def env(monkeypatch, request):
    d = tempfile.mkdtemp()
    monkeypatch.setenv("DATA_DIR", d)
    monkeypatch.setenv("APP_PASSWORD", "secret123")
    monkeypatch.setenv("FLU_TODAY", "2026-02-10")
    monkeypatch.setenv("FLU_NOW", "12:00")
    monkeypatch.setenv("FLU_NO_TELEGRAM", "1")
    monkeypatch.setenv("FLU_NO_BACKUP", "1")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    for m in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
        del sys.modules[m]
    from app import db
    if not request.node.get_closest_marker("q8"):              # these tests are about the questionnaire of 22 questions: its reports stay in the database for ever and must be read as before; the new one is tested in test_q8.py
        monkeypatch.setattr(db, "real_v8", db.questionnaire_v8, raising=False)      # for the tests of the change itself
        monkeypatch.setattr(db, "questionnaire_v8", lambda c: None)
    db.init_db()
    with db.tx() as c:
        c.execute("UPDATE settings SET value='ru' WHERE key='default_lang'")   # the tests were written in Russian; the default for new databases is Uzbek (tested separately)
    return d


@pytest.fixture()
def client(env):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, base_url="http://testserver") as c:
        c.cookies.set("lang", "ru")      # the web defaults to Uzbek; the tests were written for the Russian texts (Uzbek is tested in test_uz.py)
        r = c.post("/login", data={"login": "admin", "password": "secret123"}, follow_redirects=False)
        assert r.status_code == 303
        yield c


def make_facility(region=1, district="Район А", fac="Больница 1"):
    from app.db import tx
    with tx() as c:
        d = c.execute("SELECT id FROM districts WHERE region_id=? AND name_ru=?", (region, district)).fetchone()
        did = d["id"] if d else c.execute("INSERT INTO districts(region_id,name_ru) VALUES (?,?)", (region, district)).lastrowid
        return c.execute("INSERT INTO facilities(district_id,name_ru,created_at) VALUES (?,?,datetime('now'))", (did, fac)).lastrowid


# a report that is within all the rules
FULL = dict(beds_total=100, beds_icu=5, beds_flu=40, beds_children=5, visits=50, visits_flu=10, visits_flu_amb=7, visits_flu_inp=3, visits_inp_pregnant=1, visits_inp_children=1,
            beds_occupied=20, extreme=1, extreme_pregnant=0, extreme_children=0, severe=5, severe_pregnant=0, severe_children=1, moderate=10, moderate_pregnant=1, moderate_children=2, disch=6, beds_vacant=20)


def put_report(fid, date, **v):
    from app import reports
    from app.db import tx
    base = dict(FULL)
    base.update(v)
    with tx() as c:
        return reports.admin_save(c, fid, date, base, "тест", {"kind": "staff", "id": 1, "name": "admin"})


# the answers to the 22 questions of the questionnaire, in their order (all within the rules)
ANSWERS = ["100", "5", "40", "10", "50", "10", "7", "3", "1", "1", "20", "1", "0", "0", "5", "0", "1", "10", "1", "2", "6", "20"]
