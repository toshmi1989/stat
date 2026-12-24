"""Numbers for the dashboards: totals, regions with drill-down, dynamics, bed balance, admissions vs discharges.

Two kinds of figures. A flow (visits, hospitalisations, discharges) is added over the days of a period. A state (beds, patients
in severe condition) is taken on the latest day of the period for each facility. Which is which is a property of the indicator
(aggregation sum / last / max), editable in the settings."""
from collections import defaultdict
from datetime import date, timedelta

from . import auth, q8
from .db import all_settings, today


def _where(user, region_id=None, district_id=None, facility_id=None):
    w, a = ["f.active=1", "d.active=1", "r.active=1"], []
    sql, args = auth.region_filter_sql(user, "r.id")
    if sql:
        w.append(sql); a += args
    for col, v in (("r.id", region_id), ("d.id", district_id), ("f.id", facility_id)):
        if v:
            w.append(f"{col}=?"); a.append(int(v))
    return " AND ".join(w), a


def indicators(c) -> list:
    # Switched-off questions stay in the analytics: the history that was collected under them must not vanish.
    return c.execute("SELECT * FROM indicators ORDER BY sort").fetchall()


def facility_count(c, user, region_id=None, district_id=None, facility_id=None) -> int:
    w, a = _where(user, region_id, district_id, facility_id)
    return c.execute(f"SELECT COUNT(*) FROM facilities f JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id WHERE {w}", a).fetchone()[0]


def load(c, user, d1: str, d2: str, region_id=None, district_id=None, facility_id=None) -> dict:
    """{facility_id: {date: {code: value}}} for the reports of the visible facilities in [d1, d2], plus a map facility -> (district, region)."""
    w, a = _where(user, region_id, district_id, facility_id)
    rows = c.execute(f"""SELECT rep.facility_id AS fid, d.id AS did, r.id AS rid, rep.report_date AS dt, v.code AS code, v.value AS val
                         FROM reports rep JOIN facilities f ON f.id=rep.facility_id JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id
                         JOIN report_values v ON v.report_id=rep.id
                         WHERE {w} AND rep.report_date BETWEEN ? AND ?""", a + [d1, d2]).fetchall()
    data: dict[int, dict[str, dict]] = defaultdict(lambda: defaultdict(dict))
    where_is: dict[int, tuple] = {}
    for r in rows:
        data[r["fid"]][r["dt"]][r["code"]] = r["val"]
        where_is[r["fid"]] = (r["did"], r["rid"])
    return {"data": data, "where": where_is}


def facility_totals(days: dict, inds) -> dict:
    """The figures of one facility over its days: flows added, states from the latest day, maxima."""
    out = {}
    for i in inds:
        vals = [(dt, v[i["code"]]) for dt, v in days.items() if i["code"] in v]
        if not vals:
            continue
        out[i["code"]] = (sum(x for _, x in vals) if i["agg"] == "sum" else max(x for _, x in vals) if i["agg"] == "max" else max(vals)[1])
    return out


def derive(t: dict) -> dict:
    """The calculated figures of a total. The bed load is counted by the questionnaire the reports were filled in: «ch» — the children on the somatic beds ÷ those beds with the reserve ones (q8.derive);
    «flu» — the old one: the patients with flu ÷ the beds for flu. load_now / load_beds are the two parts of the load, whichever it is; the two are never added together."""
    if q8.FRESH in t:
        t.update(q8.derive(t))
        t["basis"], t["occupancy"], t["beds_free"], t["load_now"], t["load_beds"] = "ch", t["som_load"], t["som_free"], t["som_now"], t["som_beds"]
        return t
    t["basis"] = "flu"
    # The load is the patients ÷ the beds of the facilities that ANSWERED about the patients: a facility that has not answered yet (it still sent the old questionnaire) has beds in the total,
    # but no patients, and would pull the percentage down.
    flu = t["beds_flu_occ"] if "beds_flu_occ" in t else t.get("beds_flu", 0)
    if "beds_occupied" not in t:  # nobody reported the patients in hospital: no occupancy, no free beds
        t["beds_free"], t["occupancy"] = None, None
        return t
    occ = t["beds_occupied"]
    t["load_now"], t["load_beds"] = occ, flu
    t["beds_free"] = t["beds_vacant"] if "beds_vacant" in t else max(flu - occ, 0)       # the free beds the facilities reported (question «free beds»), else the beds for flu minus the patients
    t["occupancy"] = round(100 * occ / flu, 1) if flu else None
    return t


