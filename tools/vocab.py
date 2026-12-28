"""Volta: черга слів на урок. Звідки її брати, задає program.json → vocab_source:

  "cards"   правила з tools/cards.py (резервний режим)
  "lexeis"  спільне ядро Λέξεις (приватний репозиторій lexeis-data поруч або за адресою LEXEIS_DIR)

Якщо ядро недоступне, зламане чи відповіло щось не те, черга береться з резервного режиму, а урок пишеться далі.
Обидва режими тримають ті самі межі: без реплік діалогів, без пасивних слів, без рівня за неперевірене,
ранок до 9 карток, вечір до 30 показів, у пʼятницю жодного нового слова.
Відповідь лише друкується: у публічний репозиторій її не зберігаємо.

  python tools/vocab.py ДАТА [--slot am|pm] [--source cards|lexeis]
"""
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards as cardslib  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
MORNING, MORNING_FROM, EVENING, ACTIVE = 9, 25, 30, 3
TIMEOUT = 60


def lessons(date: str):
    for slot in ("am", "pm"):
        f = ROOT / "lessons" / date / f"{slot}.json"
        if f.exists():
            yield slot, json.loads(f.read_text("utf-8"))


def active_words(date: str):
    return [i for _, x in lessons(date) for p in x.get("parts", []) if p.get("type") == "words" for i in p.get("items", []) if i.get("target") == "active"]


def seven_days(date: str):
    """Кому сьогодні належить перевірка через сім днів, за тими самими правилами, що й у ядрі (lexeis/probes.py).

    Рахуємо від дня, коли слово справді вперше прозвучало (файл прогресу), а не від дати уроку: пропущений чи недослуханий
    урок перевірки не створює. З неробочого дня перевірка переходить на наступний робочий; пропущену питаємо до десятого дня.
    """
    program, off = json.loads((ROOT / "program.json").read_text("utf-8")), cardslib.off_days()
    add = lambda d, n: (dt.date.fromisoformat(d) + dt.timedelta(days=n)).isoformat()
    working = lambda d: cardslib.walk_day(program, d) and d not in off
    first, done = {}, set()
    for prog in cardslib.load_progress():
        if prog["date"] >= date or prog.get("slot") not in ("am", "pm"):
            continue
        f = ROOT / "lessons" / (prog.get("lesson") or prog["date"]) / f"{prog['slot']}.json"
        parts = {p.get("id"): p for p in json.loads(f.read_text("utf-8")).get("parts", [])} if f.exists() else {}
        kinds = {p["id"]: p["type"] for p in prog.get("parts", [])}
        for i in prog.get("items", []):
            el, part = i.get("el"), parts.get(i.get("part"), {})
            src = next((x for n, x in enumerate(part.get("items", [])) if n == i.get("item") and x.get("el") == el), {})
            if el not in first:
                new = kinds.get(i.get("part")) == "words" and src.get("target") == "active"
                first[el] = {"el": el, "uk": i.get("uk", ""), "introduced": prog["date"]} if new else None
            if part.get("probe") == "d7" and (i.get("answer") or i.get("check") or "untested") != "untested":
                done.add(el)
    out = []
    for el, x in first.items():
        if not x or el in done:
            continue
        plan = add(x["introduced"], 7)
        while not working(plan) and plan < add(x["introduced"], 30):
            plan = add(plan, 1)
        if plan <= date <= add(x["introduced"], 10):
            out.append((plan, x))
    return [x for _, x in sorted(out, key=lambda r: (r[0], r[1]["introduced"], r[1]["el"]))]


def reserve(date: str, slot="am", reason=None):
    """Черга з cards.py у тому самому вигляді, що й від ядра."""
    rows = cardslib.due(cardslib.build(), date, 9999)
    waiting = seven_days(date)  # після перерви їх буває більше, ніж місць: решта чекає завтра, у звичайну чергу не йде
    probe = waiting[:MORNING] if slot == "am" else []
    asked = {x["el"] for x in (waiting if slot == "am" else [])} | {i["el"] for i in active_words(date)}  # активні слова дня питають окремою частиною
    rows = [{"el": el, "uk": c["uk"] or c.get("note", ""), "kind": c["kind"], "level": c["level"], "due": c["due"], "hard": c["hard"]}
            for el, c in rows if el not in asked]
    n = max(0, MORNING - len(probe)) if slot == "am" and len(rows) + len(probe) > MORNING_FROM else 0
    room = EVENING - len(active_words(date))
    later = len(rows[n + room:])
    friday = dt.date.fromisoformat(date).weekday() == 4
    return {"schema": 1, "source": "cards", **({"fallback_reason": reason} if reason else {}), "date": date, "slot": slot, "probe": probe,
            "morning": rows[:n], "evening": rows[n:n + room], "later": later, "overload": later > 0,
            "active_per_day": 0 if friday else max(0, ACTIVE - (later > 15) - (later > 30) - (later > 45)), "focus": [], "targets": {},
            "limits": {"morning_cards": MORNING, "morning_minutes": 3, "evening_shows": EVENING, "evening_minutes": 10}}


