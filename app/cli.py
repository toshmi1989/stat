"""Command line: python -m app.cli init | password LOGIN | backup | verify | notify [--force] [--dry] | clear-data [--keep-facilities] [--yes] | return-old-form [--date YYYY-MM-DD] [--conflicts-only] [--apply]"""
import sys

from . import auth, backup, notify
from .db import connect, init_db, tx


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "init"
    if cmd == "init":
        init_db()
        return 0
    init_db()
    if cmd == "password" and len(argv) >= 2:
        pw = argv[2] if len(argv) > 2 else auth.generate_password()
        with tx() as c:
            if not c.execute("UPDATE staff SET password_hash=? WHERE login=?", (auth.hash_password(pw), auth.norm_login(argv[1]))).rowcount:
                print("Нет такого логина")
                return 1
        print(f"Пароль для {argv[1]}: {pw}")
        return 0
    if cmd == "backup":
        print(backup.make_now())
        return 0
    if cmd == "verify":
        r = backup.verify_latest()
        print(r)
        return 0 if r.get("ok") else 1
    if cmd == "notify":
        for x in notify.run_due(force="--force" in argv, dry="--dry" in argv):
            print(x)
        return 0
    if cmd == "demo":
        return demo()
    if cmd == "return-old-form":
        d = argv[argv.index("--date") + 1] if "--date" in argv and argv.index("--date") + 1 < len(argv) else None
        return return_old_form(d, apply="--apply" in argv, conflicts_only="--conflicts-only" in argv)
    if cmd == "clear-data":
        return clear_data(keep_facilities="--keep-facilities" in argv, yes="--yes" in argv)
    print(__doc__)
    return 2


REASON_RU = "Анкета обновлена (22 вопроса): заполните сводку заново"
NOTE = {"ru": "↩️ Отчёт за {d} ({f}) возвращён: анкета обновлена, заполните сводку заново (22 вопроса).",
        "uz": "↩️ {d} учун ҳисобот ({f}) қайтарилди: анкета янгиланди, маълумотларни қайтадан киритинг (22 та савол)."}


def return_old_form(d: str | None, apply: bool = False, conflicts_only: bool = False) -> int:
    """The reports sent BEFORE the questionnaire of 22 questions came in (the time is in settings.questionnaire_v7) mean other things by «severe»/«extreme» and lack the new answers.
    With conflicts_only only those whose figures contradict the new questionnaire are taken: a part («из них») bigger than its whole (the parent_code of the question), the rest only lack the new answers.
    Dry run by default: prints who would be returned; with --apply returns them for correction and tells the responsible people in Telegram."""
    from . import bot, reports, tg
    from .db import today
    d = d or today().isoformat()
    by = {"kind": "system", "id": 0, "name": "return-old-form"}
    notes = []
    with tx() as c:
        mark = c.execute("SELECT value FROM settings WHERE key='questionnaire_v7'").fetchone()
        if not mark:
            print("Анкета ещё не обновлена (нет метки questionnaire_v7)")
            return 1
        rows = c.execute("SELECT r.id, r.submitted_at, r.facility_id, f.name_ru AS fname FROM reports r JOIN facilities f ON f.id=r.facility_id WHERE r.report_date=? AND r.status='sent' AND r.submitted_at<? ORDER BY r.submitted_at",
                         (d, mark["value"])).fetchall()
        pairs = c.execute("SELECT code, parent_code FROM indicators WHERE active=1 AND parent_code<>''").fetchall()
        kept = []
        for r in rows:
            vals = {v["code"]: v["value"] for v in c.execute("SELECT code, value FROM report_values WHERE report_id=?", (r["id"],))}
            bad = [f"{p['code']} {vals[p['code']]} > {p['parent_code']} {vals[p['parent_code']]}" for p in pairs if p["code"] in vals and p["parent_code"] in vals and vals[p["code"]] > vals[p["parent_code"]]]
            if bad or not conflicts_only:
                kept.append((r, "; ".join(bad)))
        print(f"Отчёты за {d}, поданные до обновления анкеты ({mark['value']}): {len(rows)}" + (f"; из них с противоречиями: {len(kept)}" if conflicts_only else ""))
        rows = [r for r, _ in kept]
        for r, bad in kept:
            print(f"  {r['submitted_at']}  {r['fname']}" + (f"  [{bad}]" if bad else ""))
            if apply:
                reports.return_for_correction(c, r["id"], REASON_RU, by)
                for a in c.execute("SELECT a.tg_id, COALESCE(u.lang,'ru') AS lang FROM assignments a LEFT JOIN tg_users u ON u.tg_id=a.tg_id WHERE a.facility_id=? AND a.active=1", (r["facility_id"],)).fetchall():
                    notes.append((a["tg_id"], NOTE["uz" if a["lang"] == "uz" else "ru"].format(d=d, f=bot.esc(r["fname"]))))
    if not apply:
        print("Это пробный прогон. Чтобы вернуть: добавьте --apply")
        return 0
    for tid, text in notes:                                   # after the transaction is closed: a slow Telegram must not hold the database
        tg.send(tid, text)
    print(f"Возвращено: {len(rows)}, сообщений ответственным: {len(notes)}")
    return 0


