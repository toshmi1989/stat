#!/usr/bin/env python3
"""Audit of the figures: are the numbers and percentages of the panel exact?

Run it on the server with the real database (it works on a COPY, the live file is only read):

    cd /opt/platform/projects/flu            # the folder that holds the code (app/ and tools/)
    python3 tools/audit.py --db data/flu.db            # the latest day with reports, a window of 7 days
    python3 tools/audit.py --db data/flu.db --date 2026-12-11 --days 14 --out audit.txt

What it checks (OK / WARN / FAIL for every line, the exit code is 1 when there is a FAIL):
  A. The data as the facilities entered it: parts larger than the whole, «amb + inpatients ≠ flu», severity larger than the patients in hospital, the reports that break the rules of
     the system today, empty required answers, figures that jump 10 times against the facility's own days, a report copied from the day before.
  B. The arithmetic of the panel against an independent recount straight from the tables: totals, every region, the facilities of a region, every day, the series of the charts,
     the occupancy %, the free beds, the export, the number of facilities that reported.
  C. The growth percentages of the alerts: the same percentage counted only over the facilities that reported on ALL the days of both windows (when the share of the facilities
     that reported changes from day to day, the plain total «grows» or «falls» although nothing happened in the hospitals).
  D. The forecast: no empty, negative or infinite numbers.
Nothing is changed in the database."""
import argparse
import math
import os
import shutil
import sqlite3
import sys
import tempfile
from collections import defaultdict
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEVELS = {"OK": 0, "INFO": 0, "WARN": 1, "FAIL": 2, "ERROR": 2}
lines: list[tuple[str, str, str]] = []                     # (level, section, text)
section = ["?"]


def say(level: str, text: str) -> None:
    lines.append((level, section[0], text))


def head(name: str) -> None:
    section[0] = name[0]
    lines.append(("HEAD", name[0], name))


def examples(items, n):
    items = list(items)
    return "; ".join(str(x) for x in items[:n]) + (f"; … (всего {len(items)})" if len(items) > n else "")


def copy_db(src: str, dst_dir: str) -> str:
    """A consistent copy of the live database (the backup API takes the write-ahead log into account)."""
    dst = os.path.join(dst_dir, "flu.db")
    a = sqlite3.connect(f"file:{os.path.abspath(src)}?mode=ro", uri=True)
    b = sqlite3.connect(dst)
    a.backup(b)
    a.close(); b.close()
    return dst


def main() -> int:
    ap = argparse.ArgumentParser(description="Аудит цифр панели на копии базы")
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "flu.db"), help="путь к flu.db (рабочая база не меняется, проверка идёт по копии)")
    ap.add_argument("--date", default="", help="последний день окна (по умолчанию — последний день с отчётами)")
    ap.add_argument("--days", type=int, default=7, help="длина окна, дней (по умолчанию 7)")
    ap.add_argument("--examples", type=int, default=5, help="сколько примеров показывать у замечания")
    ap.add_argument("--out", default="", help="записать отчёт ещё и в файл")
    args = ap.parse_args()
    if not os.path.exists(args.db):
        print("Нет файла базы:", args.db); return 2
    tmp = tempfile.mkdtemp(prefix="flu-audit-")
    try:
        copy_db(args.db, tmp)
        os.environ["DATA_DIR"] = tmp
        sys.path.insert(0, ROOT)
        run(args)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return report(args)