def add(total: dict, part: dict, inds) -> None:
    for i in inds:
        if i["code"] in part:
            total[i["code"]] = total.get(i["code"], 0) + part[i["code"]]


def aggregate(c, user, d1: str, d2: str, group: str = "all", region_id=None, district_id=None, facility_id=None) -> dict:
    """{key: {code: value, 'beds_free', 'occupancy', 'reported'}} grouped by 'all' | 'region' | 'district' | 'facility'."""
    inds = indicators(c)
    ld = load(c, user, d1, d2, region_id, district_id, facility_id)
    groups: dict = defaultdict(dict)
    n, new = defaultdict(int), defaultdict(int)                        # the facilities that reported; those of them that answered the new questionnaire
    for fid, days in ld["data"].items():
        inside = {dt: v for dt, v in days.items() if d1 <= dt <= d2}
        if not inside:
            continue
        did, rid = ld["where"][fid]
        key = "all" if group == "all" else rid if group == "region" else did if group == "district" else fid
        ft = facility_totals(inside, inds)
        add(groups[key], ft, inds)
        if "beds_occupied" in ft:
            groups[key]["beds_flu_occ"] = groups[key].get("beds_flu_occ", 0) + ft.get("beds_flu", 0)
        n[key] += 1
        new[key] += q8.FRESH in ft
    for k, t in groups.items():
        derive(t)
        t["reported"], t["reported_new"] = n[k], new[k]
    return dict(groups)


def kpis(c, user, d1: str, d2: str, region_id=None, district_id=None, facility_id=None) -> dict:
    t = aggregate(c, user, d1, d2, "all", region_id, district_id, facility_id).get("all") or derive({})
    total = facility_count(c, user, region_id, district_id, facility_id)
    reported = t.get("reported", 0)
    return {"facilities": total, "reported": reported, "not_reported": max(total - reported, 0), "totals": t,
            "d1": d1, "d2": d2}


def latest_date(c, user, upto: str | None = None) -> str | None:
    w, a = _where(user)
    sql = f"SELECT MAX(rep.report_date) FROM reports rep JOIN facilities f ON f.id=rep.facility_id JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id WHERE {w}"
    if upto:
        sql += " AND rep.report_date <= ?"; a.append(upto)
    return c.execute(sql, a).fetchone()[0]


def regions_table(c, user, d1: str, d2: str, level: str = "region", parent_id: int | None = None) -> dict:
    """Rows for the comparison table: regions; then the districts of a region; then the facilities of a district (drill-down)."""
    st = all_settings(c)
    if level == "region":
        names = {r["id"]: r["name_ru"] for r in c.execute("SELECT id, name_ru FROM regions WHERE active=1")}
        agg = aggregate(c, user, d1, d2, "region")
        counts = {r["rid"]: r["n"] for r in c.execute("SELECT d.region_id AS rid, COUNT(*) n FROM facilities f JOIN districts d ON d.id=f.district_id WHERE f.active=1 AND d.active=1 GROUP BY d.region_id")}
        ids = [i for i in names if (user["regions"] is None or i in user["regions"])]
    elif level == "district":
        names = {r["id"]: r["name_ru"] for r in c.execute("SELECT id, name_ru FROM districts WHERE active=1 AND region_id=?", (parent_id,))}
        agg = aggregate(c, user, d1, d2, "district", region_id=parent_id)
        counts = {r["did"]: r["n"] for r in c.execute("SELECT f.district_id AS did, COUNT(*) n FROM facilities f WHERE f.active=1 GROUP BY f.district_id")}
        ids = list(names) if user["regions"] is None or parent_id in user["regions"] else []
    elif level == "rfac":       # all the facilities of a region at once (the district level is skipped: most regions have a single district)
        names, district = {}, {}
        for r in c.execute("SELECT f.id, f.name_ru, d.name_ru AS district FROM facilities f JOIN districts d ON d.id=f.district_id WHERE f.active=1 AND d.active=1 AND d.region_id=? ORDER BY f.name_ru", (parent_id,)):
            names[r["id"]], district[r["id"]] = r["name_ru"], r["district"]
        agg = aggregate(c, user, d1, d2, "facility", region_id=parent_id)
        counts = {i: 1 for i in names}
        ids = list(names) if user["regions"] is None or parent_id in user["regions"] else []
    else:
        names = {r["id"]: r["name_ru"] for r in c.execute("SELECT id, name_ru FROM facilities WHERE active=1 AND district_id=?", (parent_id,))}
        agg = aggregate(c, user, d1, d2, "facility", district_id=parent_id)
        counts = {i: 1 for i in names}
        ids = list(names)
        ok = c.execute("SELECT region_id FROM districts WHERE id=?", (parent_id,)).fetchone()
        if not ok or not auth.sees_region(user, ok["region_id"]):
            ids = []
    rows = []
    for i in ids:
        t = agg.get(i) or derive({})
        occ = t.get("occupancy")
        rows.append({"id": i, "name": names[i], "district": (district.get(i) if level == "rfac" else None), "facilities": counts.get(i, 0), "reported": t.get("reported", 0), "reported_new": t.get("reported_new", 0), "values": t, "level_state": occupancy_state(occ, st)})
    return {"level": level, "parent_id": parent_id, "rows": rows, "d1": d1, "d2": d2}


