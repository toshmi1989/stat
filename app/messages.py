"""Messages for the Ministry: what is junk, hiding it, and the export. A message is junk when it says nothing to the Ministry: a number typed by mistake («0», «6»), «нет», «yo‘q»,
«муаммо йук», a single word of thanks. Junk is never deleted: it is hidden, can be looked at and brought back."""
import csv
import io
import re

from .db import audit, now
from .translit import lat

_NEG = re.compile(r"^(muam+o|muamo|xabar|habar|izoh|savol|taklif|ariza|shikoyat|etiroz)?(yo?q|yuq|yuk|yok|yoq)(rahmat|yo)?$")
_NEG_RU = re.compile(r"^(нет|нету|не|ничего|никаких)(сообщений|сообщения|сообщение|замечаний|замечания|проблем|проблемы|вопросов|претензий|жалоб|ничего)?(спасибо|нет)?$")
_NEG_RU2 = re.compile(r"^(сообщений|сообщения|замечаний|проблем|вопросов|жалоб|претензий)(нет|нету|небыло|нет)$")
_FILLERS = {"ok", "okay", "oke", "ок", "окей", "спасибо", "благодарю", "рахмат", "rahmat", "raxmat", "хорошо", "xorosho", "yaxshi", "яхши", "salom", "салом", "привет", "здравствуйте",
            "assalomualaykum", "ассалому алайкум", "тест", "test", "да", "ha", "xa", "ҳа", "ха", "hammasiyaxshi", "всёхорошо", "всехорошо", "norm", "нормально", "normal"}


def _fold(text: str) -> str:
    """The text in lower-case Latin letters and digits only: Uzbek Cyrillic is transliterated, apostrophes, spaces and punctuation are dropped."""
    x = lat(str(text or "")).lower().replace("ё", "е")
    return re.sub(r"[^0-9a-zа-я]+", "", x)


def is_junk(text: str) -> bool:
    """True for a message that has nothing to tell the Ministry (see the module text). Conservative: a sentence with a meaning is never junk."""
    raw = str(text or "").strip()
    if not raw:
        return True
    f = _fold(raw)
    if not re.search(r"[a-zа-я]", f):                      # no letters at all: numbers, dots, dashes, emoji
        return True
    letters = re.sub(r"[^a-zа-я]", "", f)
    if len(letters) <= 2 and len(raw) <= 6:                # «ok», «да», «6к»
        return True
    ru = re.sub(r"[^а-я]", "", raw.lower().replace("ё", "е"))
    if len(raw) <= 40 and (_NEG.match(f) or (ru and (_NEG_RU.match(ru) or _NEG_RU2.match(ru)))):
        return True
    return len(raw) <= 30 and (f in _FILLERS or ru in _FILLERS)


# ---------------------------------------------------------------- hiding
def junk_ids(c) -> list:
    return [r["id"] for r in c.execute("SELECT id, text FROM ministry_messages WHERE direction='in' AND hidden=0") if is_junk(r["text"])]


def preview(c) -> dict:
    """What would be hidden: the number of messages and of chats, and the most frequent texts with their counts."""
    rows = [r for r in c.execute("SELECT id, tg_id, text FROM ministry_messages WHERE direction='in' AND hidden=0") if is_junk(r["text"])]
    texts: dict = {}
    for r in rows:
        k = re.sub(r"\s+", " ", r["text"].strip())[:60]
        texts[k] = texts.get(k, 0) + 1
    total = c.execute("SELECT COUNT(*) FROM ministry_messages WHERE direction='in' AND hidden=0").fetchone()[0]
    return {"messages": len(rows), "chats": len({r["tg_id"] for r in rows}), "total": total, "samples": sorted(texts.items(), key=lambda x: -x[1])[:15]}


def clean(c) -> int:
    ids = junk_ids(c)
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        c.execute(f"UPDATE ministry_messages SET hidden=1, read_at=CASE WHEN read_at='' THEN ? ELSE read_at END WHERE id IN ({','.join('?' * len(part))})", [now()] + part)
    audit(c, "message.clean", "message", "", {"hidden": len(ids)})
    return len(ids)


