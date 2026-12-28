"""Volta: що писати на день. Довідка для щоденного запуску (docs/daily-run.md).

День програми рахуємо за пройденими прогулянками, а не за календарем:
  * у кожному уроці є "day" — номер дня програми (1, 2, 3…);
  * наступний робочий день бере day+1, якщо ранок попереднього уроку почато,
    інакше той самий day ще раз (повтор уроку; вихідний теж дає повтор);
  * робочий день: з program.daily_from щодня до екзамену (раніше пн–пт без свят), якщо його не позначено вихідним
    (progress/<дата>-off.json).
День програми → тема (крок NeoHel) → текст теми → фаза (розбір / шедоуінг / переказ / повторення кроку).

Запуск:
  python tools/plan_day.py ДАТА               довідка JSON на дату (за замовчуванням сьогодні, Нікосія)
  python tools/plan_day.py ДАТА --update-dates перерахувати from/to тем у program.json від цього дня
  --assume-walked                              вважати попередні уроки пройденими (пробний запуск наперед)
  python tools/plan_day.py ДАТА --shift-ahead  зсунути уроки, написані наперед (від ДАТИ), на робочий день уперед,
                                               щоб звільнити ДАТУ для повтору (див. shift_ahead у довідці)
"""
import datetime as dt
import json
import pathlib
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards as cardslib  # noqa: E402
import vocab  # noqa: E402
import word_echo  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
LESSONS = ROOT / "lessons"
PROGRESS = ROOT / "progress"
PROGRAM_FILE = ROOT / "program.json"
PROGRAM = json.loads(PROGRAM_FILE.read_text("utf-8"))
PHASES = ["розбір", "шедоуінг", "переказ"]


def read(p: pathlib.Path):
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def is_off(date: str) -> bool:
    d = read(PROGRESS / f"{date}-off.json")
    return bool(d and d.get("off"))


def is_working(date: str, check_off=True) -> bool:
    if date < PROGRAM["start"] or not cardslib.walk_day(PROGRAM, date):
        return False
    return not (check_off and is_off(date))


def next_working(date: str, check_off=False) -> str:
    d = dt.date.fromisoformat(date)
    while d.isoformat() < PROGRAM["exam"]:
        d += dt.timedelta(days=1)
        if is_working(d.isoformat(), check_off):
            return d.isoformat()
    return PROGRAM["exam"]  # далі прогулянок немає


def lesson_dates():
    # дні з плейлистами (тека лише з talk.json — розмова у вихідний — не рахується)
    return sorted(p.name for p in LESSONS.iterdir()
                  if p.is_dir() and not p.name.startswith("_") and (p / "am.json").exists())


ASSUME_WALKED = "--assume-walked" in sys.argv  # для пробних запусків наперед


def walked(date: str, slot="am") -> bool:
    """Прогулянку почато в сам день уроку (пробні прослуховування заздалегідь не рахуються)."""
    if ASSUME_WALKED:
        return True
    p = read(PROGRESS / f"{date}-{slot}.json")
    if not p or not p.get("started") or p["started"][:10] < date:
        return False
    return any(x.get("status") in ("done", "partial") or x.get("heard") for x in p.get("parts", []))


def program_day(date: str):
    """(номер дня, дата уроку для повтору або None, дата попереднього уроку, чи треба зсунути уроки наперед).

    Урок на дату вже може бути написаний наперед (тиждень 1). Якщо попередній ранок не почато,
    цей урок іде на день пізніше: shift_ahead = True, а сьогодні повтор."""
    before = [d for d in lesson_dates() if d < date]
    prev = before[-1] if before else None
    lesson = (read(LESSONS / prev / "am.json") or {}) if prev else {}
    n = lesson.get("day", 1)
    own = read(LESSONS / date / "am.json")
    if own and own.get("day") and not own.get("trial"):
        if prev and own["day"] > n and not walked(prev):
            return n, lesson.get("repeat_of") or prev, prev, True
        return own["day"], own.get("repeat_of"), prev, False
    if not prev:
        return 1, None, None, False
    if lesson.get("return_day"):  # день повернення програму не рухав: той самий день (чи повтор) іде тепер
        return n, lesson.get("repeat_of"), prev, False
    if walked(prev):
        return n + 1, None, prev, False
    return n, lesson.get("repeat_of") or prev, prev, False


