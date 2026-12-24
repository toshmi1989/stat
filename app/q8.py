"""The questionnaire of the Ministry, version 8: the beds of the hospital (asked once, then carried over) and 15 daily questions about YESTERDAY, collected by 10:00.

Two kinds of daily questions: a flow («yesterday during the day», 00:00-24:00) and a stock («yesterday at 24:00»). The children are the centre: somatic wards with their reserve beds, surgery, intensive care;
the pregnant women are counted with flu and ARVI only. Nothing that can be calculated is asked. The codes are new wherever the meaning is new, so the figures of the old questionnaire are never mixed with these."""
import re
from datetime import date, timedelta

# code: (code, group, parent, agg, Russian, Uzbek (Cyrillic), short Russian, short Uzbek, what counts ru, what does not count ru, what counts uz, what does not count uz)
Q8 = [
    ("beds_total", "beds", "", "last", "Сколько всего коек в больнице?", "Шифохонада жами нечта ўрин бор?", "Коек всего", "Jami o‘rin",
     "все отделения, взрослые и дети, реанимация тоже", "", "барча бўлимлар, катталар ва болалар, реанимация ҳам", ""),
    ("beds_som", "beds", "beds_total", "last", "Сколько постоянных соматических коек для детей?", "Болалар учун нечта доимий соматик ўрин бор?", "Детские соматические койки", "Bolalar somatik o‘rinlari",
     "постоянные койки детских терапевтических отделений", "резервные, хирургические и реанимационные койки", "болалар терапия бўлимларидаги доимий ўринлар", "захира, хирургия ва реанимация ўринлари"),
    ("beds_surg", "beds", "beds_total", "last", "Сколько хирургических коек для детей?", "Болалар учун нечта хирургия ўрни бор?", "Детские хирургические койки", "Bolalar xirurgiya o‘rinlari",
     "койки детской хирургии", "резервные и реанимационные койки", "болалар хирургиясидаги ўринлар", "захира ва реанимация ўринлари"),
    ("beds_icu", "beds", "beds_total", "last", "Сколько всего реанимационных коек?", "Жами нечта реанимация ўрни бор?", "Реанимационные койки", "Reanimatsiya o‘rinlari",
     "реанимация взрослая и детская", "", "катталар ва болалар реанимацияси", ""),
    ("beds_icu_ch", "beds", "beds_icu", "last", "Сколько из них коек детской реанимации?", "Шундан нечтаси болалар реанимацияси ўрни?", "Детская реанимация: койки", "Bolalar reanimatsiyasi: o‘rin",
     "только реанимационные койки для детей", "", "фақат болалар учун реанимация ўринлари", ""),

    ("visits", "visits", "", "sum", "Сколько всего пациентов обратилось в больницу вчера за сутки?", "Кеча кун давомида шифохонага жами нечта бемор мурожаат қилди?", "Обращения", "Murojaatlar",
     "ВСЕ диагнозы, взрослые и дети", "только грипп: он в следующем вопросе", "БАРЧА ташхислар, катталар ва болалар", "фақат грипп беморлари: улар кейинги саволда"),
    ("visits_flu", "visits", "visits", "sum", "Сколько из них обратились с гриппом или ОРВИ?", "Шулардан нечтаси грипп ёки ОРВИ билан мурожаат қилди?", "Обращения: грипп и ОРВИ", "Murojaat: gripp va ORVI",
     "только грипп и ОРВИ, взрослые и дети", "все другие болезни", "фақат грипп ва ОРВИ, катталар ва болалар", "бошқа касалликлар"),
    ("visits_som", "visits", "visits", "sum", "Сколько из всех обратившихся — дети с соматическими болезнями?", "Жами мурожаат қилганлардан нечтаси соматик касаллиги бор болалар?", "Обращения: дети, соматика", "Murojaat: somatik bolalar",
     "дети до 18 лет с любой нехирургической болезнью, грипп и ОРВИ тоже", "травмы и хирургические болезни", "18 ёшгача болалар, хирургик бўлмаган барча касалликлар, грипп ва ОРВИ ҳам", "травма ва хирургик касалликлар"),

    ("beds_reserve", "children", "", "last", "Сколько резервных коек других отделений было отдано соматическим детям вчера на 24:00?", "Кеча соат 24:00 ҳолатига соматик болалар учун бошқа бўлимлардан нечта захира ўрин ажратилган эди?", "Резервные койки", "Zaxira o‘rinlar",
     "койки, временно взятые у других отделений; если таких нет — 0", "постоянные детские койки", "бошқа бўлимлардан вақтинча берилган ўринлар; бўлмаса — 0", "болаларнинг доимий ўринлари"),
    ("som_new", "children", "", "sum", "Сколько соматических детей поступило в больницу вчера за сутки?", "Кеча кун давомида нечта соматик бола шифохонага янги ётқизилди?", "Поступили дети", "Yotqizilgan bolalar",
     "новые через приёмное отделение, и сразу в реанимацию тоже", "переведённые из другого отделения или другой больницы", "қабул бўлими орқали янги келганлар, тўғридан-тўғри реанимацияга ётқизилганлар ҳам", "бошқа бўлим ёки бошқа шифохонадан ўтказилганлар"),
    ("som_now", "children", "", "last", "Сколько детей лежало на соматических койках вчера в 24:00?", "Кеча соат 24:00 ҳолатига соматик ўринларда нечта бола ётган эди?", "Лежат: соматика", "Yotibdi: somatik",
     "дети на постоянных и на резервных койках", "дети в реанимации: о них спросим дальше", "доимий ва захира ўринларда ётган болалар", "реанимациядаги болалар: улар ҳақида кейин сўраймиз"),
    ("som_severe", "children", "som_now", "last", "Сколько из них в тяжёлом состоянии?", "Шулардан нечтасининг аҳволи оғир?", "Соматика: тяжёлые", "Somatik: og‘ir",
     "только тяжёлые", "крайне тяжёлые: они в следующем вопросе", "фақат оғир", "ўта оғир: улар кейинги саволда"),
    ("som_extreme", "children", "som_now", "last", "Сколько из них крайне тяжёлые, но не в реанимации?", "Шулардан нечтасининг аҳволи ўта оғир, лекин реанимацияда эмас?", "Крайне тяжёлые вне реанимации", "O‘ta og‘ir, reanimatsiyadan tashqarida",
     "крайне тяжёлые дети, которые лежат в соматическом отделении", "тяжёлые и дети в реанимации", "соматик бўлимда ётган ўта оғир болалар", "оғир ва реанимациядаги болалар"),
    ("surg_now", "children", "", "last", "Сколько детей лежало на койках детской хирургии вчера в 24:00?", "Кеча соат 24:00 ҳолатига болалар хирургияси ўринларида нечта бола ётган эди?", "Лежат: хирургия", "Yotibdi: xirurgiya",
     "дети с хирургическими болезнями", "соматические дети на резервных койках", "хирургик касаллиги бор болалар", "захира ўринда ётган соматик болалар"),

    ("icu_now", "icu", "", "last", "Сколько детей лежало в детской реанимации вчера в 24:00?", "Кеча соат 24:00 ҳолатига болалар реанимациясида нечта бола ётган эди?", "Реанимация: дети", "Reanimatsiya: bolalar",
     "все диагнозы", "", "барча ташхислар", ""),
    ("icu_som", "icu", "icu_now", "last", "Сколько из них с соматическими болезнями?", "Шулардан нечтаси соматик касаллик билан?", "Реанимация: соматика", "Reanimatsiya: somatik",
     "любая нехирургическая болезнь, грипп и ОРВИ тоже", "дети после травм и операций", "хирургик бўлмаган барча касалликлар, грипп ва ОРВИ ҳам", "травма ва операциядан кейинги болалар"),

    ("preg_new", "pregnant", "", "sum", "Сколько беременных с гриппом или ОРВИ поступило вчера за сутки?", "Кеча кун давомида грипп ёки ОРВИ билан нечта ҳомиладор шифохонага янги ётқизилди?", "Поступили беременные", "Yotqizilgan homiladorlar",
     "новые через приёмное отделение, только с гриппом или ОРВИ", "поступившие на роды или с другой болезнью, переведённые", "қабул бўлими орқали янги келганлар, фақат грипп ёки ОРВИ билан", "туғиш учун ёки бошқа касаллик билан ётганлар, ўтказилганлар"),
    ("preg_now", "pregnant", "", "last", "Сколько беременных с гриппом или ОРВИ лежало в больнице вчера в 24:00?", "Кеча соат 24:00 ҳолатига грипп ёки ОРВИ билан нечта ҳомиладор шифохонада ётган эди?", "Лежат беременные", "Yotgan homiladorlar",
     "все отделения, реанимация тоже", "беременные без гриппа и ОРВИ", "барча бўлимлар, реанимация ҳам", "грипп ёки ОРВИси йўқ ҳомиладорлар"),
    ("preg_severe", "pregnant", "preg_now", "last", "Сколько из них в тяжёлом состоянии?", "Шулардан нечтасининг аҳволи оғир?", "Беременные: тяжёлые", "Homiladorlar: og‘ir",
     "только тяжёлые", "крайне тяжёлые: они в следующем вопросе", "фақат оғир", "ўта оғир: улар кейинги саволда"),
    ("preg_extreme", "pregnant", "preg_now", "last", "Сколько из них в крайне тяжёлом состоянии?", "Шулардан нечтасининг аҳволи ўта оғир?", "Беременные: крайне тяжёлые", "Homiladorlar: o‘ta og‘ir",
     "только крайне тяжёлые, реанимация тоже", "тяжёлые", "фақат ўта оғир, реанимациядагилар ҳам", "оғир"),
]
CODES = [q[0] for q in Q8]
PASSPORT = [q[0] for q in Q8 if q[1] == "beds"]
FLOW = {q[0] for q in Q8 if q[3] == "sum"}
FRESH = "som_now"                       # a report that has this figure was filled in the new questionnaire