def occupancy_state(occ, st: dict) -> str:
    """normal / elevated / critical by the thresholds of the settings; 'none' when no beds are reported."""
    if occ is None:
        return "none"
    return "critical" if occ >= float(st["occ_critical"]) else "elevated" if occ >= float(st["occ_elevated"]) else "normal"


def daily_totals(c, user, d1: str, d2: str, region_id=None, district_id=None, facility_id=None) -> dict:
    """{date: {code: sum over the facilities that reported that day, 'n': how many reported}} (a day with no reports is absent)."""
    inds = indicators(c)
    ld = load(c, user, d1, d2, region_id, district_id, facility_id)
    out: dict = defaultdict(lambda: {"n": 0})
    for fid, days in ld["data"].items():
        for dt, vals in days.items():
            out[dt]["n"] += 1
            add(out[dt], vals, inds)
            if "beds_occupied" in vals:
                out[dt]["beds_flu_occ"] = out[dt].get("beds_flu_occ", 0) + vals.get("beds_flu", 0)
    for t in out.values():
        derive(t)
    return dict(out)


def daterange(d1: str, d2: str) -> list[str]:
    a, b = date.fromisoformat(d1), date.fromisoformat(d2)
    return [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)] if b >= a else []


def dynamics(c, user, d1: str, d2: str, metrics: list[str], region_ids: list[int] | None = None, district_id=None, facility_id=None) -> dict:
    """Daily series of the chosen metrics for the whole scope, or for each chosen region (comparison)."""
    dates = daterange(d1, d2)
    if len(dates) > 400:
        dates = dates[-400:]
    out = {"dates": dates, "series": []}
    scopes = [(None, "Все выбранные")] if not region_ids else [(i, None) for i in region_ids]
    names = {r["id"]: r["name_ru"] for r in c.execute("SELECT id, name_ru FROM regions")}
    for rid, label in scopes:
        tot = daily_totals(c, user, dates[0], dates[-1], rid, district_id, facility_id) if dates else {}
        last = next((tot[d]["basis"] for d in reversed(dates) if d in tot), None)
        for m in metrics:
            if m in ("occupancy", "beds_free", "load_now", "load_beds"):        # the load of the old and of the new questionnaire are different figures: one line shows only the current one
                tot_m = {d: t for d, t in tot.items() if t["basis"] == last}
            else:
                tot_m = tot
            out["series"].append({"key": f"{m}:{rid or 'all'}", "metric": m, "region_id": rid, "name": label or names.get(rid, str(rid)),
                                  "points": [(tot_m[d].get(m) if d in tot_m else None) for d in dates]})
    return out


