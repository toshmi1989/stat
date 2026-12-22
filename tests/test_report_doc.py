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


def test_early_days_with_few_reports_and_the_hospitalised_without_data_do_not_distort_the_shares(client):
    """The network joins in the first days (few reports) and the question about the hospitalised is newer than the visits: the share is counted only where both figures are there."""
    from app import report_doc
    from app.db import connect, today
    d2 = today() - timedelta(days=2)
    fs = [make_facility(1, fac=f"Больница {i}") for i in range(5)]
    day = d2 - timedelta(days=11)
    while day <= d2:
        k = (day - (d2 - timedelta(days=11))).days
        for i, f in enumerate(fs):
            if k < 3 and i > 0:
                continue                                                                      # the first three days: one facility of five
            if k < 8:
                put_report(f, day.isoformat(), visits_flu=10, visits_flu_inp=0, **{**BASE, "visits_flu_amb": 10})
            else:
                put_report(f, day.isoformat(), visits_flu=10, visits_flu_inp=5, **{**BASE, "visits_flu_amb": 5, "visits_inp_pregnant": 1, "visits_inp_children": 3})
        day += timedelta(days=1)
    c = connect()
    c.execute("DELETE FROM report_values WHERE code IN ('visits_flu_inp','visits_inp_children','visits_inp_pregnant') AND report_id IN (SELECT id FROM reports WHERE report_date < ?)", ((d2 - timedelta(days=3)).isoformat(),))
    c.commit()                                                                                # the days before the question about the hospitalised was asked have no such figures
    ps = report_doc.paragraphs(c, SU, (d2 - timedelta(days=11)).isoformat(), d2.isoformat())
    text = "\n".join(ps)
    assert "Охирги **9 кунда" in text and "етарли тўлиқликда" in text                         # the three thin days are left out and the reader is told
    assert "**50\u00a0фоизи**" in text and "**100\u00a0нафари**" in text                     # 100 of 200 visits in the four days that have both figures
    assert "**60\u00a0фоизини (60\u00a0нафар)** ёш болалар" in text                          # 60 of 100 hospitalised are children
    assert "Маълумотлар тўлиқлиги" in text and "**5\u00a0та** муассасадан **5\u00a0таси" in text


def test_a_facility_without_reports_is_named_and_latin_names_are_written_in_cyrillic(client):
    from app import report_doc
    from app.db import connect, today
    d2 = today() - timedelta(days=2)
    d1 = d2 - timedelta(days=9)
    fill(d1, d2)
    make_facility(1, fac="Xovos tuman tibbiyot birlashmasi")
    text = "\n".join(report_doc.paragraphs(connect(), SU, d1.isoformat(), d2.isoformat()))
    assert "**1\u00a0та** муассаса ҳисобот топширмаган («Ховос туман тиббиёт бирлашмаси»)" in text
    assert "**Хулоса:**" in text and "1\u00a0та муассаса ҳисобот бермаган" in text
    assert report_doc.cyr("Andijon Viloyati Yuqumli kasalliklar shifoxonasi") == "Андижон Вилояти Юқумли касалликлар шифохонаси"
    assert report_doc.cyr("Eski o‘rin sho‘ba") == "Эски ўрин шўба" and report_doc.cyr("Больница 1") == "Больница 1"
