"""Volta: перераховує картки повторення з усього прогресу.

Читає progress/<дата>-<am|pm>.json (файли з "_" на початку пробні, -off.json — вихідні;
прогулянки, початі раніше за свою дату, теж пробні й не рахуються)
і рахує з нього стан карток. Рівні в публічний репозиторій не пишемо: файл для телефона складає щодня
приватне ядро (lexeis-data, derived/volta-cards.json), а state/cards.json лишився таким, як був 25 грудня 2026.
Самооцінки з 26 грудня 2026 телефон пише лише в приватний репозиторій (див. progress_file). Ключ картки — грецький текст (el).

Розмова з Claude (progress/<дата>-talk.json): правильні фрази з errors і doubts з mine: true
стають картками kind "talk" (одразу «важко»); нові слова з words — картки kind "word". З program.daily_from нова картка з розмови
чекає (waiting), доки урок не введе її в межах денної порції активних; картка, яка вже була в повтореннях, повторюється завтра.
У talk-карток uk порожній, а note = пояснення помилки: переклад пише Claude, коли кладе їх у плейлист.

Правила (program.json → pace):
  * картка з'являється, коли слово чи репліку вперше почуто;
  * «не згадав» у перевірці повертає рівень 0 і повтор на завтра;
  * «назад» у дорозі (поле back) — окремий сигнал повторного прослуховування: рівня, дати й статистики не змінює;
  * згадане в перевірці піднімає рівень на 1 (не частіше разу на день), якщо повтор уже настав
    або рівень 0; наступний повтор через intervals[рівень-1] днів: 1-2-4-8-16;
  * рівень 6 = вивчено: контрольний повтор через 32 дні;
  * пропущене не змінює нічого: картка лишається на свою дату;
  * не перевірене (перевірку пропущено або відповіді немає) теж не змінює нічого;
  * «З підказкою» (поле answer: hint) не піднімає й не скидає рівень, повтор завтра;
  * повтор за диктором у шедоуінгу не є пригадуванням: репліки діалогів мають історію, але в чергу не стають.

Темп нових слів: старт words_per_day.start; після кожного завершеного тижня програми
частка «важко» серед слів (частини words і review, без реплік діалогів) < hard_low додає step, > hard_high знімає step, у межах min…max.
Але якщо за тиждень понад skip_checks_max завершених прогулянок без перевірки, темп не росте: мовчання в дорозі
без перевірки не означає, що все легко (знизити темп можна й тоді).

Запуск:
  python tools/cards.py              скільки карток і нових слів на день (нічого не записує)
  python tools/cards.py --due ДАТА   показати картки на повторення на дату (для вечірнього плейлиста)
"""
import datetime as dt
import json
import os
import re
import pathlib
import sys
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROGRESS = ROOT / "progress"
PROGRAM = json.loads((ROOT / "program.json").read_text("utf-8"))
PACE = PROGRAM["pace"]
STRICT = True  # правила Λέξεις 0.2: ядро звіряє з ними свій перерахунок
INTERVALS = PACE["intervals"]  # [1, 2, 4, 8, 16, 32]
LEARNED = len(INTERVALS)  # рівень 6


