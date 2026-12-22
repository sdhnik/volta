"""Volta: важкі слова, рівні цілих конструкцій і справжні факти навчання для реплік Міхаліса.

Нічого не вигадує й не змінює: читає progress/, state/cards.json (через tools/cards.py) і уроки.
Почуте не рахується вивченим: успіх лише тоді, коли після прогулянки зроблено перевірку й пункт не позначено.

  python tools/practice.py [ДАТА] [am|pm]            довідка автору сцени (JSON)
  python tools/practice.py ДАТА СЛОТ --check СЦЕНА.json [...]   звірити сценарій сцени з довідкою

Важкі слова (words):
  * кандидати: sources/hard-words.json (користувач сказав сам) і слова з позначками «важко» у HARD_DAYS різних днів;
  * активних щонайбільше MAX_ACTIVE, на прогулянку щонайбільше MAX_PER_WALK слова;
  * спроби: того ж вечора, наступного дня, через 3, 7 і 14 днів (GAPS);
  * hint — скільки допомоги: 3 = повільно по складах і зразок, 2 = перший склад, 1 = лише ситуація, 0 = без підказок;
    успіх зменшує підказку й подовжує паузу, невдача повертає на крок назад, без перевірки нічого не змінюється;
  * напрямки чергуються: uk-el (сказати грецькою) і el-uk (впізнати);
  * слово закріплене після DONE_OK успіхів без підказок у різні дні, серед них обидва напрямки.

Рівні конструкцій (constructions, ключі з sources/constructions.json): 1 перша зустріч, 2 закріплення,
  3 після трьох спокійних відповідей у різні дні. «Важко» на рівні 3 → 2, двічі поспіль на рівні 2 → 1.
  Перевірки, діагностика й симуляції сюди не входять.
"""
import datetime as dt
import json
import pathlib
import re
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards as cardslib  # noqa: E402
import plan_day  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
GAPS = [0, 1, 3, 7, 14]
MAX_ACTIVE, MAX_PER_WALK, HARD_DAYS, DONE_OK = 3, 2, 3, 3
NEW_IN_STORY = 3  # стільки нових слів дня мають ожити в сценах після карток (бажано 3–4)
CALM_DAYS = 3
STORY_YEARS = 61
SLOTS = {"am": 0, "pm": 1}
WEEKDAYS = "понеділок вівторок середа четвер п'ятниця субота неділя".split()
MONTHS = "січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня".split()


def load(rel):
    return json.loads((ROOT / rel).read_text("utf-8"))


def plus(date, n):
    return (dt.date.fromisoformat(date) + dt.timedelta(days=n)).isoformat()


def before(prog, date, slot):
    """Прогулянка була раніше за (дата, слот)."""
    return (prog.get("date", ""), SLOTS.get(prog.get("slot"), 2)) < (date, SLOTS[slot])


def walks(date, slot):
    out = [p for p in cardslib.load_progress() if p.get("slot") in SLOTS and p.get("started") and before(p, date, slot)]
    return sorted(out, key=lambda p: (p["date"], SLOTS[p["slot"]]))


def is_hard(x):
    """True/False, або None, якщо відповіді ніхто не перевіряв."""
    if x.get("back") or x.get("check") == "hard":
        return True
    return False if x.get("check") == "ok" else None


# ---- важкі слова ----
def candidates(past, cards):
    out = {w["el"]: dict(w, reported=True) for w in load("sources/hard-words.json")["words"]}
    days = {}
    for p in past:
        kinds = {x["id"]: x["type"] for x in p.get("parts", [])}
        for it in p.get("items", []):
            if kinds.get(it.get("part")) in ("words", "review") and is_hard(it):
                days.setdefault(it["el"], set()).add(p["date"])
    for el, d in days.items():
        # картка вже пішла вгору: слово перестало бути важким
        if len(d) >= HARD_DAYS and el not in out and cards.get(el, {}).get("level", 0) < 3:
            out[el] = {"el": el, "uk": cards.get(el, {}).get("uk", ""), "since": max(d), "hard_days": len(d)}
    return out


