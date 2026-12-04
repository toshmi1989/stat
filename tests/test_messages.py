"""Messages for the Ministry: junk is recognised and hidden (never deleted), and the messages go out as a table."""
import io

import pytest
from conftest import make_facility
from test_bot import SENT, bot, cb, last, msg  # noqa: F401

JUNK = ["0", "6", "10", "1", " 0 ", "-", "…", "нет", "Нет.", "нет сообщений", "Нет сообщения", "yo‘q", "Yo'q", "yoq", "Muamo yuq", "муаммо йук.", "Муаммо йўқ", "хабар йўқ", "ничего", "спасибо", "Rahmat", "ok", "да", "тест"]
REAL = ["В больнице нет тест-систем", "Нет воды в отделении", "Просим направить экспресс-тесты на грипп", "Dorilar yetishmayapti", "Нужны лекарства для детей", "Muammo bor: kislorod tugagan", "гринп ва орви"]


def test_junk_is_recognised_and_a_message_with_a_meaning_is_not():
    from app.messages import is_junk
    assert [x for x in JUNK if not is_junk(x)] == []
    assert [x for x in REAL if is_junk(x)] == []


def _messages(texts):
    """Messages of several people: the first of them is also answered by the Ministry."""
    from app.db import tx
    f = make_facility(1, "Район А", "Больница 1")
    with tx() as c:
        for i, t in enumerate(texts):
            tg = str(900000 + i)
            c.execute("INSERT OR IGNORE INTO tg_users(tg_id, first_name, username, created_at, last_seen) VALUES (?,?,?, '2026-12-01', '')", (tg, f"Человек {i}", f"user{i}"))
            c.execute("INSERT INTO ministry_messages(facility_id, report_date, tg_id, sender, text, created_at, direction) VALUES (?,?,?,?,?,?, 'in')", (f, "2026-12-01", tg, f"Человек {i}", t, f"2026-12-0{1 + i % 3} 10:0{i % 10}:00"))
            c.execute("UPDATE ministry_messages SET thread_id=id WHERE thread_id IS NULL")
    return f


def test_the_junk_is_hidden_not_deleted_and_can_be_brought_back(client):
    _messages(["0", "В больнице нет тест-систем", "нет", "Muamo yuq", "Нужны лекарства"])
    p = client.get("/api/messages/junk").json()
    assert p["messages"] == 3 and p["chats"] == 3 and p["total"] == 5 and ["0", 1] in [list(x) for x in p["samples"]]
    assert client.get("/api/me").json()["messages_unread"] == 5
    r = client.post("/api/messages/clean").json()
    assert r["hidden"] == 3
    shown = client.get("/api/messages").json()
    assert [t["name"] for t in shown["items"]] and len(shown["items"]) == 2 and shown["unread"] == 2 and shown["hidden_chats"] == 3
    assert client.get("/api/me").json()["messages_unread"] == 2                               # the number on the tab is of the real messages
    hid = client.get("/api/messages?hidden=1").json()
    assert sorted(m["text"] for t in hid["items"] for m in t["messages"]) == ["0", "Muamo yuq", "нет"]
    from app.db import connect
    assert connect().execute("SELECT COUNT(*) FROM ministry_messages").fetchone()[0] == 5      # nothing was deleted
    tg = hid["items"][0]["tg_id"]
    assert client.post(f"/api/messages/chat/{tg}/hide", json={"hidden": False}).json()["n"] == 1             # brought back
    assert len(client.get("/api/messages").json()["items"]) == 3
    assert client.post("/api/messages/clean").json()["hidden"] == 1                                         # and the junk again
    assert client.post("/api/messages/chat/900001/hide", json={}).status_code == 200                       # one person by hand
    assert len(client.get("/api/messages").json()["items"]) == 1


def test_export_has_a_row_per_message_with_the_answer_and_follows_the_filters(client):
    import openpyxl
    f = _messages(["Нужны лекарства для детей", "нет", "Просим тест-системы"])
    from app.db import tx
    with tx() as c:
        root = c.execute("SELECT id FROM ministry_messages WHERE tg_id='900000'").fetchone()["id"]
    assert client.post(f"/api/messages/{root}/reply", json={"text": "Направим на этой неделе"}).status_code == 200
    r = client.get("/api/messages/export")
    assert r.status_code == 200 and "soobscheniya_" in r.headers["content-disposition"] and r.headers["content-disposition"].endswith('.xlsx"')
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Сообщения", "Диалоги"]
    rows = [[c.value for c in row] for row in wb["Сообщения"].iter_rows(min_row=4)]
    assert len(rows) == 3 and {x[10] for x in rows} == {"Нужны лекарства для детей", "нет", "Просим тест-системы"}
    mine = next(x for x in rows if x[10] == "Нужны лекарства для детей")
    assert mine[12] == "Направим на этой неделе" and mine[4] == "Больница 1" and mine[7] == "@user0" and mine[8] == "900000"      # the answer is beside the message
    client.post("/api/messages/clean")
    after = openpyxl.load_workbook(io.BytesIO(client.get("/api/messages/export").content))["Сообщения"]
    assert after.max_row == 3 + 2                                                                       # hidden junk is not exported by default
    withh = openpyxl.load_workbook(io.BytesIO(client.get("/api/messages/export?hidden=all").content))["Сообщения"]
    assert withh.max_row == 3 + 3
    assert client.get("/api/messages/export?q=тест-системы").content != r.content and client.get("/api/messages/export?unread=1").status_code == 200
    csv = client.get("/api/messages/export?fmt=csv&hidden=all")
    assert csv.content.startswith(b"\xef\xbb\xbf") and "Нужны лекарства".encode() in csv.content and client.get("/api/messages/export?fmt=exe").status_code == 400
    from test_api import mk_staff
    assert mk_staff(client, "viewer_m", "viewer", [1]).get("/api/messages/export").status_code == 403          # only the super administrator


def test_the_bot_does_not_take_a_number_or_a_no_as_a_message(bot):
    from test_bot import _to_the_last_question
    from app.db import connect
    _to_the_last_question(bot, 702001)
    msg(bot, 702001, "0")                                                                      # the number typed by mistake at the question about the message
    assert "Сообщение для Министерства: нет" in last(702001)
    _to_the_last_question(bot, 702002)
    cb(bot, 702002, "nt:y")
    msg(bot, 702002, "муаммо йук")                                                              # even after «there is a message»
    assert "Сообщение для Министерства: нет" in last(702002)
