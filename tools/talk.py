"""Volta: голосові розмови на сторінці «Volta: розмова» за форматом усної частини іспиту (docs/talk.md).

Картка дня їде на сторінку файлом; у публічне репо лише дата, тема, тривалість і назви частин.

  python tools/talk.py level [ДАТА]                 рівень мови співрозмовника за попередніми розмовами
  python tools/talk.py check КАРТКА.json            чи повна картка
  python tools/talk.py build КАРТКА.json --out ФАЙЛ  файл для сторінки + lessons/<дата>/talk.json
  python tools/talk.py open ФАЙЛ_СТОРІНКИ.json      показати минулу картку (що вже питали, чи була несподіванка)
  python tools/talk.py import РЕЗУЛЬТАТ.json        результат зі сторінки → progress/, якщо телефон не зберіг
"""
import base64
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards as cardslib  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
KIND = "exam"
DATE = re.compile(r"^\d{4}-\d\d-\d\d$")
PARTS = {"about", "followup", "repeat", "picture", "choice", "story", "scene"}  # правила частин: talk-page/core.js
VISIBLE = {"task", "parts", "phrases", "image", "credit"}
IMAGE_MAX = 400_000


def read(p, default=None):
    p = pathlib.Path(p)
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def write(p, data):
    p = pathlib.Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")


def results():
    """Дата → прогрес розмови зі сторінки (kind є лише в нових)."""
    return {p["date"]: p for p in cardslib.load_progress() if p.get("slot") == "talk" and p.get("kind")}


def level(before=None):
    """1 на початку; +1 після двох поспіль упевнених розмов; −1 після важкої. Рахуємо лише те, що записано."""
    lv, row = 1, 0
    for date, p in sorted(results().items()):
        if before and date >= before:
            break
        score, hints = (p.get("score") or [None])[0], (p.get("help") or {}).get("hint", 0)
        if score is None:
            continue
        if score <= 2 or hints >= 4:
            lv, row = max(1, lv - 1), 0
        elif score >= 4 and hints <= 1:
            row += 1
            if row == 2:
                lv, row = min(3, lv + 1), 0
        else:
            row = 0
    return lv


# ---- картка ----
def check(c):
    out = []
    u, k = c.get("user") or {}, c.get("card") or {}
    if c.get("date") != "_sample" and not DATE.match(str(c.get("date", ""))):
        out.append("немає date")
    if not c.get("title"):
        out.append("немає title: тема розмови, її буде видно у Volta")
    if c.get("level") not in (1, 2, 3):
        out.append("level: 1, 2 або 3 (python tools/talk.py level)")
    if not re.match(r"^\d+(–\d+)?$", str(c.get("minutes", ""))):
        out.append("minutes: «5–7» або «10»")
    if set(u) - VISIBLE:
        out.append(f"user: зайві поля {sorted(set(u) - VISIBLE)}")
    mine, his = u.get("parts") or [], k.get("parts") or []
    kinds = [p.get("kind") for p in mine]
    if not kinds or kinds != [p.get("kind") for p in his] or set(kinds) - PARTS:
        out.append(f"user.parts і card.parts: ті самі kind у тому самому порядку, з {sorted(PARTS)}")
    for p in mine:
        if not p.get("title"):
            out.append(f"user.parts {p.get('kind')}: немає title")
        if p.get("kind") == "scene" and not all((p.get("card") or {}).get(f) for f in ("role", "goal", "limits")):
            out.append("scene: у user потрібна card {role, goal, limits}")
    for p in his:
        need = {"about": ["questions"], "followup": ["questions"], "repeat": ["items"], "picture": ["description", "after"],
                "choice": ["situation"], "story": ["topic"], "scene": ["role", "goal", "limits"]}.get(p.get("kind"), [])
        out += [f"card.parts {p['kind']}: немає {f}" for f in need if not p.get(f)]
    if "picture" in kinds:
        if not str(u.get("image", "")).startswith("data:image/") or len(u["image"]) > IMAGE_MAX:
            out.append("user.image: data:image/… до 300 КБ")
        if not u.get("credit"):
            out.append("user.credit: автор і ліцензія фото")
    if not isinstance(k.get("names"), list):
        out.append("card.names: особисті дані з картки, які не мають потрапити в публічні картки (може бути [])")
    return out


def page(c):
    secret = base64.b64encode(json.dumps(c["card"], ensure_ascii=False).encode()).decode()
    return {"date": c["date"], "kind": KIND, "title": c["title"], "minutes": c["minutes"], "level": c["level"],
            "user": c["user"], "secret": secret}


def public(c):
    return {"date": c["date"], "mode": "page", "kind": KIND, "title": c["title"], "minutes": c["minutes"], "parts": [p["kind"] for p in c["user"]["parts"]]}


# ---- результат ----
def progress(v):
    """Те саме, що пише Volta на телефоні (site/src/sync.js, buildTalk): тримай однаковими."""
    return {"date": v["date"], "slot": "talk", "kind": v["kind"], "topic": v.get("topic") or None, "score": [v["score"], 5] if v.get("score") else None,
            "parts": v.get("parts"), "recovery": v.get("recovery") or "не було",
            "errors": v.get("errors", []), "doubts": [dict(d, mine=False) for d in v.get("doubts", [])], "words": v.get("words", []),
            "good": v.get("good", []), "next": v.get("next", []), "hard_words": v.get("hard_words", []), "constructions": v.get("constructions", []),
            "unclear": v.get("unclear", 0), "help": v.get("help", {}),
            "seconds": v.get("seconds", 0), "turns": v.get("turns", 0), "opened": None}


def main():
    argv = sys.argv[1:]

    def opt(name):
        if name not in argv:
            return None
        k = argv.index(name)
        v = argv[k + 1]
        del argv[k:k + 2]
        return pathlib.Path(v)
    out = opt("--out")
    cmd, args = (argv or [""])[0], argv[1:]
    if cmd == "level":
        print(level(args[0] if args else None))
    elif cmd in ("check", "build") and args:
        c = read(args[0])
        errors = check(c)
        for e in errors:
            print("ПОМИЛКА", e)
        if errors:
            sys.exit(1)
        if cmd == "build":
            if not out:
                sys.exit("куди писати: --out ФАЙЛ")
            write(out, page(c))
            if DATE.match(c["date"]) and "--no-lesson" not in argv:
                write(ROOT / "lessons" / c["date"] / "talk.json", public(c))
        print("картка в порядку")
    elif cmd == "open" and args:
        c = read(args[0])
        secret = json.loads(base64.b64decode(c.pop("secret")))
        c["user"].pop("image", None)
        print(json.dumps(dict(c, card=secret), ensure_ascii=False, indent=1))
    elif cmd == "import" and args:
        r = read(args[0])
        r = r.get("data", r)
        if not DATE.match(str(r.get("date", ""))) or not isinstance(r.get("volta"), dict):
            sys.exit("це не результат розмови")
        f = ROOT / "progress" / f"{r['date']}-talk.json"
        if f.exists():
            print("телефон уже зберіг підсумок: progress не змінюю")
        else:
            write(f, dict(progress(r["volta"]), app="page", saved=r.get("saved")))
            print(f"записано {f.name}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
