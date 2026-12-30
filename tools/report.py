"""Volta: звіт за фактичними результатами (редакція 2 програми).

Читає прогулянки й картки через tools/cards.py (самооцінки — з приватного lexeis-data) і друкує Markdown.

  python tools/report.py --load   [ДО]   оцінка навантаження карток (8 січня): частка «важко» по тижнях,
                                         тривалість повторення, темп нових слів, прогулянки без перевірки
  python tools/report.py --review [ДО]   матеріали до перегляду програми (29–31 січня): усе з --load плюс
                                         діагностики, перевірки на новому сюжеті, непідготовлені запитання, розмови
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
VOID = {n: d["void"] for n, d in json.loads((ROOT / "sources" / "diagnostics.json").read_text("utf-8")).items()
        if isinstance(d, dict) and d.get("void")}  # діагностики, результату яких не можна довіряти
START = dt.date.fromisoformat(PROGRAM["start"])


def week_of(date: str) -> int:
    return (dt.date.fromisoformat(date) - START).days // 7 + 1


def week_range(n: int) -> str:
    a = START + dt.timedelta(days=7 * (n - 1))
    sunday = a + dt.timedelta(days=6)
    b = sunday if sunday.isoformat() >= PROGRAM.get("daily_from", "9999") else a + dt.timedelta(days=4)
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
            if not it.get("check"):  # не перевірено: ні «важко», ні «знаю»
                continue
            hard = it.get("check") == "hard"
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
        out += [""] + [f"Діагностика {n}: {VOID[n]}." for n in dict.fromkeys(str(r["diagnostic"]) for r in diag) if n in VOID]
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


def talk_section(talks):
    out = ["## Розмови з Claude", ""]
    if not talks:
        return out + ["Розмов ще не було.", ""]
    out += ["| Дата | Тема | Оцінка | Частини | Помилок | Взаєморозуміння |", "|---|---|---|---|---|---|"]
    for t in talks:
        sc = f"{t['score'][0]} з {t['score'][1]}" if t.get("score") else "—"
        pa = f"{t['parts'][0]} з {t['parts'][1]}" if t.get("parts") else "—"
        out.append(f"| {t['date']} | {t.get('topic') or ''} | {sc} | {pa} | {len(t.get('errors', []))} | {t.get('recovery') or '—'} |")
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
    title = "Матеріали до перегляду програми" if review else "Оцінка навантаження карток"
    lines = [f"# Volta · {title}", "", f"Дані від {PROGRAM['start']} до {until}: прогулянок {len(walks)}, розмов {len(talks)}.", ""]
    lines += load_section(walks, until)
    if review:
        lines += exam_section(walks) + desk_section(collect_desk(until)) + talk_section(talks)
    text = "\n".join(lines).rstrip() + "\n"
    if out_file:
        pathlib.Path(out_file).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(out_file).write_text(text, "utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
