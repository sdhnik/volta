"""Volta: що писати на день. Довідка для щоденного запуску (docs/daily-run.md).

День програми рахуємо за пройденими прогулянками, а не за календарем:
  * у кожному уроці є "day" — номер дня програми (1, 2, 3…);
  * наступний робочий день бере day+1, якщо ранок попереднього уроку почато,
    інакше той самий day ще раз (повтор уроку; вихідний теж дає повтор);
  * робочий день: пн–пт, не свято з program.json, не позначений вихідним (progress/<дата>-off.json).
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
    d = dt.date.fromisoformat(date)
    if d.weekday() >= 5 or date in PROGRAM["holidays"] or date < PROGRAM["start"]:
        return False
    return not (check_off and is_off(date))


def next_working(date: str, check_off=False) -> str:
    d = dt.date.fromisoformat(date)
    while True:
        d += dt.timedelta(days=1)
        if is_working(d.isoformat(), check_off):
            return d.isoformat()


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
            for slot in ("am", "pm", "talk"):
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
    """Перераховує from/to тем, вважаючи, що date — день програми n (далі лише вихідні й свята)."""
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
    words = set(json.loads((ROOT / "state" / "cards.json").read_text("utf-8")).get("cards", {}))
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
    p = read(PROGRESS / f"{date}-am.json")
    if not p:
        return None
    return {
        "started": p.get("started"), "finished": p.get("finished"), "checked": p.get("checked"),
        "walked": walked(date),
        "parts": [{k: x.get(k) for k in ("id", "type", "status", "heard")} for x in p.get("parts", [])],
        "hard": [{"el": i["el"], "uk": i.get("uk")} for i in p.get("items", []) if i.get("back") or i.get("check") == "hard"],
    }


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
    if "--update-dates" in sys.argv:
        update_dates(date if is_working(date, False) else next_working(date), n)
        print("дати тем оновлено від дня", n)
        return
    state = cardslib.build()
    d0 = dt.date.fromisoformat(PROGRAM["start"])
    week = (dt.date.fromisoformat(date) - d0).days // 7 + 1
    stage = next((w["stage"] for w in PROGRAM["weeks"] if w["n"] == week), None)
    out = {
        "date": date,
        "weekday": dt.date.fromisoformat(date).strftime("%a"),
        "working_day": working,
        "why_not": None if working else ("вихідний (позначено)" if is_off(date) else "до старту програми" if date < PROGRAM["start"] else "субота/неділя чи свято"),
        "day": n,
        "repeat_of": repeat_of,
        "shift_ahead": ahead,
        "previous_lesson": prev,
        "previous_walked": {"am": walked(prev), "pm": walked(prev, "pm")} if prev else None,
        "week": week,
        "stage": stage,
        "week_plan": next((w for w in PROGRAM["weeks"] if w["n"] == week), None),
        "where": locate(n),
        "tomorrow": next_working(date, True),
        "words_per_day": state["pace"]["words_per_day"],
        "due_cards_tonight": [{"el": el, "uk": c["uk"], "level": c["level"], "hard": c["hard"]}
                              for el, c in cardslib.due(state, date, PROGRAM["pace"]["evening_review_max"])],
        "morning": morning(date),
        "lessons_exist": {s: (LESSONS / date / f"{s}.json").exists() for s in ("am", "pm")},
        "used_media": used_media(date),
        "known_words": known_words(date),
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