# ---------------------------------------------------------------------------------------------------------------- the checks
def run(args) -> None:
    try:
        from app import forecast, rules, stats
    except ModuleNotFoundError as e:
        print(f"Не хватает пакета «{e.name}»: запустите скрипт интерпретатором, в котором работает сервис (его виртуальное окружение или контейнер), а не системным python3.")
        raise SystemExit(2)
    try:
        from app import exports
    except ModuleNotFoundError:
        exports = None                                       # no openpyxl in this interpreter: only the check of the export is skipped
    from app.db import connect
    c = connect()
    U = {"id": 1, "role": "super_admin", "regions": None}
    N = args.examples
    last = args.date or (c.execute("SELECT MAX(report_date) d FROM reports").fetchone()["d"] or "")
    if not last:
        say("FAIL", "В базе нет ни одного отчёта"); return
    d2 = last
    d1 = (date.fromisoformat(d2) - timedelta(days=args.days - 1)).isoformat()
    say("INFO", f"Окно: {d1} … {d2} ({args.days} дн.); последний день: {d2}")
    inds = {r["code"]: r for r in c.execute("SELECT * FROM indicators")}
    active = [k for k, r in inds.items() if r["active"]]
    names = {r["id"]: r["name_ru"] for r in c.execute("SELECT id, name_ru FROM facilities")}
    where = {r["id"]: (r["did"], r["rid"]) for r in c.execute("SELECT f.id, d.id did, d.region_id rid FROM facilities f JOIN districts d ON d.id=f.district_id")}
    rname = {r["id"]: r["name_ru"] for r in c.execute("SELECT id, name_ru FROM regions")}
    visible = {r["id"] for r in c.execute("SELECT f.id FROM facilities f JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id WHERE f.active=1 AND d.active=1 AND r.active=1")}

    def raw(a, b, only=None):
        """{fid: {code: {date: value}}} straight from the tables, for the facilities the panel shows."""
        out: dict = defaultdict(lambda: defaultdict(dict))
        for r in c.execute("SELECT rep.facility_id fid, rep.report_date dt, v.code, v.value FROM reports rep JOIN report_values v ON v.report_id=rep.id WHERE rep.report_date BETWEEN ? AND ?", (a, b)):
            if r["fid"] in visible and (only is None or r["fid"] in only):
                out[r["fid"]][r["code"]][r["dt"]] = r["value"]
        return out

    def total_of(per, fids=None):
        """The panel's rule: a flow is the sum of the days, a state is the latest day of the facility, a maximum is the maximum."""
        tot: dict = defaultdict(float)
        for fid, codes in per.items():
            if fids is not None and fid not in fids:
                continue
            for code, days in codes.items():
                agg = (inds.get(code) or {"agg": "sum"})["agg"]
                tot[code] += sum(days.values()) if agg == "sum" else max(days.values()) if agg == "max" else days[max(days)]
            if "beds_occupied" in codes and "beds_flu" in codes:                 # the load = the patients ÷ the beds of the facilities that answered about the patients
                tot["beds_flu_occ"] += codes["beds_flu"][max(codes["beds_flu"])]
        return tot

    # ---------------- A. the data as entered
    head("A. Данные, как их ввели учреждения")
    try:
        per = raw(d1, d2)
        reports = c.execute("SELECT rep.id, rep.facility_id fid, rep.report_date dt FROM reports rep WHERE rep.report_date BETWEEN ? AND ?", (d1, d2)).fetchall()
        say("INFO", f"Отчётов в окне: {len(reports)}, учреждений с отчётами: {len(per)} из {len(visible)} активных")
        hidden = [r for r in reports if r["fid"] not in visible]
        say("WARN" if hidden else "OK", f"Отчёты неактивных учреждений (в итоги не входят): {len(hidden)}")
        vals_by_report = defaultdict(dict)
        for r in c.execute("SELECT rep.id rid, v.code, v.value FROM reports rep JOIN report_values v ON v.report_id=rep.id WHERE rep.report_date BETWEEN ? AND ?", (d1, d2)):
            vals_by_report[r["rid"]][r["code"]] = r["value"]
        bad: dict = defaultdict(list)
        pairs = [(k, r["parent_code"]) for k, r in inds.items() if r["parent_code"] and r["active"]]
        for rep in reports:
            v = vals_by_report.get(rep["id"], {})
            who = f"{names.get(rep['fid'], rep['fid'])} {rep['dt']}"
            for ch, pa in pairs:
                if ch in v and pa in v and v[ch] > v[pa]:
                    bad[f"«из них» больше целого: {ch} > {pa}"].append(f"{who} ({v[ch]} > {v[pa]})")
            for a_, b_ in (("beds_flu", "beds_total"), ("visits_flu", "visits"), ("beds_vacant", "beds_flu")):
                if (a_, b_) not in pairs and a_ in v and b_ in v and v[a_] > v[b_]:
                    bad[f"{a_} > {b_}"].append(f"{who} ({v[a_]} > {v[b_]})")
            if all(k in v for k in ("visits_flu", "visits_flu_amb", "visits_flu_inp")) and v["visits_flu_amb"] + v["visits_flu_inp"] != v["visits_flu"]:
                bad["амбулаторные + в стационар ≠ всех с гриппом"].append(f"{who} ({v['visits_flu_amb']}+{v['visits_flu_inp']}≠{v['visits_flu']})")
            sev = [v[k] for k in ("extreme", "severe", "moderate") if k in v]
            if len(sev) == 3 and "beds_occupied" in v and sum(sev) > v["beds_occupied"]:
                bad["тяжесть: сумма больше числа лежащих в стационаре"].append(f"{who} ({sum(sev)} > {v['beds_occupied']})")
            if "beds_occupied" in v and v.get("beds_flu") and v["beds_occupied"] > 1.5 * v["beds_flu"]:
                bad["перегруз > 150% (проверьте, не опечатка ли)"].append(f"{who} ({v['beds_occupied']} на {v['beds_flu']})")
            miss = [k for k in active if inds[k]["required"] and k not in v]
            if miss:
                bad["пустые обязательные ответы"].append(f"{who}: {', '.join(miss[:4])}")
            err = rules.validate(c, v, "ru", None, None, partial=True)["errors"]
            if err:
                bad["отчёт нарушает правила системы"].append(f"{who}: {err[0][:90]}")
        if not bad:
            say("OK", "Противоречий внутри отчётов нет (части ≤ целого, сумма по тяжести, правила системы, обязательные ответы)")
        for k, v in sorted(bad.items(), key=lambda kv: -len(kv[1])):
            say("FAIL" if "правила" in k or "больше" in k or "≠" in k or "> " in k and "150" not in k else "WARN", f"{k}: {len(v)} отч. Примеры: {examples(v, N)}")
        # a report copied from the day before, a figure that jumps 10 times against the facility's own days
        far = (date.fromisoformat(d1) - timedelta(days=14)).isoformat()
        hist = raw(far, d2)
        same, jump = [], []
        for fid, codes in hist.items():
            dates = sorted({dt for days in codes.values() for dt in days})
            seq = []
            for dt in dates:
                seq.append(tuple(sorted((code, days[dt]) for code, days in codes.items() if dt in days and code in active)))
            run_len = 1
            for i in range(1, len(seq)):
                run_len = run_len + 1 if seq[i] == seq[i - 1] and len(seq[i]) >= 10 else 1
                if run_len == 4:
                    same.append(f"{names[fid]} (с {dates[i - 3]})"); break
            for code in ("visits", "visits_flu", "beds_occupied", "beds_total"):
                days = codes.get(code, {})
                if len(days) >= 4 and d2 >= max(days) >= d1:
                    cur = days[max(days)]; others = sorted(v for dt, v in days.items() if dt != max(days)); med = others[len(others) // 2]
                    if med >= 5 and (cur >= 10 * med or (cur > 0 and cur * 10 <= med)) and abs(cur - med) >= 30:
                        jump.append(f"{names[fid]} {code}: {cur} при обычных ~{med}")
        say("WARN" if same else "OK", f"Полностью одинаковые отчёты 4 дня подряд (возможно, копируют вчерашний): {len(same)}" + (f". Примеры: {examples(same, N)}" if same else ""))
        say("WARN" if jump else "OK", f"Скачки в 10 раз к обычным значениям учреждения: {len(jump)}" + (f". Примеры: {examples(jump, N)}" if jump else ""))
    except Exception as e:  # noqa: BLE001
        say("ERROR", f"Раздел A не выполнен: {e!r}")

    # ---------------- B. the arithmetic of the panel against an independent recount
    head("B. Арифметика панели против независимого пересчёта")
    try:
        def compare(a, b, label, tolerance=1e-9):
            per_ = raw(a, b)
            tot = total_of(per_)
            k = stats.kpis(c, U, a, b)
            t = k["totals"]
            diffs = [f"{code}: панель {t.get(code)} / пересчёт {round(v, 4):g}" for code, v in tot.items() if abs((t.get(code) or 0) - v) > tolerance]
            say("FAIL" if diffs else "OK", f"{label}: итоги по {len(tot)} показателям " + ("расходятся: " + examples(diffs, N) if diffs else "совпадают"))
            n_rep = len(per_)
            say("FAIL" if t.get("reported") != n_rep else "OK", f"{label}: «сдали» {t.get('reported')} (в базе {n_rep})")
            say("FAIL" if k["not_reported"] < 0 or k["not_reported"] != k["facilities"] - k["reported"] and k["facilities"] >= k["reported"] else "OK",
                f"{label}: учреждений {k['facilities']}, сдали {k['reported']}, не сдали {k['not_reported']}")
            if tot.get("beds_flu_occ"):
                occ = round(100 * tot["beds_occupied"] / tot["beds_flu_occ"], 1)
                say("FAIL" if t.get("occupancy") != occ else "OK", f"{label}: загрузка коек: панель {t.get('occupancy')}% / пересчёт {occ}% ({tot['beds_occupied']:g} из {tot['beds_flu_occ']:g} коек учреждений, ответивших о больных; всего коек для гриппа {tot['beds_flu']:g})")
                free = tot.get("beds_vacant") if "beds_vacant" in tot else max(tot["beds_flu_occ"] - tot["beds_occupied"], 0)
                say("FAIL" if t.get("beds_free") != free else "OK", f"{label}: свободные койки: панель {t.get('beds_free')} / пересчёт {free:g}")
            # regions
            rt = stats.regions_table(c, U, a, b)["rows"]
            reg_bad, occ_bad, sums = [], [], defaultdict(float)
            for r in rt:
                fids = {f for f in per_ if where[f][1] == r["id"]}
                tr = total_of(per_, fids)
                for code, v in tr.items():
                    sums[code] += v
                    if abs((r["values"].get(code) or 0) - v) > tolerance:
                        reg_bad.append(f"{r['name']} {code}: {r['values'].get(code)} / {round(v, 4):g}")
                if tr.get("beds_flu_occ"):
                    o = round(100 * tr["beds_occupied"] / tr["beds_flu_occ"], 1)
                    if r["values"].get("occupancy") != o:
                        occ_bad.append(f"{r['name']}: {r['values'].get('occupancy')}% / {o}%")
                if r["reported"] != len(fids):
                    reg_bad.append(f"{r['name']}: сдали {r['reported']} / {len(fids)}")
            say("FAIL" if reg_bad else "OK", f"{label}: таблица «Регионы» ({len(rt)} строк) " + ("расходится: " + examples(reg_bad, N) if reg_bad else "совпадает с пересчётом"))
            say("FAIL" if occ_bad else "OK", f"{label}: загрузка по регионам " + ("расходится: " + examples(occ_bad, N) if occ_bad else "совпадает"))
            drift = [f"{code}: регионы дают {round(v, 4):g}, итог {t.get(code)}" for code, v in sums.items() if abs((t.get(code) or 0) - v) > tolerance]
            say("FAIL" if drift else "OK", f"{label}: сумма по регионам = общему итогу" + (": " + examples(drift, N) if drift else ""))
            # the facilities of every region add up to the region
            fac_bad = []
            for r in rt:
                rf = stats.regions_table(c, U, a, b, "rfac", r["id"])["rows"]
                for code in ("visits", "visits_flu", "beds_total", "beds_flu", "beds_occupied", "disch"):
                    s = sum(x["values"].get(code, 0) for x in rf)
                    if code in r["values"] and abs(s - r["values"][code]) > tolerance:
                        fac_bad.append(f"{r['name']} {code}: учреждения {s} / регион {r['values'][code]}")
            say("FAIL" if fac_bad else "OK", f"{label}: учреждения региона в сумме дают регион" + (": " + examples(fac_bad, N) if fac_bad else ""))
            bb = stats.bed_balance(c, U, a, b)["rows"]
            bb_bad = [x["name"] for x in bb if any(r["id"] == x["id"] and (r["values"].get("beds_occupied", 0) != x["occupied"] or r["values"].get("beds_flu", 0) != x["beds_flu"]) for r in rt)]
            say("FAIL" if bb_bad else "OK", f"{label}: «Баланс коек» совпадает с таблицей регионов" + (f" — нет: {examples(bb_bad, N)}" if bb_bad else ""))

        compare(d2, d2, "День")
        compare(d1, d2, "Окно")

        # every day: totals of the day and the series that the charts draw
        day_bad = []
        tot_days = stats.daily_totals(c, U, d1, d2)
        for dt in stats.daterange(d1, d2):
            per_ = raw(dt, dt)
            rawt = total_of(per_)
            t = tot_days.get(dt)
            if not per_:
                if t:
                    day_bad.append(f"{dt}: в базе пусто, панель показывает данные")
                continue
            if t is None or t["n"] != len(per_):
                day_bad.append(f"{dt}: сдали {t and t['n']} / {len(per_)}"); continue
            for code, v in rawt.items():
                if abs((t.get(code) or 0) - v) > 1e-9:
                    day_bad.append(f"{dt} {code}: {t.get(code)} / {v:g}")
        say("FAIL" if day_bad else "OK", f"Итоги каждого дня окна ({args.days}) " + ("расходятся: " + examples(day_bad, N) if day_bad else "совпадают с пересчётом"))
        dyn = stats.dynamics(c, U, d1, d2, ["visits_flu", "beds_occupied", "disch"])
        dyn_bad = [f"{s['metric']} {dt}" for s in dyn["series"] for dt, p in zip(dyn["dates"], s["points"]) if p != (tot_days.get(dt) or {}).get(s["metric"])]
        say("FAIL" if dyn_bad else "OK", "Ряды графика «Динамика» = итогам дней" + (": " + examples(dyn_bad, N) if dyn_bad else ""))
        hd = stats.hosp_disch(c, U, d1, d2)["rows"]
        hd_bad = [r["date"] for r in hd if r["hosp"] is not None and r["hosp"] != (tot_days.get(r["date"]) or {}).get("visits_flu_inp")]
        say("FAIL" if hd_bad else "OK", "«Поступили и выписаны» = итогам дней" + (": " + examples(hd_bad, N) if hd_bad else ""))
        # the export
        if exports is None:
            say("INFO", "Проверка выгрузки пропущена: в этом интерпретаторе нет openpyxl")
            raise StopIteration
        b = exports.build(c, U, d1, d2)
        k = stats.kpis(c, U, d1, d2)["totals"]
        ex_bad = [f"{code}: выгрузка {v} / панель {k.get(code)}" for code, v in b["total"].items() if code not in ("occupancy", "reported", "beds_free") and v is not None and abs((k.get(code) or 0) - v) > 1e-9]
        say("FAIL" if ex_bad else "OK", "Итоговая строка выгрузки = итогам панели" + (": " + examples(ex_bad, N) if ex_bad else ""))
        say("FAIL" if b["total"].get("occupancy") != k.get("occupancy") else "OK", f"Загрузка в выгрузке {b['total'].get('occupancy')}% / на панели {k.get('occupancy')}%")
        # reports of inactive facilities or of days outside the window do not leak into the totals
        leak = c.execute("SELECT COUNT(*) n FROM reports rep JOIN facilities f ON f.id=rep.facility_id WHERE f.active=0 AND rep.report_date BETWEEN ? AND ?", (d1, d2)).fetchone()["n"]
        say("INFO", f"Отчётов неактивных учреждений в окне (не входят в итоги): {leak}")
    except StopIteration:
        pass
    except Exception as e:  # noqa: BLE001
        import traceback
        say("ERROR", f"Раздел B не выполнен: {e!r} {traceback.format_exc().splitlines()[-3].strip()}")

    # ---------------- C. growth percentages
    head("C. Проценты роста в предупреждениях и покрытие")
    try:
        from app.db import all_settings
        gref = forecast.last_complete_day(date.fromisoformat(d2), all_settings(c))
        say("INFO", f"Рост в предупреждениях считается по последнему полному дню: {gref.isoformat()}" + (" (сегодняшний день ещё не закрыт сроком сдачи)" if gref.isoformat() != d2 else ""))
        mism, plain_wrong = [], []
        checks = (("visits", "sum"), ("severe", "mean"), ("extreme", "mean"), ("visits_flu_inp", "sum"))
        for rid in rname:
            tot = stats.daily_totals(c, U, (gref - timedelta(days=forecast.WINDOW)).isoformat(), gref.isoformat(), rid)
            if not tot:
                continue
            days = [(gref - timedelta(days=i)).isoformat() for i in range(6)]
            per6 = raw(days[-1], days[0], {f for f in visible if where[f][1] == rid})
            for code, mode in checks:
                if code not in active:
                    continue
                full = [f for f, codes in per6.items() if len(codes.get(code, {})) == 6 and all(d in codes[code] for d in days)]
                g_app, a_, b_ = forecast._growth_like(c, U, rid, code, gref, mode)
                if len(full) < min(forecast.MIN_FAC, max(sum(1 for f in visible if where[f][1] == rid), 1)):
                    if g_app is not None:
                        mism.append(f"{rname[rid]}, {code}: мало учреждений с полным набором дней, а панель считает {g_app}%")
                    continue
                dsum = {d: sum(per6[f][code][d] for f in full) for d in days}
                last3, prev3 = [dsum[d] for d in days[:3]], [dsum[d] for d in days[3:]]
                fa, fb = (sum(prev3), sum(last3)) if mode == "sum" else (sum(prev3) / 3, sum(last3) / 3)
                like = None if fa == 0 else round(100 * (fb - fa) / fa, 1)
                if (like is None) != (g_app is None) or (like is not None and abs(like - g_app) > 0.11):
                    mism.append(f"{rname[rid]}, {code}: панель {g_app}% / пересчёт {like}%")
                plain, _, _ = forecast._growth(tot, code, gref, mode)           # the way it used to be counted: the plain totals of the days
                if plain is not None and like is not None and abs(plain - like) >= 15:
                    plain_wrong.append(f"{rname[rid]}, {code}: по общим итогам было бы {plain:+g}%, по учреждениям с полным набором дней {like:+g}%")
        say("FAIL" if mism else "OK", "Проценты роста в предупреждениях = независимому пересчёту по учреждениям, сдавшим все 6 дней" + (f": {examples(mism, N)}" if mism else ""))
        say("INFO", f"Простой подсчёт по общим итогам дней ошибся бы на 15+ п.п. в {len(plain_wrong)} случаях (ложные тревоги/пропущенные): {examples(plain_wrong, N)}" if plain_wrong else "Простой подсчёт по общим итогам дней и подсчёт по учреждениям с полным набором дней не расходятся")
        al = forecast.alerts(c, U, d2)
        lv = defaultdict(int)
        for x in al:
            lv[x["level"]] += 1
        say("INFO", f"Предупреждений сейчас: {len(al)} ({', '.join(f'{k}: {v}' for k, v in lv.items())})")
    except Exception as e:  # noqa: BLE001
        import traceback
        say("ERROR", f"Раздел C не выполнен: {e!r} {traceback.format_exc().splitlines()[-3].strip()}")

    # ---------------- D. the forecast
    head("D. Прогноз")
    try:
        ov = forecast.overview(c, U, d2)
        broken = []
        for code, m in ov["metrics"].items():
            for d in m.get("days", []):
                v = d.get("value")
                if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) or v < 0:
                    broken.append(f"{code} {d.get('date')}: {v}")
        say("FAIL" if broken else "OK", f"Прогноз по {len(ov['metrics'])} показателям: пустых, отрицательных или бесконечных значений " + (f"{len(broken)}: {examples(broken, N)}" if broken else "нет"))
        bd = (ov.get("beds") or {}).get("days", [])
        bad_beds = [d["date"] for d in bd if d["occupancy"] < 0 or d["free"] > (ov["beds"]["beds_flu"] or 0) + 1e-6]
        say("FAIL" if bad_beds else "OK", f"Прогноз загрузки коек: {len(bd)} дней, ошибок {len(bad_beds)}")
        thin = [f"{code} ({m.get('reliability')})" for code, m in ov["metrics"].items() if not m.get("ok")]
        say("WARN" if thin else "OK", f"Показатели, по которым мало данных для прогноза: {', '.join(thin) if thin else 'нет'}")
    except Exception as e:  # noqa: BLE001
        say("ERROR", f"Раздел D не выполнен: {e!r}")


def report(args) -> int:
    out, worst = [], 0
    for level, sec, text in lines:
        if level == "HEAD":
            out.append(f"\n== {text} ==")
            continue
        worst = max(worst, LEVELS.get(level, 0))
        out.append(f"[{level:5}] {text}")
    counts = {k: sum(1 for l, _, _ in lines if l == k) for k in ("OK", "WARN", "FAIL", "ERROR")}
    out.append(f"\nИтого: OK {counts['OK']}, WARN {counts['WARN']}, FAIL {counts['FAIL']}, ERROR {counts['ERROR']}")
    out.append("Вывод: " + ("ЕСТЬ РАСХОЖДЕНИЯ — см. строки FAIL" if worst >= 2 else "арифметика сходится, но есть замечания к данным (WARN)" if worst == 1 else "расхождений не найдено"))
    text = "\n".join(out)
    print(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    return 1 if worst >= 2 else 0


if __name__ == "__main__":
    sys.exit(main())