def shift_ahead(date: str):
    """Зсуває уроки від date (включно) вперед: i-й урок стає на i-й робочий день після date
    (вихідні, свята й позначені вихідні пропускаються, порядок не змінюється, два уроки в одну дату не потрапляють).
    Атомарно: спершу все перевіряємо, потім переносимо через тимчасові теки; при помилці повертаємо як було."""
    src = sorted(x for x in lesson_dates() if x >= date)
    targets, d = [], date
    for _ in src:
        d = next_working(d, True)
        targets.append(d)
    for new in targets:
        if new not in src and (LESSONS / new).exists():
            sys.exit(f"ПОМИЛКА: тека lessons/{new} уже є (не урок, що зсувається) — зсув скасовано, нічого не змінено")
    tmp = {d: LESSONS / f".shift-{d}" for d in src}
    moved = []
    try:
        for d in src:
            (LESSONS / d).rename(tmp[d])
            moved.append(d)
        for d, new in zip(src, targets):
            tmp[d].rename(LESSONS / new)
            for slot in ("am", "pm", "talk", "desk"):
                f = LESSONS / new / f"{slot}.json"
                if f.exists():
                    data = json.loads(f.read_text("utf-8"))
                    data["date"] = new
                    if slot == "talk" and data.get("brief"):  # «дата: …» у брифі розмови
                        data["brief"] = data["brief"].replace(f"дата: {d}", f"дата: {new}")
                    f.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")
    except Exception:
        # відкат: повертаємо теки на старі місця
        back = dict(zip(targets, src))
        for d in moved:
            if tmp[d].exists():
                tmp[d].rename(LESSONS / d)
        for new, d in back.items():
            if (LESSONS / new).exists() and new not in src and not (LESSONS / d).exists():
                (LESSONS / new).rename(LESSONS / d)
        raise
    for d, new in zip(src, targets):
        print(f"{d} → {new}")


def locate(n: int):
    """День програми → тема, текст, фаза."""
    left = n
    for theme in PROGRAM["themes"]:
        if left <= theme["days"]:
            out = {"step": theme["step"], "theme": theme["title"], "theme_el": theme["title_el"],
                   "about": theme["about"], "tracks": theme["tracks"], "theme_day": left,
                   "theme_days": theme["days"], "texts": theme.get("texts")}
            if not theme.get("texts"):
                out["needs_texts"] = True
                return out
            k = left
            for i, t in enumerate(theme["texts"]):
                if k <= t["days"]:
                    out["text"] = t
                    out["text_index"] = i
                    out["text_day"] = k
                    recap = t["days"] < 3 or "Повторення" in t["name"]
                    out["phase"] = "повторення кроку" if recap else PHASES[min(k, 3) - 1]
                    return out
                k -= t["days"]
            out["needs_texts"] = True  # тексти не покривають усі дні теми
            return out
        left -= theme["days"]
    return {"after_themes": True, "day_after_themes": left}


def update_dates(date: str, n: int):
    """Перераховує from/to тем, вважаючи, що date — день програми n (далі без пропусків, крім неробочих днів)."""
    d, k = date, n
    total = 0
    for theme in PROGRAM["themes"]:
        first, last = total + 1, total + theme["days"]
        total = last
        if last < n:
            continue
        while k < first:
            d, k = next_working(d), k + 1
        if first >= n:
            theme["from"] = d
        while k < last:
            d, k = next_working(d), k + 1
        theme["to"] = d
    PROGRAM_FILE.write_text(json.dumps(PROGRAM, ensure_ascii=False, indent=1) + "\n", "utf-8")


def used_media(before: str):
    """Що вже звучало: src → [дати]."""
    out = {}
    for d in lesson_dates():
        if d >= before:
            continue
        for slot in ("am", "pm"):
            lesson = read(LESSONS / d / f"{slot}.json")
            for p in (lesson or {}).get("parts", []):
                m = p.get("media") or {}
                for t in m.get("tracks", [m] if m else []):
                    if t.get("src"):
                        out.setdefault(t["src"], []).append(f"{d}-{slot}")
                pod = p.get("podcast")
                if pod:
                    out.setdefault(f"{pod.get('source')}#{pod.get('n')}", []).append(f"{d}-{slot}")
    return out


def known_words(before: str):
    words = set(cardslib.build()["cards"])
    for d in lesson_dates():
        if d >= before:
            continue
        for slot in ("am", "pm"):
            for p in (read(LESSONS / d / f"{slot}.json") or {}).get("parts", []):
                if p["type"] == "words":
                    words.update(i["el"] for i in p.get("items", []))
    return sorted(words)