def bed_balance(c, user, d1: str, d2: str, level: str = "region", parent_id=None) -> dict:
    st = all_settings(c)
    table = regions_table(c, user, d1, d2, level, parent_id)
    rows = []
    for r in table["rows"]:
        v = r["values"]
        rows.append({"id": r["id"], "name": r["name"], "beds_flu": v.get("load_beds", v.get("beds_flu", 0)), "occupied": v.get("load_now", 0), "free": v.get("beds_free", 0), "basis": v["basis"],
                     "icu_beds": v.get("beds_icu_ch"), "icu_now": v.get("icu_now"), "icu_load": v.get("icu_load"), "icu_free": v.get("icu_free"), "occupancy": v.get("occupancy"), "state": r["level_state"], "reported": r["reported"], "facilities": r["facilities"]})
    rows.sort(key=lambda x: (x["occupancy"] is None, -(x["occupancy"] or 0)))
    hot = []
    thr = float(st["fac_occ_warn"])
    for fid, t in aggregate(c, user, d1, d2, "facility").items():
        if t.get("occupancy") is not None and t["occupancy"] >= thr:
            f = c.execute("SELECT f.name_ru, d.name_ru AS district, r.name_ru AS region FROM facilities f JOIN districts d ON d.id=f.district_id JOIN regions r ON r.id=d.region_id WHERE f.id=?", (fid,)).fetchone()
            hot.append({"facility_id": fid, "name": f["name_ru"], "district": f["district"], "region": f["region"], "occupancy": t["occupancy"], "free": t["beds_free"], "beds_flu": t.get("load_beds", 0)})
    hot.sort(key=lambda x: -x["occupancy"])
    new = any(r["basis"] == "ch" for r in rows)
    return {"rows": rows, "basis": "ch" if new else "flu", "hot": hot[:50], "thresholds": {"elevated": float(st["occ_elevated"]), "critical": float(st["occ_critical"]), "facility": thr}, "d1": d1, "d2": d2}


def _stock(v: dict):
    """(the patients of a facility at the end of the day, the admitted of the day) by the questionnaire of the report; None where it does not say. The children: on the somatic beds and in intensive care."""
    if q8.FRESH in v:
        return v["som_now"] + v.get("icu_som", 0), v.get("som_new")
    return v.get("beds_occupied"), v.get("visits_flu_inp")


def hosp_disch(c, user, d1: str, d2: str, region_id=None, district_id=None, facility_id=None) -> dict:
    """The days of the period: the admitted, all the discharged (the old questionnaire), the patients in the hospital and their balance: the flu patients of the old questionnaire, the somatic children of the new one.
    The balance is counted facility by facility, over the facilities that told the patients in the hospital on the day and the day before in the same questionnaire (like for like: the growth of the number of
    the reporting facilities is not a growth of the patients): left = (patients the day before) + admitted - (patients on the day) — the discharged, the transferred and the dead together."""
    dates = daterange(d1, d2)
    tot = daily_totals(c, user, d1, d2, region_id, district_id, facility_id)
    prev_day = (date.fromisoformat(d1) - timedelta(days=1)).isoformat()
    data = load(c, user, prev_day, d2, region_id, district_id, facility_id)["data"]
    rows, prev_occ, prev_basis = [], None, None
    for d in dates:
        t = tot.get(d)
        if not t:
            rows.append({"date": d, "hosp": None, "disch": None, "diff": None, "occupied": None, "occ_change": None, "occupancy": None, "beds": None, "adm": None, "left": None, "balance": None, "n_like": 0, "basis": None})
            continue
        new = t["basis"] == "ch"
        occ, inn = (t["som_total"], t.get("som_new")) if new else (t.get("beds_occupied"), t.get("visits_flu_inp"))
        if prev_basis != t["basis"]:
            prev_occ = None
        pd = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
        adm = left = bal = 0
        n_like = 0
        for days in data.values():                                      # the facilities that told the patients on both days and the admitted of the day
            a, b = days.get(pd), days.get(d)
            if not a or not b or (q8.FRESH in a) != (q8.FRESH in b) or (q8.FRESH in b) != new:
                continue
            (was, _), (now_, came) = _stock(a), _stock(b)
            if was is not None and now_ is not None and came is not None:
                n_like += 1
                adm += came
                bal += now_ - was
                left += was + came - now_
        like = n_like > 0
        rows.append({"date": d, "hosp": inn, "disch": None if new else t.get("disch"), "diff": None if new else (t.get("visits_flu_inp", 0) - t.get("disch", 0)), "occupied": occ,
                     "occ_change": None if prev_occ is None or occ is None else occ - prev_occ, "occupancy": t.get("occupancy"),
                     "beds": (t["load_beds"] + t.get("beds_icu_ch", 0) if new else t.get("beds_flu_occ", t.get("beds_flu"))) if occ is not None else None,       # the beds the patients are compared with
                     "adm": adm if like else None, "left": left if like else None, "balance": bal if like else None, "n_like": n_like, "basis": t["basis"]})
        prev_occ, prev_basis = occ if occ is not None else prev_occ, t["basis"]
    return {"rows": rows}