def day(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def plus(s: str, n: int) -> str:
    return (day(s) + dt.timedelta(days=n)).isoformat()


def private_progress() -> pathlib.Path:
    """Повні файли прогулянок: самооцінки й результати лежать у приватному lexeis-data (поруч або за адресою LEXEIS_DIR)."""
    return pathlib.Path(os.environ.get("LEXEIS_DIR") or ROOT.parent / "lexeis-data") / "data" / "volta" / "progress"


def progress_file(name: str):
    """Файл прогресу: приватна повна версія, інакше публічна (стара повна або нова без відповідей)."""
    for p in (private_progress() / name, PROGRESS / name):
        if p.exists():
            return json.loads(p.read_text("utf-8"))
    return None


def answers_missing():
    """Прогулянки, відповіді яких ще не видно: публічний файл посилається на приватний, а його немає."""
    here = {p.name: p for p in PROGRESS.glob("20*.json")}
    return sorted(n[:-5] for n, p in here.items() if not (private_progress() / n).exists() and json.loads(p.read_text("utf-8")).get("private"))


def load_progress():
    files = []
    names = {p.name for d in (PROGRESS, private_progress()) for p in d.glob("*.json")}
    for name in sorted(names):
        if name.startswith("_") or name.endswith("-off.json"):
            continue
        data = progress_file(name)
        # прогулянку почато раніше за день уроку — це перевірка наперед, не навчання (як walked() у plan_day)
        started = data.get("started") or ""
        if data.get("slot") in ("am", "pm") and started and started[:10] < data.get("date", ""):
            continue
        files.append(data)
    # ранок, вечір, потім розмова
    order = {"am": 0, "pm": 1, "talk": 2}
    files.sort(key=lambda d: (d.get("date", ""), order.get(d.get("slot"), 1)))
    return files


def walk_day(program: dict, date: str) -> bool:
    """Чи є цього дня прогулянки за програмою (без позначених вихідних).

    З program.daily_from щодня до екзамену, також у вихідні й свята; раніше лише пн–пт без свят."""
    if date >= program.get("exam", "9999"):
        return False
    if date >= program.get("daily_from", "9999"):
        return True
    return day(date).weekday() < 5 and date not in program.get("holidays", {})


def off_days():
    out = set()
    for p in PROGRESS.glob("*-off.json"):
        data = json.loads(p.read_text("utf-8"))
        if data.get("off"):
            out.add(data["date"])
    return out


GREEK = re.compile("[\u0370-\u03ff\u1f00-\u1fff]")


def talk_cards(cards, prog):
    """Картки з підсумку розмови: помилки (і сумнівні, позначені «моя помилка») та нові слова."""
    date = prog["date"]
    wait = date >= PROGRAM.get("daily_from", "9999")
    phrases = [(e.get("right"), e.get("why", "")) for e in prog.get("errors", [])]
    phrases += [(d.get("maybe"), "") for d in prog.get("doubts", []) if d.get("mine")]
    for el, why in phrases:
        if not el or not GREEK.search(el):  # «maybe» буває поясненням, а не фразою
            continue
        c = cards.get(el)
        fresh = c is None or c.get("waiting") or (c["kind"] == "phrase" and not c.get("queued"))
        if c is None:
            c = cards[el] = {"uk": "", "kind": "talk", "added": date, "level": 0, "due": date, "seen": 0, "hard": 0}
        if why:
            c["note"] = why
        c["hard"] += 1
        c["level"] = 0
        c["due"] = plus(date, 1)
        c["queued"] = True  # виправлена фраза стає в чергу, навіть якщо раніше була реплікою діалогу
        c.pop("learned", None)
        if wait and fresh:
            c["waiting"] = True
    for w in prog.get("words", []):
        el = w.get("el")
        if el and el not in cards:
            cards[el] = {"uk": w.get("uk", ""), "kind": "word", "added": date, "level": 0, "due": plus(date, 1), "seen": 0, "hard": 0, **({"waiting": True} if wait else {})}


def build():
    cards = {}
    by_week = {}  # тиждень програми → [усього, важко]
    unchecked = {}  # тиждень програми → завершені прогулянки без перевірки
    start = day(PROGRAM["start"])
    for prog in load_progress():
        date = prog["date"]
        if prog.get("slot") == "talk":
            talk_cards(cards, prog)
            continue
        if prog.get("slot") == "desk":  # за столом: результат для звіту, не картки
            continue
        if prog.get("finished") and not prog.get("checked"):
            w = (day(date) - start).days // 7 + 1
            unchecked[w] = unchecked.get(w, 0) + 1
        kinds = {p["id"]: p["type"] for p in prog.get("parts", [])}
        for it in prog.get("items", []):
            el = it.get("el")
            if not el:
                continue
            # «назад» у дорозі (back) — лише повторне прослуховування: причиною міг бути шум, а не памʼять
            answer = it.get("answer")  # три відповіді для активних і повторених слів; решта — двійкова перевірка
            hard = answer in ("hint", "miss") if answer else it.get("check") == "hard"
            tested = answer != "untested" and bool(answer or it.get("check"))
            shadow = kinds.get(it.get("part")) == "dialogue"
            c = cards.get(el)
            if c is None:
                kind = "phrase" if shadow else "word"
                c = cards[el] = {"uk": it.get("uk", ""), "kind": kind, "added": date, "level": 0, "due": date, "seen": 0, "hard": 0}
            c["uk"] = c["uk"] or it.get("uk", "")
            if not shadow and c.pop("waiting", None):  # урок увів фразу з розмови: далі звичайна картка
                c["due"] = date
            c["seen"] += 1
            if not tested:
                continue
            c["hard"] += hard
            if shadow:
                continue
            if answer == "hint":
                c["due"] = plus(date, 1)
            elif hard:
                c["level"] = 0
                c["due"] = plus(date, 1)
                c.pop("learned", None)
            elif c.get("last") != date and (c["due"] <= date or c["level"] == 0):
                c["level"] = min(c["level"] + 1, LEARNED)
                c["due"] = plus(date, INTERVALS[c["level"] - 1])
                if c["level"] == LEARNED:
                    c["learned"] = True
            c["last"] = date
            # темп нових слів рахуємо лише за словами: репліки діалогів рідко позначають «важко»
            if kinds.get(it.get("part")) in ("words", "review"):
                w = (day(date) - start).days // 7 + 1
                stat = by_week.setdefault(w, [0, 0])
                stat[0] += 1
                stat[1] += hard

    # темп нових слів за завершеними тижнями
    wp = PACE["words_per_day"]
    words = wp["start"]
    today = dt.datetime.now(ZoneInfo("Asia/Nicosia")).date()  # нічний запуск о 2:47 за Нікосією, не UTC
    current_week = (today - start).days // 7 + 1
    history = []
    for w in sorted(by_week):
        if w >= current_week:
            continue
        total, hard = by_week[w]
        share = hard / total if total else 0
        skipped = unchecked.get(w, 0)
        if share < wp["hard_low"] and skipped <= wp.get("skip_checks_max", 2):
            words = min(wp["max"], words + wp["step"])
        elif share > wp["hard_high"]:
            words = max(wp["min"], words - wp["step"])
        history.append({"week": w, "items": total, "hard_share": round(share, 2), "unchecked": skipped, "words_per_day": words})

    return {
        "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "fields": {
            "level": "0–6; 6 = вивчено",
            "due": "дата наступного повторення",
            "kind": "word — слово, phrase — репліка діалогу, talk — виправлена фраза з розмови з Claude (note = чому)",
        },
        "pace": {"words_per_day": words, "weeks": history},
        "off": sorted(off_days()),
        "waiting": sum(bool(c.get("waiting")) for c in cards.values()),
        "cards": dict(sorted(cards.items(), key=lambda kv: (kv[1]["added"], kv[0]))),
    }