def morning(date: str):
    """Як пройшов ранок: важкі слова, пропущені частини (для вечора о 13:00)."""
    p = cardslib.progress_file(f"{date}-am.json")
    if not p:
        return None
    return {
        "started": p.get("started"), "finished": p.get("finished"), "checked": p.get("checked"),
        "walked": walked(date),
        "parts": [{k: x.get(k) for k in ("id", "type", "status", "heard")} for x in p.get("parts", [])],
        "hard": [{"el": i["el"], "uk": i.get("uk")} for i in p.get("items", []) if i.get("check") == "hard"],
        "replayed": [{"el": i["el"], "uk": i.get("uk"), "times": i["back"]} for i in p.get("items", []) if i.get("back")],
    }


DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def week_ab(date: str, anchor: str) -> str:
    """Тиждень «A» або «B» для речей раз на два тижні (A — тиждень anchor)."""
    d, a = dt.date.fromisoformat(date), dt.date.fromisoformat(anchor)
    weeks = ((d - dt.timedelta(days=d.weekday())) - (a - dt.timedelta(days=a.weekday()))).days // 7
    return "A" if weeks % 2 == 0 else "B"


def period(date: str):
    cal = PROGRAM.get("calendar") or {}
    return next((x for x in cal.get("periods", []) if x["from"] <= date <= x["to"]), None)