def set_hidden(c, tg_id: str, hidden: bool) -> int:
    n = c.execute("UPDATE ministry_messages SET hidden=? WHERE tg_id=? AND direction='in'", (1 if hidden else 0, str(tg_id))).rowcount
    audit(c, "message.hide" if hidden else "message.unhide", "message", str(tg_id), {"n": n})
    return n


# ---------------------------------------------------------------- the export
def rows(c, region_id=None, unread: bool = False, hidden: str = "0", q: str = "", d1: str = "", d2: str = "", lang: str = "ru") -> list[dict]:
    """The messages of the people, one row each, with the answer of the Ministry that followed it (the first answer after it in the chat) and who the person is."""
    allm = c.execute("""SELECT m.id, m.tg_id, m.direction, m.text, m.created_at, m.read_at, m.report_date, m.hidden, m.sender, COALESCE(st.name, st.login, '') AS staff_name,
                               f.name_ru AS facility, d.name_ru AS district, r.name_ru AS region, f.name_uz AS facility_uz, d.name_uz AS district_uz, r.name_uz AS region_uz, r.id AS region_id, tu.first_name, tu.last_name, tu.username, tu.phone
                        FROM ministry_messages m JOIN facilities f ON f.id=m.facility_id JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id
                        LEFT JOIN staff st ON st.id=m.staff_id LEFT JOIN tg_users tu ON tu.tg_id=m.tg_id ORDER BY m.tg_id, m.id""").fetchall()
    out, by = [], {}
    for x in allm:
        by.setdefault(x["tg_id"], []).append(x)
    ql = q.strip().lower()
    for tg, msgs in by.items():
        for k, m in enumerate(msgs):
            if m["direction"] != "in":
                continue
            if (hidden == "0" and m["hidden"]) or (hidden == "1" and not m["hidden"]) or (unread and m["read_at"]) or (region_id and m["region_id"] != int(region_id)):
                continue
            day = m["created_at"][:10]
            if (d1 and day < d1) or (d2 and day > d2):
                continue
            who = " ".join(v for v in (m["first_name"], m["last_name"]) if v) or m["sender"] or ""
            ans = next((a for a in msgs[k + 1:] if a["direction"] == "out"), None)
            nxt_in = next((i for i in msgs[k + 1:] if i["direction"] == "in"), None)
            if ans and nxt_in and nxt_in["id"] < ans["id"]:       # the answer belongs to a later message
                ans = None
            nm = (lambda ru, uz: (lat(uz) if lang == "uz" and uz else ru))
            row = {"id": m["id"], "at": m["created_at"], "region": nm(m["region"], m["region_uz"]), "district": nm(m["district"], m["district_uz"]), "facility": nm(m["facility"], m["facility_uz"]), "report_date": m["report_date"], "who": who,
                   "username": ("@" + m["username"]) if m["username"] else "", "tg_id": m["tg_id"], "phone": m["phone"] or "", "text": m["text"], "read": bool(m["read_at"]), "hidden": bool(m["hidden"]),
                   "answer": ans["text"] if ans else "", "answer_at": ans["created_at"] if ans else "", "answer_by": ans["staff_name"] if ans else ""}
            if ql and ql not in " ".join(str(v) for v in row.values()).lower():
                continue
            out.append(row)
    out.sort(key=lambda r: r["id"], reverse=True)
    return out


HEAD = {"ru": ["Дата", "Время", "Область", "Район", "Учреждение", "Отчёт за", "От кого", "Telegram", "Telegram ID", "Телефон", "Сообщение", "Прочитано", "Ответ Министерства", "Дата ответа", "Ответил"],
        "uz": ["Sana", "Vaqt", "Viloyat", "Tuman", "Muassasa", "Hisobot sanasi", "Kimdan", "Telegram", "Telegram ID", "Telefon", "Xabar", "O‘qilgan", "Vazirlik javobi", "Javob sanasi", "Javob bergan"]}


def _cells(r: dict, lang: str) -> list:
    yes = "да" if lang == "ru" else "ha"
    no = "нет" if lang == "ru" else "yo‘q"
    return [r["at"][:10], r["at"][11:16], r["region"], r["district"], r["facility"], r["report_date"], r["who"], r["username"], r["tg_id"], r["phone"], r["text"], yes if r["read"] else no,
            r["answer"], r["answer_at"][:16].replace("T", " "), r["answer_by"]]