def word_state(w, past):
    """Проходить усі спроби пригадати слово в сценах і рахує, що робити далі."""
    s = {"step": -1, "hint": 3, "dir": "uk-el", "due": w["since"], "tries": 0, "ok": 0, "unproven": 0, "clean": [], "last": None}
    for p in past:
        rows = [a for a in p.get("asks", []) if a.get("kind") == "recall" and a.get("el") == w["el"]]
        if not rows or p["date"] < w["since"]:
            continue
        s["tries"] += len(rows)
        s["last"] = p["date"]
        marks = [is_hard(a) for a in rows]
        if any(marks):
            s["step"] = max(-1, s["step"] - 1)
            s["hint"] = min(3, s["hint"] + 1)
            s["clean"] = []
            s["due"] = plus(p["date"], p["slot"] == "pm")  # після невдачі зранку ще спроба ввечері
            continue
        if None in marks:  # перевірку пропущено: просто почуте нічого не доводить
            s["unproven"] += 1
            s["due"] = plus(p["date"], p["slot"] == "pm")
            continue
        s["ok"] += 1
        # закріплення рахуємо лише за спробами без підказки
        for a in rows:
            if a.get("hint", 3) == 0 and [p["date"], a.get("dir", "uk-el")] not in s["clean"]:
                s["clean"].append([p["date"], a.get("dir", "uk-el")])
        s["step"] = min(s["step"] + 1, len(GAPS) - 1)
        s["hint"] = max(0, s["hint"] - 1)
        s["dir"] = "el-uk" if s["dir"] == "uk-el" else "uk-el"
        s["due"] = plus(p["date"], GAPS[s["step"]])
    s["done"] = len({d for d, _ in s["clean"]}) >= DONE_OK and len({x for _, x in s["clean"]}) == 2
    return s


def hard_words(past, cards, date):
    rows = []
    for el, w in candidates(past, cards).items():
        s = word_state(w, past)
        rows.append({"el": el, "uk": w["uk"], **({"syllables": w["syllables"]} if w.get("syllables") else {}), "reported": bool(w.get("reported")),
                     "since": w["since"], "hard": cards.get(el, {}).get("hard", 0), **s})
    rows.sort(key=lambda r: (not r["reported"], r["last"] is None, -r["hard"], r["since"]))
    active = [r for r in rows if not r["done"]][:MAX_ACTIVE]
    due = sorted((r for r in active if r["due"] <= date), key=lambda r: (r["due"], not r["reported"]))[:MAX_PER_WALK]
    today = [{"el": r["el"], "uk": r["uk"], "syllables": r.get("syllables"), "dir": r["dir"], "hint": r["hint"],
              # дві спроби, рознесені в межах прогулянки, лише поки потрібні великі підказки
              "tries": 2 if r["hint"] >= 2 else 1} for r in due]
    return {"today": today, "active": active, "waiting": [r["el"] for r in rows if not r["done"]][MAX_ACTIVE:], "done": [r["el"] for r in rows if r["done"]]}


# ---- конструкції ----
def construction_key(el, registry):
    return next((c["key"] for c in registry if any(re.search(p, el or "") for p in c["patterns"])), None)


def question_events(past, registry):
    """[(дата, ключ, важко?)] за всіма прогулянками. Старий прогрес без asks: запитання чули, відповідь не перевірено."""
    for p in past:
        rows = p.get("asks")
        if rows is None:
            lesson = plan_day.read(ROOT / "lessons" / (p.get("lesson") or p["date"]) / f"{p['slot']}.json") or {}
            heard = {x["id"] for x in p.get("parts", []) if x.get("status") == "done"}
            rows = [{"kind": "question", "el": q["el"]} for x in lesson.get("parts", [])
                    if x["type"] == "questions" and x["id"] in heard for q in x["items"] if not q.get("open")]
        seen = {}
        for a in rows:
            if a.get("kind") != "question":
                continue
            key = a.get("key") or construction_key(a.get("el"), registry)
            if key:
                seen.setdefault(key, []).append(is_hard(a))
        for key, marks in seen.items():
            yield p["date"], key, True if any(marks) else None if None in marks else False