def duties(date: str, working: bool):
    """Що з календаря редакції 2 (program.json → calendar) припадає на дату: перевірка ввечері, діагностика,
    розмова, картки, ядро, робота за столом, події. Бриф суботньої розмови пише денний запуск самої суботи,
    а якщо субота неробоча — пʼятниці."""
    cal = PROGRAM.get("calendar")
    if not cal:
        return None
    dow = DOW[dt.date.fromisoformat(date).weekday()]
    per = period(date)
    ab = week_ab(date, cal["biweekly_anchor"])
    out = {"edition": PROGRAM.get("edition", {}).get("n"), "weekday": dow, "period": per and per["id"],
           "period_title": per and per["title"], "week_ab": ab, "evening_check": None, "full_listening_am": False,
           "diagnostic": None, "talk": None, "talk_brief_for_saturday": None, "desk": None,
           "light_evening": date in cal.get("light_evenings", {}).get("dates", []), "light_recall": None,
           "new_cards": {}, "core_sources_max": None, "events": [], "notes": []}
    out["events"] = [e for e in cal.get("events", []) if e["date"] == date]
    for r in (per or {}).get("recall", []):
        if working and r["from"] <= date:
            out["light_recall"] = {**r, "what": "лише слова, які вже виходили (рівень 1 і вище), без нових слів і перевірок"}
    if per and per.get("note"):
        out["notes"].append(per["note"])
    desk_week = bool(per and per.get("desk_pictures") == ab)
    if desk_week and dow == per.get("desk_pictures_day"):
        out["desk"] = {"kind": "pictures", "minutes": "5–7",
                       "what": "аудіювання з фото за столом: lessons/<дата>/desk.json (docs/daily-run.md, «За столом»)"}
    for e in out["events"]:
        if e.get("desk"):
            out["desk"] = {"kind": e["desk"], "what": e["what"]}
    # діагностика стоїть замість перевірки того тижня
    diag = cal.get("diagnostics", {}).get(date)
    if diag:
        out["diagnostic"] = {"n": diag, "slot": "pm", "file": "sources/diagnostics.json",
                             "how": "вечір: частини з diagnostics.json #n як є, замість одного треку NeoHel і роботи з текстом дня"}
    d0 = dt.date.fromisoformat(date)
    monday = (d0 - dt.timedelta(days=d0.weekday())).isoformat()
    sunday = (d0 + dt.timedelta(days=6 - d0.weekday())).isoformat()
    diag_week = any(monday <= k <= sunday for k in cal.get("diagnostics", {}))
    if working and per and not diag and not diag_week:
        days = list(per.get("checks", []))
        if desk_week and per.get("drop_check_on_desk_week") in days:
            days.remove(per["drop_check_on_desk_week"])
        # перевірка, що випала на вихідний чи свято, переходить на наступний робочий день того ж тижня
        moved = False
        for k, name in enumerate(DOW[:5]):
            day_k = (dt.date.fromisoformat(monday) + dt.timedelta(days=k)).isoformat()
            if name in days and day_k < date and not is_working(day_k):
                nxt = next_working(day_k, True)
                moved |= nxt == date and nxt <= sunday
        if dow in days or moved:
            el = date >= cal["greek_instructions_from"]
            out["evening_check"] = {
                "kind": "новий сюжет без підказок",
                "tasks": ["tf", "choice", "fill", "match"] if per.get("all_tasks") else (["tf", "choice"] if per["id"] == "feb" else ["tf"]),
                "instruction": "грецькою (instruction), без intro" if el else "українською (intro) + instruction",
                "speed": "normal" if per.get("all_tasks") else "slow",
                "noise": bool(per.get("noise") == ab and dow == days[0]),
                "where": "вечір замість одного треку NeoHel",
            }
        if dow in per.get("full_walk", []):
            out["full_listening_am"] = True
    if per and dow in per.get("talks", []) and date >= per.get("talks_from", per["from"]):
        out["talk"] = {"minutes": per.get("talk_minutes"), "parts": per.get("talk_parts", 3 if per["id"] == "sim" else 2 if per["id"] == "jan" else 3),
                       "optional": bool(per.get("talks_optional")),
                       "saturday": dow == "Sat"}
        if dow == "Sat":
            out["talk"]["only_if"] = "того тижня не було усної симуляції з викладачем (calendar.teacher_sims)"
    if dow == "Fri" and per:
        sat = (d0 + dt.timedelta(days=1)).isoformat()
        sp = period(sat)
        if sp and "Sat" in sp.get("talks", []) and not is_working(sat):
            out["talk_brief_for_saturday"] = sat
    if working:
        fixed = cal.get("fixed_cards", {}).get(date)
        if fixed:
            out["new_cards"]["fixed"] = fixed
            out["notes"].append("fixed — у нових словах дня, у межах words_per_day (не понад)")
        if date >= cal["collocations_from"]:
            out["new_cards"]["collocations"] = "2–3 з нових карток дня — словосполучення з тексту (κλείνω ένα ραντεβού)"
        if date >= cal["core_sources_max_from"]:
            out["core_sources_max"] = cal["core_sources_max"]
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    date = args[0] if args else dt.datetime.now(ZoneInfo("Asia/Nicosia")).date().isoformat()
    working = is_working(date)
    n, repeat_of, prev, ahead = program_day(date)
    if "--shift-ahead" in sys.argv:
        if not ahead:
            print("зсувати нічого: урок на цю дату не випереджає програму")
            return
        shift_ahead(date)
        return
    back = None if ASSUME_WALKED or not working else vocab.return_day(date)
    if "--update-dates" in sys.argv:
        update_dates(date if is_working(date, False) and not back else next_working(date), n)
        print("дати тем оновлено від дня", n)
        return
    state = cardslib.build()
    d0 = dt.date.fromisoformat(PROGRAM["start"])
    week = (dt.date.fromisoformat(date) - d0).days // 7 + 1
    stage = next((w["stage"] for w in PROGRAM["weeks"] if w["n"] == week), None)
    today = duties(date, working)
    if back and today and today["evening_check"]:
        today["evening_check"] = None
        today["notes"].append("день повернення після перерви: перевірку з новим сюжетом сьогодні пропускаємо")
    out = {
        "date": date,
        "weekday": dt.date.fromisoformat(date).strftime("%a"),
        "working_day": working,
        "why_not": None if working else ("вихідний (позначено)" if is_off(date) else "до старту програми" if date < PROGRAM["start"] else "іспит" if date >= PROGRAM["exam"] else "субота/неділя чи свято"),
        "day": n,
        "repeat_of": repeat_of,
        "return_day": back,
        "shift_ahead": ahead,
        "previous_lesson": prev,
        "previous_walked": {"am": walked(prev), "pm": walked(prev, "pm")} if prev else None,
        "week": week,
        "stage": stage,
        "week_plan": next((w for w in PROGRAM["weeks"] if w["n"] == week), None),
        "where": locate(n),
        "tomorrow": next_working(date, True),
        "words_per_day": state["pace"]["words_per_day"],
        "answers_missing": cardslib.answers_missing(),
        "vocab": vocab.queue(date, "pm" if walked(date) else "am"),
        "morning": morning(date),
        "lessons_exist": {s: (LESSONS / date / f"{s}.json").exists() for s in ("am", "pm")},
        "duties": today,
        "used_media": used_media(date),
        "known_words": known_words(date),
        "recent_words": word_echo.recent_words(date),
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