def demo() -> int:
    """Test data: 3 facilities per region and 14 days of growing figures in the questionnaire about yesterday. Only for trying the system out."""
    import random
    from datetime import date, timedelta

    from . import reports
    from .db import today
    rnd = random.Random(7)
    by = {"kind": "staff", "id": 0, "name": "demo"}
    with tx() as c:
        if c.execute("SELECT COUNT(*) FROM facilities").fetchone()[0]:
            print("Учреждения уже есть, демо-данные не добавлены")
            return 1
        regs = [r["id"] for r in c.execute("SELECT id FROM regions ORDER BY sort")]
        fids = []
        for rid in regs:
            did = c.execute("INSERT INTO districts(region_id, name_ru, name_uz) VALUES (?,?,?)", (rid, "Центральный район", "Markaziy tuman")).lastrowid
            for k in range(1, 4):
                fids.append(c.execute("INSERT INTO facilities(district_id, name_ru, name_uz, created_at) VALUES (?,?,?,datetime('now'))", (did, f"Больница №{k}", f"{k}-son shifoxona")).lastrowid)
        for i, fid in enumerate(fids):
            total, som, surg = rnd.randint(150, 400), rnd.randint(30, 90), rnd.choice([0, 15, 25, 40])
            icu_ch = rnd.choice([0, 6, 10, 16])
            beds = {"beds_total": total, "beds_som": som, "beds_surg": surg, "beds_icu": icu_ch + rnd.randint(4, 12), "beds_icu_ch": icu_ch}
            now_ = int(som * rnd.uniform(.5, .8))
            for day in range(14, 0, -1):
                d = (today() - timedelta(days=day)).isoformat()
                if rnd.random() < .06:
                    continue
                visits = int(80 + (14 - day) * rnd.uniform(2, 6) + rnd.randint(0, 40))
                kids = int(visits * rnd.uniform(.35, .55))
                new = min(kids, rnd.randint(4, 14))
                now_ = max(3, min(int(som * 1.25), now_ + new - rnd.randint(3, 11)))                      # yesterday's children plus the admitted minus the ones who left
                icu = min(icu_ch, rnd.randint(0, icu_ch)) if icu_ch else 0
                preg = rnd.randint(0, 9)
                reports.admin_save(c, fid, d, {**beds, "visits": visits, "visits_flu": int(visits * rnd.uniform(.2, .4)), "visits_som": kids, "beds_reserve": max(0, now_ - som + rnd.randint(-3, 5)), "som_new": new, "som_now": now_,
                                               "som_severe": now_ // 8, "som_extreme": 1 if rnd.random() < .12 else 0, "surg_now": int(surg * rnd.uniform(.3, .9)), "icu_now": icu, "icu_som": icu * 2 // 3,
                                               "preg_new": min(preg, rnd.randint(0, 3)), "preg_now": preg, "preg_severe": preg // 4, "preg_extreme": 1 if preg > 7 else 0}, "демо", by)
    print("Добавлено учреждений:", len(fids))
    return 0




def clear_data(keep_facilities: bool = False, yes: bool = False) -> int:
    """Removes test data: all reports (with their version history) and, unless --keep-facilities, all facilities with their responsible-person links.
    Regions, districts, Telegram users and their region access, staff, settings and the audit log stay. Without --yes it only shows what would go.
    The immutability triggers of the history are lifted inside one transaction and put back; a backup is made first."""
    from . import db
    c = connect()
    try:
        cnt = lambda q: c.execute(q).fetchone()[0]
        plan = [("отчётов", cnt("SELECT COUNT(*) FROM reports")), ("записей истории версий", cnt("SELECT COUNT(*) FROM report_versions"))]
        if not keep_facilities:
            plan += [("учреждений", cnt("SELECT COUNT(*) FROM facilities")), ("привязок ответственных к учреждениям", cnt("SELECT COUNT(*) FROM assignments"))]
    finally:
        c.close()
    for what, n in plan:
        print(f"{'Будет удалено' if not yes else 'Удаляю'} {what}: {n}")
    if not yes:
        print("Ничего не изменено. Для удаления добавьте --yes (перед этим автоматически создаётся резервная копия).")
        return 0
    print("Резервная копия:", backup.make_now())
    with tx() as c:
        with db.history_unlocked(c):
            c.execute("DELETE FROM report_versions")
            c.execute("DELETE FROM report_values")
            c.execute("DELETE FROM reports")
        c.execute("DELETE FROM notify_log")
        c.execute("DELETE FROM bot_state")   # half-filled dialogues refer to the removed facilities
        if not keep_facilities:
            c.execute("DELETE FROM ministry_messages")
            c.execute("DELETE FROM assignments")
            c.execute("UPDATE access_requests SET facility_id=NULL WHERE facility_id IS NOT NULL")
            c.execute("DELETE FROM facilities")
        db.audit(c, "clear_data", "all", "", {"facilities": not keep_facilities}, actor="cli")
    print("Готово.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