def constructions(past, registry):
    out = {c["key"]: {"key": c["key"], "el": c["el"], "uk": c["uk"], "model": c["model"], "step": c["step"],
                      "level": 1, "asked": 0, "hard": 0, "calm_days": [], "row": 0, "last": None} for c in registry}
    for date, key, hard in question_events(past, registry):
        s = out.get(key)
        if not s:
            continue
        s["asked"] += 1
        s["last"] = date
        was = s["level"]
        if was == 1:
            s["level"] = 2
        if hard:
            s["hard"] += 1
            s["calm_days"] = []
            s["row"] += 1
            if was == 3:
                s["level"], s["row"] = 2, 1
            elif was == 2 and s["row"] >= 2:
                s["level"], s["row"] = 1, 0
        elif hard is False:
            s["row"] = 0
            if date not in s["calm_days"]:
                s["calm_days"].append(date)
            if len(s["calm_days"]) >= CALM_DAYS:
                s["level"] = 3
    for s in out.values():
        del s["row"]
    return list(out.values())


# ---- справжні факти ----
def day_uk(date):
    d = dt.date.fromisoformat(date)
    return f"{d.day} {MONTHS[d.month - 1]}"


def story_date(date):
    y, m, d = map(int, date.split("-"))
    if (m, d) == (2, 29):
        m, d = 2, 28  # 61 рік потому року з 29 лютого немає
    return f"{y + STORY_YEARS}-{m:02}-{d:02}"


def facts(past, cards, date, slot):
    """Лише те, що є в даних. id факту сценарій записує в поле facts, --check звіряє."""
    out = []
    add = lambda i, text: out.append({"id": i, "text": text})  # noqa: E731
    if not past:
        return [{"id": "none", "text": "Жодної прогулянки ще не записано: не кажи, що герой щось слухав."}]
    last = past[-1]
    add(f"last:{last['date']}-{last['slot']}", f"Останнє прослухане заняття: {day_uk(last['date'])}, {'ранок' if last['slot'] == 'am' else 'вечір'}, "
        f"«{last.get('title')}», {'дослухано' if last.get('finished') else 'не дослухано'}.")
    add(f"walks:{len(past)}", f"Усього прослухано занять: {len(past)}.")
    minutes = sum(x.get("heard", 0) for p in past for x in p.get("parts", [])) // 60
    add(f"minutes:{minutes}", f"Разом прослухано близько {minutes} хвилин.")
    # пропуски від останнього заняття: робочі дні, коли уроки були, а прогулянок не було
    walked = {p["date"] for p in past}
    d, missed = plus(last["date"], 1), []
    while d < date:
        if plan_day.is_working(d) and d not in walked:
            missed.append(d)
        d = plus(d, 1)
    if missed:
        add(f"missed:{missed[0]}:{len(missed)}", f"Після цього без занять: {', '.join(map(day_uk, missed))}. Не дорікай і не пояснюй це сюжетом.")
    elif (gap := (dt.date.fromisoformat(date) - dt.date.fromisoformat(last["date"])).days) > 1:
        add(f"rest:{gap}", f"Від останнього заняття минуло днів: {gap}, через вихідні чи свято; це не пропуск.")
    if slot == "pm" and last["date"] == date:
        hard = [i for i in last.get("items", []) if is_hard(i)]
        if last.get("checked"):
            add(f"morning_hard:{len(hard)}", f"Зранку важкими позначено {len(hard)}: {'; '.join(i['el'] for i in hard[:6]) or 'нічого'}.")
    now = {el: c for el, c in cards.items() if c["kind"] == "word"}
    for el, c in sorted(now.items(), key=lambda x: -x[1]["hard"])[:5]:
        if c["hard"] >= 2:
            add(f"hard:{el}", f"«{el}» ({c['uk']}) позначено важким стільки разів: {c['hard']}.")
    for el, c in sorted(now.items(), key=lambda x: -x[1]["level"])[:5]:
        if c["level"] >= 2:
            add(f"known:{el}", f"«{el}» ({c['uk']}) уже згадується: рівень {c['level']} з 6" + (", а спершу було важким." if c["hard"] else "."))
    times = {}
    for p in past:
        for x in p.get("parts", []):
            for src in [x["media"]] if isinstance(x.get("media"), str) else x.get("media") or []:
                if src.startswith("neohel-a2/cd/") and x.get("status") == "done":
                    times[src] = times.get(src, 0) + 1
    for src, n in sorted(times.items(), key=lambda x: -x[1])[:3]:
        if n > 1:
            add(f"track:{pathlib.PurePath(src).stem}:{n}", f"Запис NeoHel {pathlib.PurePath(src).stem} прослухано стільки разів: {n}.")
    return out


