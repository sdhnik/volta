"""Volta: звіт за фактичними результатами (редакція 2 програми).

Читає progress/<дата>-<am|pm|talk>.json і state/cards.json (через tools/cards.py) і друкує Markdown.

  python tools/report.py --load   [ДО]   оцінка навантаження карток (8 січня): частка «важко» по тижнях,
                                         тривалість повторення, темп нових слів, прогулянки без перевірки
  python tools/report.py --review [ДО]   матеріали до перегляду програми (29–31 січня): усе з --load плюс
                                         діагностики, перевірки на новому сюжеті, непідготовлені запитання, розмови
  python tools/report.py --story  [ДО]   навчальна користь серіалу: відповіді в сценах, важкі слова, конструкції,
                                         дослуховування, порівняння з уроками без сцен (без жодних сюжетних подробиць)
  --out ФАЙЛ                             записати у файл замість stdout

«Важко» — це позначка користувача («назад» у дорозі або тап у перевірці), а не неправильна відповідь,
тому точність карток звіт не вказує. Правильність є лише там, де є ключ: завдання іспиту (поле exam
у прогресі) і чи вдалося відповісти на непідготовлене запитання (поле open).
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
PROGRAM = json.loads((ROOT / "program.json").read_text("utf-8"))
START = dt.date.fromisoformat(PROGRAM["start"])


def week_of(date: str) -> int:
    return (dt.date.fromisoformat(date) - START).days // 7 + 1


def week_range(n: int) -> str:
    a = START + dt.timedelta(days=7 * (n - 1))
    b = a + dt.timedelta(days=4)
    return f"{a:%d.%m}–{b:%d.%m}"


def lesson_part(date: str, slot: str, pid: str):
    f = LESSONS / date / f"{slot}.json"
    if not f.exists():
        return {}
    return next((p for p in json.loads(f.read_text("utf-8")).get("parts", []) if p.get("id") == pid), {})


def collect(until: str):
    walks, talks = [], []
    for prog in cardslib.load_progress():
        if prog.get("date", "") > until or prog.get("date", "") < PROGRAM["start"]:
            continue
        if prog.get("slot") == "desk":  # за столом: окремо, див. desk_section
            continue
        (talks if prog.get("slot") == "talk" else walks).append(prog)
    return walks, talks


def collect_desk(until: str):
    return [p for p in cardslib.load_progress() if p.get("slot") == "desk" and PROGRAM["start"] <= p.get("date", "") <= until]


def desk_section(desks):
    out = ["## За столом: аудіювання з фото", ""]
    done = [d for d in desks if d.get("checked") and d.get("items")]
    if not done:
        return out + ["Вправ за столом ще не було (або відповіді не перевірено).", ""]
    out += ["| Дата | Вправа | Правильно | Діалоги з помилкою |", "|---|---|---|---|"]
    for d in done:
        out.append(f"| {d['date']} | {d.get('title') or d.get('kind', '')} | {d['right']} з {d['items']} | {', '.join(str(i + 1) for i in d.get('wrong', [])) or '—'} |")
    tot, ok = sum(d["items"] for d in done), sum(d["right"] for d in done)
    return out + ["", f"Разом {ok} з {tot} ({ok / tot:.0%}).", ""]


def load_section(walks, until):
    state = cardslib.build()
    rows = {}
    for w in walks:
        n = week_of(w["date"])
        r = rows.setdefault(n, {"walks": 0, "finished": 0, "checked": 0, "words": 0, "hard": 0, "phrases": 0, "phrases_hard": 0, "review_sec": 0, "review_walks": 0})
        r["walks"] += 1
        r["finished"] += bool(w.get("finished"))
        r["checked"] += bool(w.get("checked"))
        kinds = {p["id"]: p["type"] for p in w.get("parts", [])}
        rev = sum(p.get("heard", 0) for p in w.get("parts", []) if p.get("type") == "review")
        if rev:
            r["review_sec"] += rev
            r["review_walks"] += 1
        for it in w.get("items", []):
            hard = bool(it.get("back")) or it.get("check") == "hard"
            if kinds.get(it.get("part")) in ("words", "review"):
                r["words"] += 1
                r["hard"] += hard
            elif kinds.get(it.get("part")) == "dialogue":
                r["phrases"] += 1
                r["phrases_hard"] += hard
    wp = PROGRAM["pace"]["words_per_day"]
    out = ["## Навантаження карток", "",
           f"Пороги: менше {wp['hard_low']:.0%} «важко» — +{wp['step']} слова, понад {wp['hard_high']:.0%} — −{wp['step']}; межі {wp['min']}–{wp['max']}. "
           "«Важко» — твоя позначка, не помилка, тому точність тут не рахується.", "",
           "| Тиждень | Прогулянок | Перевірено | Слова: «важко» | Репліки: «важко» | Повторення, хв за прогулянку |",
           "|---|---|---|---|---|---|"]
    for n in sorted(rows):
        r = rows[n]
        share = f"{r['hard']} з {r['words']} ({r['hard'] / r['words']:.0%})" if r["words"] else "—"
        ph = f"{r['phrases_hard']} з {r['phrases']} ({r['phrases_hard'] / r['phrases']:.0%})" if r["phrases"] else "—"
        rev = f"{r['review_sec'] / 60 / r['review_walks']:.1f}" if r["review_walks"] else "—"
        out.append(f"| {n} ({week_range(n)}) | {r['walks']} | {r['checked']} з {r['finished']} | {share} | {ph} | {rev} |")
    active = sum(1 for c in state["cards"].values() if not c.get("learned"))
    due = len(cardslib.due(state, until, 10_000))
    out += ["", f"Карток усього {len(state['cards'])}, у повтореннях {active}, на повторення до {until}: {due}. "
            f"Темп нових слів зараз: {state['pace']['words_per_day']} на день.", ""]
    hist = state["pace"]["weeks"]
    if hist:
        out.append("Темп за завершеними тижнями: " + "; ".join(
            f"тиждень {h['week']}: «важко» {h['hard_share']:.0%}, без перевірки {h['unchecked']} → {h['words_per_day']}" for h in hist) + ".")
        out.append("")
    return out


def exam_section(walks):
    diag, checks, opens = [], [], []
    for w in walks:
        for e in w.get("exam", []):
            part = lesson_part(w["date"], w["slot"], e["part"])
            row = dict(e, date=w["date"], slot=w["slot"], title=part.get("title", ""))
            (diag if e.get("diagnostic") else checks).append(row)
        for o in w.get("open", []):
            opens.append(dict(o, date=w["date"]))
    out = ["## Діагностики", ""]
    if diag:
        out += ["| Дата | Діагностика | Завдання | Правильно |", "|---|---|---|---|"]
        for r in diag:
            out.append(f"| {r['date']} | {r['diagnostic']} | {r['task']} | {r['right']} з {r['heard']} |")
    else:
        out.append("Результатів діагностик ще немає (або перевірку після прогулянки пропущено).")
    dopen = [o for o in opens if o.get("diagnostic")]
    if dopen:
        out += ["", "Непідготовлені запитання в діагностиках: " + "; ".join(
            f"{o['date']} «{o['el']}» — {'відповів' if o['ok'] else 'не зміг'}" for o in dopen) + "."]
    out += ["", "## Перевірки на новому сюжеті", ""]
    if checks:
        out += ["| Дата | Вид | Правильно | Пункти з помилкою |", "|---|---|---|---|"]
        for r in checks:
            out.append(f"| {r['date']} {r['slot']} | {r['task']} | {r['right']} з {r['heard']} | {', '.join(str(i + 1) for i in r['wrong']) or '—'} |")
        tot = sum(r["heard"] for r in checks)
        ok = sum(r["right"] for r in checks)
        out += ["", f"Разом {ok} з {tot} ({ok / tot:.0%})." if tot else ""]
    else:
        out.append("Перевірок ще не було.")
    other = [o for o in opens if not o.get("diagnostic")]
    if other:
        n_ok = sum(o["ok"] for o in other)
        out += ["", f"Непідготовлені запитання на прогулянках: відповів на {n_ok} з {len(other)}."]
    out.append("")
    return out


def share(rows):
    """[True/False/None] → «N з M (P%)» лише за перевіреними відповідями."""
    known = [r for r in rows if r is not None]
    ok = sum(1 for r in known if not r)
    return f"{ok} з {len(known)} ({ok / len(known):.0%})" if known else "—"


def story_section(walks, until):
    """Чи допомагає серіал. Самооцінка («важко») — слабкий доказ, тому поруч діагностики, які від серіалу не залежать."""
    import practice
    out = ["## Серіал: навчальна користь", ""]
    with_story = [w for w in walks if any(p.get("story") for p in w.get("parts", []))]
    if not with_story:
        return out + ["Прогулянок зі сценами ще не було.", ""]
    first = with_story[0]["date"]
    scenes = [p for w in with_story for p in w["parts"] if p.get("story")]
    out += [f"Прогулянок зі сценами {len(with_story)}, перша {first}. Сцен дослухано {sum(p['status'] == 'done' for p in scenes)} з {len(scenes)}, "
            f"прослухано {sum(p['heard'] for p in scenes) / 60:.0f} хв.", "",
            "| Прогулянки | Усього | Дослухано ядро | Перевірено | Слова без «важко» |", "|---|---|---|---|---|"]
    ids = {id(w) for w in with_story}
    for name, rows in (("без сцен", [w for w in walks if id(w) not in ids]), ("зі сценами", with_story)):
        words = []
        for w in rows:
            kinds = {p["id"]: p["type"] for p in w.get("parts", [])}
            words += [practice.is_hard(i) for i in w.get("items", []) if kinds.get(i.get("part")) in ("words", "review")]
        n = len(rows)
        out.append(f"| {name} | {n} | {sum(bool(w.get('finished')) for w in rows)} | {sum(bool(w.get('checked')) for w in rows)} | {share(words)} |")
    asks = [(w, a) for w in walks for a in w.get("asks", [])]
    story = [(w, a) for w, a in asks if a.get("story")]
    q, rec = [a for _, a in story if a["kind"] == "question"], [a for _, a in story if a["kind"] == "recall"]
    out += ["", "| Відповіді в сценах | Вдалося (з перевірених) | Без перевірки |", "|---|---|---|"]
    for lv, name in ((1, "запитання, знайомство"), (2, "запитання, закріплення"), (3, "запитання, перевірка")):
        r = [practice.is_hard(a) for a in q if a.get("level") == lv]
        out.append(f"| {name} | {share(r)} | {r.count(None)} |")
    r = [practice.is_hard(a) for _, a in story if a["kind"] == "find"]
    if r:
        out.append(f"| почуте в записі | {share(r)} | {r.count(None)} |")
    for hint in (3, 2, 1, 0):
        r = [practice.is_hard(a) for a in rec if a.get("hint") == hint]
        if r:
            out.append(f"| слово, підказка {hint} | {share(r)} | {r.count(None)} |")
    # слова, які питали в сценах, проти решти слів: як їх потім згадують у картках
    trained = {a["el"]: w["date"] for w, a in reversed(story) if a["kind"] == "recall"}
    after, rest = [], []
    for w in with_story:
        kinds = {p["id"]: p["type"] for p in w.get("parts", [])}
        for i in w.get("items", []):
            if kinds.get(i.get("part")) != "review":
                continue
            if i["el"] in trained and w["date"] > trained[i["el"]]:
                after.append(practice.is_hard(i))
            elif i["el"] not in trained:
                rest.append(practice.is_hard(i))
    out += ["", f"Повторення карток: слова, які питали в сценах, без «важко» {share(after)}; решта слів за той самий час {share(rest)}. "
            "У сцени йдуть найважчі слова, тож порівнюй зміну, а не самі числа.", ""]
    past = [w for w in walks if w["date"] <= until]
    hw = practice.hard_words(past, cardslib.build()["cards"], until)
    for r in hw["active"]:
        out.append(f"- «{r['el']}»: спроб {r['tries']}, вдалих прогулянок {r['ok']}, без перевірки {r['unproven']}, підказка зараз {r['hint']} з 3.")
    if hw["done"]:
        out.append(f"- Закріплено: {'; '.join(hw['done'])}.")
    cons = [c for c in practice.constructions(past, practice.load("sources/constructions.json")["constructions"]) if c["asked"]]
    out += ["", "Конструкції: " + "; ".join(f"рівень {n} — {sum(c['level'] == n for c in cons)}" for n in (1, 2, 3)) + ".", ""]
    few = sum(1 for a in q + rec if practice.is_hard(a) is not None)
    if few < 30:
        out += [f"**Даних ще мало:** перевірених відповідей {few}, для висновків треба хоча б 30.", ""]
    return out


def talk_section(talks):
    out = ["## Розмови з Claude", ""]
    if not talks:
        return out + ["Розмов ще не було.", ""]
    out += ["| Дата | Тема | Оцінка | Частини | Помилок | Взаєморозуміння |", "|---|---|---|---|---|---|"]
    for t in talks:
        sc = f"{t['score'][0]} з {t['score'][1]}" if t.get("score") else "—"
        pa = f"{t['parts'][0]} з {t['parts'][1]}" if t.get("parts") else "—"
        out.append(f"| {t['date']} | {t.get('topic') or {'mikhalis': 'з Міхалісом', 'character': 'сюжетна', 'exam': 'як на іспиті'}.get(t.get('kind'), '')} | {sc} | {pa} | {len(t.get('errors', []))} | {t.get('recovery') or '—'} |")
    ex = [e for t in talks for e in t.get("errors", [])][-6:]
    if ex:
        out += ["", "Приклади виправлених відповідей (останні): " + "; ".join(f"«{e.get('was', '')}» → «{e.get('right', '')}»" for e in ex) + "."]
    out.append("")
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out_file = None
    if "--out" in sys.argv:
        out_file = sys.argv[sys.argv.index("--out") + 1]
        args = [a for a in args if a != out_file]
    until = args[0] if args else dt.datetime.now(ZoneInfo("Asia/Nicosia")).date().isoformat()
    review = "--review" in sys.argv
    walks, talks = collect(until)
    story = "--story" in sys.argv
    title = "Серіал: навчальна користь" if story else "Матеріали до перегляду програми" if review else "Оцінка навантаження карток"
    lines = [f"# Volta · {title}", "", f"Дані від {PROGRAM['start']} до {until}: прогулянок {len(walks)}, розмов {len(talks)}.", ""]
    if story:
        lines += story_section(walks, until) + exam_section(walks)
    else:
        lines += load_section(walks, until)
    if review:
        lines += story_section(walks, until) + exam_section(walks) + desk_section(collect_desk(until)) + talk_section(talks)
    text = "\n".join(lines).rstrip() + "\n"
    if out_file:
        pathlib.Path(out_file).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(out_file).write_text(text, "utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