Q8_RULES = [
    ("error", "beds_som + beds_surg + beds_icu <= beds_total", "Детские соматические ({beds_som}), хирургические ({beds_surg}) и реанимационные ({beds_icu}) койки вместе больше, чем всего коек ({beds_total}).",
     "Болалар соматик ({beds_som}), хирургия ({beds_surg}) ва реанимация ({beds_icu}) ўринлари биргаликда жами ўринлардан ({beds_total}) кўп."),
    ("error", "beds_icu_ch <= beds_icu", "Коек детской реанимации ({beds_icu_ch}) больше, чем всех реанимационных ({beds_icu}).", "Болалар реанимацияси ўринлари ({beds_icu_ch}) жами реанимация ўринларидан ({beds_icu}) кўп."),
    ("error", "visits_flu <= visits", "Обращений с гриппом и ОРВИ ({visits_flu}) больше, чем всех обращений ({visits}).", "Грипп ва ОРВИ билан мурожаатлар ({visits_flu}) жами мурожаатлардан ({visits}) кўп."),
    ("error", "visits_som <= visits", "Соматических детей ({visits_som}) больше, чем всех обращений ({visits}).", "Соматик болалар ({visits_som}) жами мурожаатлардан ({visits}) кўп."),
    ("error", "beds_som + beds_surg + beds_icu > beds_total or beds_reserve <= beds_total - beds_som - beds_surg - beds_icu", "Резервных коек ({beds_reserve}) больше, чем коек в остальных отделениях больницы.", "Захира ўринлар ({beds_reserve}) бошқа бўлимлардаги ўринлардан кўп."),
    ("error", "som_severe + som_extreme <= som_now", "Тяжёлых ({som_severe}) и крайне тяжёлых ({som_extreme}) детей вместе больше, чем лежит на соматических койках ({som_now}).",
     "Оғир ({som_severe}) ва ўта оғир ({som_extreme}) болалар биргаликда соматик ўринларда ётганлардан ({som_now}) кўп."),
    ("error", "icu_som <= icu_now", "Соматических детей в реанимации ({icu_som}) больше, чем всех детей в реанимации ({icu_now}).", "Реанимациядаги соматик болалар ({icu_som}) реанимациядаги жами болалардан ({icu_now}) кўп."),
    ("error", "preg_severe + preg_extreme <= preg_now", "Тяжёлых ({preg_severe}) и крайне тяжёлых ({preg_extreme}) беременных вместе больше, чем лежит в больнице ({preg_now}).",
     "Оғир ({preg_severe}) ва ўта оғир ({preg_extreme}) ҳомиладорлар биргаликда ётган ҳомиладорлардан ({preg_now}) кўп."),
    ("warning", "visits < 20 or visits_flu < visits", "Все {visits} обращений — грипп и ОРВИ? В первом вопросе нужны ВСЕ диагнозы.", "Барча {visits} та мурожаат грипп ва ОРВИми? Биринчи саволда БАРЧА ташхислар ёзилади."),
    ("warning", "visits < 20 or visits_flu > 0", "Из {visits} обращений ни одного с гриппом или ОРВИ? Проверьте.", "{visits} та мурожаатдан грипп ёки ОРВИ билан ҳеч ким йўқми? Текширинг."),
    ("warning", "som_now <= beds_som + beds_reserve", "Детей на соматических койках ({som_now}) больше, чем коек (постоянных {beds_som}, резервных {beds_reserve}). Все резервные койки записаны?",
     "Соматик ўринлардаги болалар ({som_now}) ўринлардан кўп (доимий {beds_som}, захира {beds_reserve}). Захира ўринларнинг ҳаммаси ёзилганми?"),
    ("warning", "surg_now <= beds_surg", "Детей в хирургии ({surg_now}) больше, чем хирургических коек ({beds_surg}). Проверьте.", "Хирургиядаги болалар ({surg_now}) хирургия ўринларидан ({beds_surg}) кўп. Текширинг."),
    ("warning", "icu_now <= beds_icu_ch", "Детей в реанимации ({icu_now}) больше, чем коек детской реанимации ({beds_icu_ch}). Проверьте.", "Реанимациядаги болалар ({icu_now}) болалар реанимацияси ўринларидан ({beds_icu_ch}) кўп. Текширинг."),
    ("warning", "som_new <= som_now + icu_som", "Поступило детей ({som_new}) больше, чем лежит к концу суток. Остальных уже выписали или перевели?", "Ётқизилган болалар ({som_new}) кун охирида ётганлардан кўп. Қолганлари чиқиб кетдими?"),
    ("warning", "preg_new <= preg_now", "Поступило беременных ({preg_new}) больше, чем лежит к концу суток ({preg_now}). Остальных уже выписали?", "Ётқизилган ҳомиладорлар ({preg_new}) кун охирида ётганлардан ({preg_now}) кўп. Қолганлари чиқиб кетдими?"),
]