def csv_bytes(data: list, lang: str = "ru") -> bytes:
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(HEAD[lang])
    for r in data:
        w.writerow(_cells(r, lang))
    return ("﻿" + out.getvalue()).encode("utf-8")


def xlsx(data: list, lang: str = "ru", title: str = "") -> bytes:
    """Two sheets: every message in a row (with the answer next to it) and the chats (one row per person: how many messages, the first and the last one)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    lang = "uz" if lang == "uz" else "ru"
    thin = Side(style="thin", color="BBBBBB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    head = PatternFill("solid", fgColor="DCE6F1")
    wb = Workbook()
    ws = wb.active
    ws.title = "Xabarlar" if lang == "uz" else "Сообщения"
    ws.append([title or ("Vazirlikka xabarlar" if lang == "uz" else "Сообщения для Министерства")])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(HEAD[lang])
    for j in range(1, len(HEAD[lang]) + 1):
        c = ws.cell(row=3, column=j)
        c.font, c.fill, c.border, c.alignment = Font(bold=True), head, border, Alignment(wrap_text=True, vertical="center", horizontal="center")
    for r in data:
        ws.append(_cells(r, lang))
    widths = [11, 7, 20, 18, 30, 11, 22, 16, 13, 15, 60, 10, 50, 16, 16]
    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    for row in ws.iter_rows(min_row=4, max_row=ws.max_row):
        for c in row:
            c.border, c.alignment = border, Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A4"
    ws.auto_filter.ref = f"A3:{get_column_letter(len(HEAD[lang]))}{max(ws.max_row, 3)}"
    ws.row_dimensions[3].height = 32
    # the chats
    ws2 = wb.create_sheet("Suhbatlar" if lang == "uz" else "Диалоги")
    h2 = ["Kimdan", "Telegram", "Telegram ID", "Telefon", "Viloyat", "Muassasa", "Xabarlar soni", "Birinchisi", "Oxirgisi", "Oxirgi xabar matni", "Javob berilgan"] if lang == "uz" else \
         ["От кого", "Telegram", "Telegram ID", "Телефон", "Область", "Учреждение", "Сообщений", "Первое", "Последнее", "Текст последнего", "Есть ответ"]
    ws2.append(h2)
    for j in range(1, len(h2) + 1):
        c = ws2.cell(row=1, column=j)
        c.font, c.fill, c.border, c.alignment = Font(bold=True), head, border, Alignment(wrap_text=True, vertical="center", horizontal="center")
    chats: dict = {}
    for r in sorted(data, key=lambda x: x["id"]):
        ch = chats.setdefault(r["tg_id"], {"who": r["who"], "username": r["username"], "tg_id": r["tg_id"], "phone": r["phone"], "region": r["region"], "facility": r["facility"], "n": 0, "first": r["at"], "last": r["at"], "text": "", "answered": False})
        ch["n"] += 1
        ch["last"], ch["text"], ch["region"], ch["facility"] = r["at"], r["text"], r["region"], r["facility"]
        ch["answered"] = ch["answered"] or bool(r["answer"])
    for ch in sorted(chats.values(), key=lambda x: x["last"], reverse=True):
        ws2.append([ch["who"], ch["username"], ch["tg_id"], ch["phone"], ch["region"], ch["facility"], ch["n"], ch["first"][:16].replace("T", " "), ch["last"][:16].replace("T", " "), ch["text"],
                    ("ha" if lang == "uz" else "да") if ch["answered"] else ("yo‘q" if lang == "uz" else "нет")])
    for j, w in enumerate([24, 16, 13, 15, 20, 30, 11, 16, 16, 60, 10], 1):
        ws2.column_dimensions[get_column_letter(j)].width = w
    for row in ws2.iter_rows(min_row=2, max_row=ws2.max_row):
        for c in row:
            c.border, c.alignment = border, Alignment(wrap_text=True, vertical="top")
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:{get_column_letter(len(h2))}{max(ws2.max_row, 1)}"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
