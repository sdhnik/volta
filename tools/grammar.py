"""Volta: граматика від Міхаліса замість лекцій SpeakASAP (план у sources/grammar.json, звук у volta-media grammar/audio/).

plan_day.py кладе результат у поле grammar: яку сцену ставити вранці, що ввечері, коли контроль і чи можна прибрати лекцію.
Усе виводиться з прогресу, тож пропущена прогулянка лише зсуває план.

  python tools/grammar.py [ДАТА]
"""
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards as cardslib  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
HEARD_SHARE = 0.85


def blocks():
    return json.loads((ROOT / "sources" / "grammar.json").read_text("utf-8"))["blocks"]


def heard_media(progress):
    """src → {секунди, дослухано, дата} за найкращим прослуховуванням."""
    out = {}
    for w in progress:
        if w.get("slot") not in ("am", "pm"):
            continue
        for p in w.get("parts", []):
            srcs = p.get("media") or []
            for src in [srcs] if isinstance(srcs, str) else srcs:
                x = {"heard": p.get("heard") or 0, "done": p.get("status") == "done", "date": w["date"]}
                old = out.get(src)
                if not old or (x["done"], x["heard"]) > (old["done"], old["heard"]):
                    out[src] = x
    return out


def scene_part(s):
    return {"type": "media", "title": "Граматика з Міхалісом", "subtitle": s["title"], "intro": "Граматика з Міхалісом. Відповідай уголос у паузах.",
            "media": {"source": "grammar", "n": s["n"], "title": s["title"], "src": s["src"], "duration": s["duration"]}}


def control_result(block, progress):
    """Перевірена прогулянка, у якій прозвучали всі контрольні фрази: {date, right, of, passed} або None."""
    want = {i["el"] for i in block["control"]}
    best = None
    for w in progress:
        if w.get("slot") not in ("am", "pm") or not w.get("checked"):
            continue
        got = {i["el"]: bool(i.get("back")) or i.get("check") == "hard" for i in w.get("items", []) if i.get("el") in want}
        if set(got) == want:
            right = sum(not hard for hard in got.values())
            best = {"date": w["date"], "right": right, "of": len(want), "passed": right >= block["control_pass"]}
    return best  # остання спроба


def plan(date, progress=None, diagnostic=False):
    progress = cardslib.load_progress() if progress is None else progress
    before = [w for w in progress if w["date"] < date]
    today = [w for w in progress if w["date"] == date and w.get("slot") == "am"]
    out = []
    for b in blocks():
        def heard(ws):
            m = heard_media(ws)
            return {s["id"]: m[s["src"]]["date"] for s in b["scenes"]
                    if s["src"] in m and (m[s["src"]]["done"] or m[s["src"]]["heard"] >= HEARD_SHARE * s["duration"])}
        old, new = heard(before), heard(today)
        last = max(old.values(), default=None)
        gap = lambda n: last is None or (dt.date.fromisoformat(date) - dt.date.fromisoformat(last)).days >= n  # noqa: E731,B023
        x = {"block": b["id"], "speakasap_lesson": b["lesson"], "heard": old, "am": None, "pm": None, "control": None, "bonus": None}
        nxt = next((s for s in b["scenes"] if s["id"] not in old), None)
        if nxt and date >= b["from"] and gap(b["min_gap_days"]) and not diagnostic:
            x["am"] = {"scene": nxt["id"], "part": scene_part(nxt), "words": nxt["words"]}
            x["pm"] = {"only_if": "о 13:00: лише якщо ранкову сцену дослухано (heard_today)", "heard_today": nxt["id"] in new,
                       "review": {"type": "review", "title": "Форми дієслів" if nxt["n"] < 4 else "Від, з, для", "intro": "Скажи грецькою.", "pause": 7, "items": nxt["evening"]},
                       "exercise": nxt["exercise"]}
        result = control_result(b, before)
        if not nxt and not diagnostic and not (result and result["passed"]) and gap(b["control_after_days"]):
            if not result or (dt.date.fromisoformat(date) - dt.date.fromisoformat(result["date"])).days >= b["control_after_days"]:
                x["control"] = {"slot": "pm", "part": {"type": "review", "title": "Контроль граматики", "intro": "Скажи грецькою. Підказок немає.", "pause": 8, "items": b["control"]}}
        media = heard_media(before)
        for need, src in b["bonus"]:
            if need in old and src not in media:
                x["bonus"] = src
                break
        x["result"] = result
        x["lecture"] = ("ядро: контроль не пройдено, повернути половини лекції по одній" if result and not result["passed"]
                        else "прибрати, якщо користувач підтвердив, що пояснення зрозуміле" if result else "лише бонус (поле bonus)")
        out.append(x)
    return out


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    print(json.dumps(plan(a[0] if a else dt.date.today().isoformat()), ensure_ascii=False, indent=1))