# a question is not asked and counts as 0 when all these answers are 0 (no beds — nobody lies on them); a question «of them» is also 0 when its whole is 0
ZERO = {"visits_som": ["visits"], "som_new": ["beds_som", "beds_reserve", "beds_icu_ch"], "som_now": ["beds_som", "beds_reserve"], "surg_now": ["beds_surg"], "icu_now": ["beds_icu_ch"]}
SETTINGS_V8 = {"deadline_time": "10:00", "deadline_day_offset": "1", "remind_times": "08:30,09:30", "admin_summary_time": "10:15", "admin_overdue_time": "11:00", "q_hints": "1"}
RETURN_REASON = "Анкета обновлена: сводку за этот день нужно заполнить по новым вопросам / Anketa yangilandi: shu kun uchun yangi savollar bo‘yicha to‘ldiring"


def hint(yes: str, no: str) -> str:
    """What counts and what does not, in two lines; the page of the report paints them, the chat shows them as they are."""
    return "\n".join(x for x in ("✅ " + yes if yes else "", "❌ " + no if no else "") if x)


def zero_when(code: str, parent: str, active) -> list[str]:
    """The questions that all have to be 0 for this one to be skipped; [] when it is always asked."""
    need = ZERO.get(code) or ([parent] if parent else [])
    return need if need and all(x in active for x in need) else []