def talks(date, slot):
    """Розмови з Claude, які вже відбулися: незрозумілі запитання (asks) рахуються конструкціям як «важко»."""
    return [dict(p, asks=p.get("asks", [])) for p in cardslib.load_progress() if p.get("slot") == "talk" and before(p, date, slot)]


def talk_facts(date, slot):
    """Остання розмова: лише те, що записано в підсумку. Вимову не згадуємо ніколи: Claude бачив тільки текст."""
    out = []
    past = talks(date, slot)
    planned = sorted(f.parent.name for f in (ROOT / "lessons").glob("20*/talk.json")
                     if f.parent.name < date and json.loads(f.read_text("utf-8")).get("mode") == "page")
    if planned and planned[-1] not in {p["date"] for p in past}:
        out.append({"id": f"talk_missed:{planned[-1]}", "text": f"Розмова {day_uk(planned[-1])} не відбулася або її підсумку немає: не кажи, що герой щось дізнався. Не дорікай."})
    if not past or not past[-1].get("kind"):
        return out
    p = past[-1]
    d, h = p["date"], p.get("help") or {}
    total = len(p.get("got", [])) + len(p.get("missed", []))
    add = lambda i, text: out.append({"id": f"{i}:{d}", "text": text})  # noqa: E731
    add("talk", f"Розмова {day_uk(d)}: приблизно {max(1, round(p.get('seconds', 0) / 60))} хв, реплік героя {p.get('turns', 0)}"
        + (f", дізнався {len(p['got'])} з {total}" if total else "") + f"; підказок {h.get('hint', 0)}, прохань повторити чи сповільнити {h.get('repeat', 0) + h.get('slow', 0)}.")
    for name, key, text in (("talk_words", "hard_words", "Складні слова в розмові"), ("talk_errors", "errors", "Виправлено після розмови")):
        rows = [x.get("el") or x.get("right") for x in p.get(key, [])]
        if rows:
            add(name, f"{text}: {'; '.join(rows)}.")
    if p.get("constructions"):
        add("talk_good", f"Правильно вжито в розмові: {'; '.join(p['constructions'])}.")
    if p.get("next"):
        add("talk_next", f"Порада після розмови: {' '.join(p['next'])}")
    return out


def vocabulary(cards, date, slot):
    """Слова, які Міхаліс може вставляти без перекладу, і нові слова дня, яких до карток вживати не можна."""
    today = []
    lesson = plan_day.read(ROOT / "lessons" / date / "am.json") or {}
    for p in lesson.get("parts", []):
        if p["type"] == "words":
            today += [i["el"] for i in p["items"]]
    word = {el: c for el, c in cards.items() if c["kind"] == "word"}
    ready = [el for el, c in word.items() if c["level"] >= 1]
    return {"ready": ready, "learning": [el for el, c in word.items() if c["level"] == 0 and el not in today],
            "new_today": today, "new_rule": "до частини «нові слова» не вживати" if slot == "am" else "можна як повторення, лише з опорою на контекст"}


def brief(date, slot):
    past = walks(date, slot)
    cards = cardslib.build()["cards"]
    return {"date": date, "slot": slot, "story_date": story_date(date), "story_date_uk": f"{day_uk(story_date(date))} {story_date(date)[:4]}",
            "story_weekday": WEEKDAYS[dt.date.fromisoformat(story_date(date)).weekday()],
            "facts": facts(past, cards, date, slot) + talk_facts(date, slot), "hard_words": hard_words(past, cards, date),
            "constructions": constructions(sorted(past + talks(date, slot), key=lambda p: (p["date"], SLOTS.get(p["slot"], 2))), load("sources/constructions.json")["constructions"]),
            "vocabulary": vocabulary(cards, date, slot),
            "limits": {"level1_per_scene": 2, "level1_per_walk": 3, "hard_words_per_walk": MAX_PER_WALK}}