def passive_words(date: str):
    """Слова, які зараз лише для розуміння. Важить остання позначка: слово може стати активним і навпаки.

    Позначки: target у словах дня та повторенні й targets у корені уроку (зміни статусу, які переказало ядро Λέξεις)."""
    status = {}
    for f in sorted((ROOT / "lessons").glob("20*/*.json")):
        if f.parent.name > date or f.stem not in ("am", "pm"):
            continue
        lesson = json.loads(f.read_text("utf-8"))
        for p in lesson.get("parts", []):
            if p.get("type") in ("words", "review"):
                status.update({i["el"]: i["target"] for i in p.get("items", []) if i.get("target")})
        status.update(lesson.get("targets") or {})
    return {el for el, v in status.items() if v == "passive"}


def due(state: dict, date: str, limit: int):
    """Картки на повторення: спершу прострочені й важкі, потім за рівнем."""
    skip = passive_words(date)
    cards = [(el, c) for el, c in state["cards"].items() if (c["kind"] != "phrase" or c.get("queued")) and not c.get("waiting") and el not in skip]
    rows = [(el, c) for el, c in cards if c["due"] <= date and not c.get("learned")]
    rows += [(el, c) for el, c in cards if c.get("learned") and c["due"] <= date]
    rows.sort(key=lambda r: (r[1]["level"], r[1]["due"], -r[1]["hard"]))
    return rows[:limit]


if __name__ == "__main__":
    state = build()
    if "--due" in sys.argv:
        date = sys.argv[sys.argv.index("--due") + 1]
        for el, c in due(state, date, PACE["evening_review_max"]):
            print(f"{c['due']}  р{c['level']}  {el}  —  {c['uk'] or '(переклад напиши сам) ' + c.get('note', '')}")
        sys.exit(0)
    active = sum(1 for c in state["cards"].values() if not c.get("learned"))
    print(f"карток: {len(state['cards'])}, у повтореннях: {active}, слів на день: {state['pace']['words_per_day']}")