def is_zero(code: str, parent: str, values: dict, active) -> bool:
    need = zero_when(code, parent, active)
    return bool(need) and all(values.get(x) == 0 for x in need)


_WHEN = {"ru": re.compile(r"\bвчера\b", re.I), "uz": re.compile(r"\bkecha\b", re.I)}


def when(text: str, d: str, lang: str, today_: date) -> str:
    """The questions speak about «yesterday»; for an earlier day the date itself stands there."""
    try:
        dd = date.fromisoformat(d)
    except ValueError:
        return text
    return text if dd == today_ - timedelta(days=1) else _WHEN["uz" if lang == "uz" else "ru"].sub(dd.strftime("%d.%m"), text)


def passport(c, facility_id: int, d: str) -> tuple[dict, str]:
    """(the beds of the hospital, the date of the report they come from) when the last report before the date has all of them; else ({}, "")."""
    r = c.execute("SELECT id, report_date FROM reports WHERE facility_id=? AND report_date<? ORDER BY report_date DESC LIMIT 1", (facility_id, d)).fetchone()
    if not r:
        return {}, ""
    v = {x["code"]: x["value"] for x in c.execute("SELECT code, value FROM report_values WHERE report_id=?", (r["id"],)) if x["code"] in PASSPORT}
    return (v, r["report_date"]) if len(v) == len(PASSPORT) else ({}, "")


def derive(v: dict) -> dict:
    """The figures that are calculated, from the totals of one hospital or of a territory (sums first, percentages after: never a mean of percentages)."""
    g = lambda k: v.get(k) or 0
    pct = lambda a, b: round(100 * a / b, 1) if b else None
    beds, kids = g("beds_som") + g("beds_reserve"), g("som_now") + g("icu_som")
    heavy = g("som_severe") + g("som_extreme") + g("icu_som")
    return {"kids_beds": g("beds_som") + g("beds_surg"), "kids_now": g("som_now") + g("surg_now"), "som_beds": beds, "som_total": kids, "som_heavy": heavy, "som_heavy_pct": pct(heavy, kids), "som_load": pct(g("som_now"), beds), "som_load_perm": pct(g("som_now"), g("beds_som")),
            "som_free": max(beds - g("som_now"), 0), "surg_free": max(g("beds_surg") - g("surg_now"), 0), "surg_load": pct(g("surg_now"), g("beds_surg")),
            "icu_load": pct(g("icu_now"), g("beds_icu_ch")), "icu_free": max(g("beds_icu_ch") - g("icu_now"), 0),
            "preg_heavy": g("preg_severe") + g("preg_extreme"), "flu_pct": pct(g("visits_flu"), g("visits")), "som_pct": pct(g("visits_som"), g("visits")), "adm_pct": pct(g("som_new"), g("visits_som"))}
