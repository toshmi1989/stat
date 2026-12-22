"""The report for the leadership in Word: built from the current figures in the form of the monthly report of the Ministry, on its template."""
import io
import zipfile
from datetime import timedelta
from xml.etree import ElementTree

from conftest import make_facility, put_report

SU = {"id": 1, "role": "super_admin", "regions": None}
BASE = dict(visits=100, visits_flu_amb=5, beds_flu=60, beds_total=120, beds_vacant=10, extreme=0, severe=0, moderate=0, severe_children=0, moderate_children=0, moderate_pregnant=0,
            visits_inp_pregnant=0, visits_inp_children=0)


def fill(d1, d2):
    """Three facilities in the first region, a hospital that treats more than twice as many patients as it has beds; the ambulance of two regions."""
    from app import ems
    from app.db import tx
    fs = [make_facility(1, fac=f"Больница {i}") for i in range(3)]
    day = d1 - timedelta(days=10)
    while day <= d2:
        inp = 3 if day < d1 else 6                                                          # the visits double against the days before: a growth
        for i, f in enumerate(fs):
            over = i == 0 and day == d2
            put_report(f, day.isoformat(), visits_flu=inp + 5, visits_flu_inp=inp, beds_occupied=45 if over else 20, **{**BASE, "beds_flu": 20 if over else 60, "extreme": 2 if over else 0})
        day += timedelta(days=1)
    day = d2 - timedelta(days=13)
    with tx() as c:
        while day <= d2:
            k = (day - (d2 - timedelta(days=13))).days
            ems.save_report(c, 1, day.isoformat(), {"ems_calls": 1000, "ems_orvi": 300, "ems_orvi_children": 150, "ems_orvi_pregnant": 0, "ems_hosp": 40 + 10 * k, "ems_hosp_children": 0, "ems_hosp_pregnant": 0})      # grows 4 times: 70 a day in the first days of the 12, 160 in the last
            ems.save_report(c, 2, day.isoformat(), {"ems_calls": 800, "ems_orvi": 200, "ems_orvi_children": 80, "ems_orvi_pregnant": 0, "ems_hosp": 80, "ems_hosp_children": 0, "ems_hosp_pregnant": 0})                 # does not grow
            day += timedelta(days=1)
    return fs


def test_the_report_is_written_from_the_highest_values(client):
    from app import report_doc
    from app.db import connect, today
    d2 = today() - timedelta(days=2)
    d1 = d2 - timedelta(days=9)
    fill(d1, d2)
    text = "\n".join(report_doc.paragraphs(connect(), SU, d1.isoformat(), d2.isoformat()))
    assert "Охирги **10 кунда" in text and "фоизга** ошган" in text                              # the visits against the same days before
    assert "Шу даврда Тез тиббий ёрдамга" in text and "(**28\u00a0фоизи**)" in text and "(**46\u00a0фоизи**)" in text and "18\u00a0мингта" in text   # 5 000 of 18 000 calls in the 10 days, 2 300 of them children
    assert "**Биринчидан**, охирги 12 кунда тез ёрдам орқали кунлик госпитализация" in text
    assert "**Қорақалпоғистонда**" in text and "2,3\u00a0баробарга ошган (**70\u00a0нафардан 160\u00a0нафарга**)" in text                           # only the region that has grown is named; the one that has not is not
    assert "Фарғона" not in text and "Андижонда" not in text
    assert "**Иккинчидан**" in text and "Мисол учун" in text and "«Больница 0»" in text and "**20\u00a0та** ўрин ажратилган, лекин **45\u00a0нафар**" in text
    assert "**2\u00a0нафар ўта оғир**" in text and "**Учинчидан**" in text


def test_the_docx_is_on_the_template_and_the_api_sends_it(client):
    from app.db import today
    d2 = today() - timedelta(days=2)
    d1 = d2 - timedelta(days=9)
    assert client.get(f"/api/report.docx?d1={d1}&d2={d2}").status_code == 422                 # nothing to write about
    fill(d1, d2)
    r = client.get(f"/api/report.docx?d1={d1}&d2={d2}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.wordprocessingml") and "hisobot_" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    doc = z.read("word/document.xml").decode("utf8")
    assert "{{BODY}}" not in doc and 'w:left="1701"' in doc and 'w:firstLine="567"' in doc and 'w:val="uz-Cyrl-UZ"' in doc      # the page and the paragraphs are those of the template
    ElementTree.fromstring(doc)                                                               # well-formed
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paras = ElementTree.fromstring(doc).findall(".//w:p", ns)
    assert len(paras) >= 6 and any(p.find(".//w:b", ns) is not None for p in paras)           # the figures are in bold
    assert "Muminov" not in z.read("docProps/core.xml").decode("utf8")                        # nothing of the author of the template