def cues_of(scene):
    """Запитання сцени: з готового опису звуку (cues) або зі сценарію (кроки ["Q", ключ, рівень] і ["cue", {…}])."""
    cues = scene.get("cues")
    if cues is None:
        cues = [{"kind": "question", "key": s[1], "level": s[2]} if s[0] == "Q" else s[1]
                for s in scene.get("steps", []) if s and s[0] in ("Q", "cue")]
    return [c for c in cues if c.get("kind") in ("question", "recall", "find")]


def check(scenes, b):
    """Помилки сценаріїв однієї прогулянки відносно довідки. Тексти сцен не друкує: лише номер запитання."""
    errors, warns = [], []
    known = {f["id"] for f in b["facts"]}
    levels = {c["key"]: c["level"] for c in b["constructions"]}
    due = {w["el"]: w for w in b["hard_words"]["today"]}
    first, tries = 0, {}
    for s in scenes:
        sid = s.get("id")
        if s.get("date") != b["date"]:
            errors.append(f"{sid}: date {s.get('date')}, а сцена звучатиме {b['date']}: перезбери з новою датою")
        for f in s.get("facts", []):
            if f not in known:
                errors.append(f"{sid}: факту {f} немає в даних (або він застарів)")
        here = 0
        for i, c in enumerate(cues_of(s)):
            if c["kind"] == "question":
                if c.get("key") not in levels:
                    errors.append(f"{sid}: запитання {i + 1}: ключа {c.get('key')} немає в sources/constructions.json")
                elif c.get("level") != levels[c["key"]]:
                    warns.append(f"{sid}: запитання {i + 1} ({c['key']}): рівень {c.get('level')}, за історією {levels[c['key']]}")
                here += c.get("level") == 1
            elif c["kind"] == "recall":
                tries[c["el"]] = tries.get(c["el"], 0) + 1
                w = due.get(c["el"])
                if w and (c.get("hint") != w["hint"] or c.get("dir") != w["dir"]) and tries[c["el"]] == 1:
                    warns.append(f"{sid}: «{c['el']}»: за історією напрямок {w['dir']}, підказка {w['hint']}")
        if here > b["limits"]["level1_per_scene"]:
            errors.append(f"{sid}: запитань рівня 1 — {here}, можна 2 на сцену")
        first += here
    new = b.get("vocabulary", {}).get("new_today", [])
    if new:
        used = {w for s in scenes for w in s.get("words", [])}
        for s in scenes:
            if s.get("place") == "start" and s.get("words") and b["slot"] == "am":
                errors.append(f"{s.get('id')}: нові слова дня звучать до карток")
        if used - set(new):
            errors.append(f"words: {', '.join(sorted(used - set(new)))} немає серед нових слів дня")
        if b["slot"] == "am" and len(used & set(new)) < min(NEW_IN_STORY, len(new)):
            warns.append(f"нових слів дня у сценах {len(used & set(new))}, треба 3–4: {'; '.join(new)}")
    if first > b["limits"]["level1_per_walk"]:
        errors.append(f"запитань рівня 1 на прогулянку {first}, можна 3")
    for el, w in due.items():
        if not tries.get(el):
            warns.append(f"важке слово «{el}» сьогодні на черзі, а спроби немає")
        elif tries[el] > w["tries"]:
            warns.append(f"«{el}»: спроб {tries[el]}, досить {w['tries']}")
    return errors, warns


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    now = dt.datetime.now(ZoneInfo("Asia/Nicosia"))
    date = args[0] if args else now.date().isoformat()
    slot = args[1] if len(args) > 1 else ("am" if now.hour < 12 else "pm")
    b = brief(date, slot)
    if "--check" not in sys.argv:
        print(json.dumps(b, ensure_ascii=False, indent=1))
        return
    errors, warns = check([json.loads(pathlib.Path(f).read_text("utf-8")) for f in args[2:]], b)
    for e in errors:
        print("ПОМИЛКА", e)
    for w in warns:
        print("увага", w)
    if not errors and not warns:
        print("сцени збігаються з історією навчання")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