def problems(q, date: str, slot: str):
    """Чому відповіді ядра не можна довіряти. Порожній список: можна."""
    if not isinstance(q, dict) or q.get("schema") != 1:
        return ["невідомий формат"]
    bad = []
    if (q.get("date"), q.get("slot")) != (date, slot):
        bad.append("черга на іншу дату чи прогулянку")
    lists = [q.get(k) for k in ("probe", "morning", "evening")]
    if any(not isinstance(x, list) or any(not isinstance(i, dict) or not i.get("el") for i in x) for x in lists):
        return bad + ["немає списків карток"]
    els = [i["el"] for x in lists for i in x]
    if len(els) != len(set(els)):
        bad.append("картка двічі")
    if len(lists[0]) + len(lists[1]) > MORNING or len(lists[2]) > EVENING:
        bad.append("більше карток, ніж дозволено")
    if not isinstance(q.get("active_per_day"), int) or not 0 <= q["active_per_day"] <= ACTIVE:
        bad.append("неможлива кількість активних слів")
    return bad


def core(date: str, slot="am"):
    """Черга від ядра або пояснення, чому її немає."""
    home = pathlib.Path(os.environ.get("LEXEIS_DIR") or ROOT.parent / "lexeis-data")
    if not (home / "lexeis").is_dir():
        return None, f"немає ядра: {home}"
    try:
        r = subprocess.run([sys.executable, "-m", "lexeis", "plan", "--volta", str(ROOT), "--date", date, "--slot", slot],
                           cwd=home, capture_output=True, text=True, timeout=TIMEOUT)
        if r.returncode:
            return None, "ядро завершилося з помилкою: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200]
        q = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return None, f"ядро не відповіло: {type(e).__name__}"
    bad = problems(q, date, slot)
    return (None, "відповідь ядра відхилено: " + ", ".join(bad)) if bad else (q, None)


def queue(date: str, slot="am", source=None):
    source = source or json.loads((ROOT / "program.json").read_text("utf-8")).get("vocab_source", "cards")
    if source != "lexeis":
        return reserve(date, slot)
    q, reason = core(date, slot)
    return q or reserve(date, slot, reason)


def plain(s):
    d = unicodedata.normalize("NFD", s.lower())
    w = re.findall(r"[^\W\d_]+", "".join(c for c in d if not unicodedata.combining(c)).replace("ς", "σ"))
    return w[1:] if len(w) > 1 and w[0] in ("ο", "η", "το", "οι", "τα") else w


def strings(x):
    if isinstance(x, str):
        yield x
    else:
        for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
            yield from strings(v)


def says(x, el):
    want = plain(el)
    return any(w[i:i + len(want)] == want for t in strings(x) for w in [plain("ο " + t)] for i in range(len(w) - len(want) + 1))


def check(lesson):
    """Помилки уроку за правилами черги. Викликає check_lesson.py."""
    date, slot, parts = lesson.get("date", ""), lesson.get("slot"), lesson.get("parts", [])
    if date < "2026-12-28":
        return []
    bad, state, passive = [], cardslib.build()["cards"], cardslib.passive_words(date)
    review = [i for p in parts if p.get("type") == "review" for i in p.get("items", [])]
    for i in review:
        c = state.get(i.get("el"))
        if c and c["kind"] == "phrase" and not c.get("queued"):
            bad.append(f"репліка діалогу в повторенні: {i['el']}")
        if i.get("el") in passive:
            bad.append(f"слово лише для розуміння в повторенні: {i['el']}")
    top = MORNING if slot == "am" else EVENING
    if len(review) > top:
        bad.append(f"повторення: {len(review)} карток, можна до {top}")
    els = [i.get("el") for i in review]
    bad += [f"картка двічі в повторенні: {el}" for el in sorted({e for e in els if els.count(e) > 1})]
    active = [i for p in parts if p.get("type") == "words" for i in p.get("items", []) if i.get("target") == "active"]
    if len(active) > ACTIVE:
        bad.append(f"активних слів {len(active)}, можна до {ACTIVE}")
    if dt.date.fromisoformat(date).weekday() == 4 and not lesson.get("repeat_of") and any(p.get("type") == "words" for p in parts):
        bad.append("у пʼятницю нових слів немає")
    for n, p in enumerate(parts):
        for i in p.get("items", []) if p.get("probe") else []:
            if says(i.get("uk", ""), i["el"]):
                bad.append(f"підказка перевірки містить відповідь: {i['el']}")
            shown = [x.get("title") or x.get("id") for x in parts[:n] if says(x, i["el"])]
            if shown:
                bad.append(f"до перевірки «{i['el']}» уже звучить у частині «{shown[0]}»")
    return bad


if __name__ == "__main__":
    args = sys.argv[1:]
    opt = lambda k, d=None: args[args.index(k) + 1] if k in args else d
    print(json.dumps(queue(args[0], opt("--slot", "am"), opt("--source")), ensure_ascii=False, indent=1))
