"""Volta: голосові розмови на сторінці «Volta: розмова» (docs/talk.md). Сюжету в цьому файлі немає й не має бути.

Закриті картки персонажів лежать у приватному volta-media: story/talks/<дата>.json. На сторінку їде зашита копія,
у публічне репо лише дата й вид розмови.

  python tools/talk.py level [ДАТА]                      рівень мови персонажа за попередніми розмовами
  python tools/talk.py check КАРТКА.json                 чи повна картка і чи не видає видима частина прихованого
  python tools/talk.py build КАРТКА.json --out ФАЙЛ      файл для сторінки + lessons/<дата>/talk.json
  python tools/talk.py state --media ДИР [ДАТА]          що дізнався герой і що ще треба подати резервом
  python tools/talk.py import РЕЗУЛЬТАТ.json --media ДИР  результат зі сторінки → progress/ (якщо телефон не зберіг) і story/talks/
"""
import base64
import datetime as dt
import json
import pathlib
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards as cardslib  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
KINDS = {"mikhalis": "Розмова з Міхалісом", "character": "Сюжетна розмова", "exam": "Розмова як на іспиті"}
DATE = re.compile(r"^\d{4}-\d\d-\d\d$")
VISIBLE = {"role", "context", "task", "items", "phrases", "image"}
IMAGE_MAX = 400_000


def read(p, default=None):
    p = pathlib.Path(p)
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def write(p, data):
    p = pathlib.Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFD", str(s or "")) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", s.lower().replace("ς", "σ")))


def today():
    return dt.datetime.now(ZoneInfo("Asia/Nicosia")).date().isoformat()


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
    u, k, after = c.get("user") or {}, c.get("card") or {}, c.get("after") or {}
    if c.get("date") != "_sample" and not DATE.match(str(c.get("date", ""))):
        out.append("немає date")
    if c.get("kind") not in KINDS:
        out.append(f"kind: {'/'.join(KINDS)}")
    if c.get("level") not in (1, 2, 3):
        out.append("level: 1, 2 або 3 (python tools/talk.py level)")
    if not re.match(r"^\d+(–\d+)?$", str(c.get("minutes", ""))):
        out.append("minutes: «5–7» або «10»")
    for f in ("role", "task"):
        if not u.get(f):
            out.append(f"user.{f} порожнє")
    if set(u) - VISIBLE:
        out.append(f"user: зайві поля {sorted(set(u) - VISIBLE)}: користувач побачить усе, що тут")
    img = u.get("image")
    if img and (not str(img).startswith("data:image/") or len(img) > IMAGE_MAX):
        out.append("user.image: лише data:image/… до 300 КБ")
    for f in ("name", "persona"):
        if not k.get(f):
            out.append(f"card.{f} порожнє")
    if "after" in k or re.search(r"\bE\d{1,2}\b", json.dumps(k, ensure_ascii=False)):
        out.append("card: ключів доказів і поля after тут не має бути, їм місце в after")
    if c.get("kind") == "exam":
        if after:
            out.append("exam: без сюжету, after не потрібне")
        return out
    ids, items = [x.get("id") for x in u.get("items", [])], k.get("items", [])
    if not 1 <= len(ids) <= 4 or ids != [x.get("id") for x in items]:
        out.append("user.items і card.items мають збігатися за id, від 1 до 4 пунктів")
    for x in items:
        if not (x.get("el") and x.get("uk")):
            out.append(f"card.items {x.get('id')}: потрібні el і uk")
        a = after.get(x.get("id")) or {}
        if not a.get("use") or not a.get("backup"):
            out.append(f"after.{x.get('id')}: потрібні use (де це знадобиться) і backup (як герой дізнається інакше)")
    if not k.get("silent"):
        out.append("card.silent порожнє: що персонаж не має видати")
    if not isinstance(k.get("names"), list):
        out.append("card.names: імена, адреси й назви з картки, які не мають потрапити в публічні картки")
    # видима частина не видає відповідей
    seen = f" {norm(json.dumps({x: y for x, y in u.items() if x != 'image'}, ensure_ascii=False))} "
    known = {norm(x) for x in c.get("known", [])}  # імена, які герой уже чув
    for n in k.get("names") or []:
        if norm(n) and norm(n) not in known and f" {norm(n)} " in seen:
            out.append("видима частина називає нове ім'я чи місце з card.names (якщо герой його вже чув, додай у known)")
    for x in items:
        for f in ("el", "uk"):
            if norm(x.get(f)) and f" {norm(x[f])} " in seen:
                out.append(f"видима частина містить відповідь {x.get('id')}")
        for num in re.findall(r"\d+", f"{x.get('el', '')} {x.get('uk', '')}"):
            if f" {num} " in seen:
                out.append(f"видима частина містить число з відповіді {x.get('id')}")
    return out


def page(c):
    reg = read(ROOT / "sources" / "constructions.json")["constructions"]
    secret = base64.b64encode(json.dumps(c["card"], ensure_ascii=False).encode()).decode()
    return {"date": c["date"], "kind": c["kind"], "title": c.get("title") or KINDS[c["kind"]], "minutes": c["minutes"], "level": c["level"],
            "user": c["user"], "secret": secret, "registry": [{"key": x["key"], "patterns": x["patterns"]} for x in reg]}


def public(c):
    return {"date": c["date"], "mode": "page", "kind": c["kind"], "title": KINDS[c["kind"]], "minutes": c["minutes"]}


# ---- результат ----
def progress(v):
    """Те саме, що пише Volta на телефоні (site/src/sync.js, buildTalk): тримай однаковими."""
    return {"date": v["date"], "slot": "talk", "kind": v["kind"], "topic": None, "score": [v["score"], 5] if v.get("score") else None, "parts": None,
            "errors": v.get("errors", []), "doubts": [dict(d, mine=False) for d in v.get("doubts", [])], "words": v.get("words", []),
            "good": v.get("good", []), "next": v.get("next", []), "hard_words": v.get("hard_words", []), "constructions": v.get("constructions", []),
            "asks": [{"kind": "question", "key": k, "check": "hard"} for k in v.get("keys", [])],
            "got": v.get("got", []), "missed": v.get("missed", []), "unclear": v.get("unclear", 0), "help": v.get("help", {}),
            "seconds": v.get("seconds", 0), "turns": v.get("turns", 0), "opened": None}


def state(media, now=None):
    """Пункти розмов: given (дізнався сам), use_next (ще не прозвучало далі), backup_due (подати резервом).
    Сцена, яка подала пункт, має в talk_used чи talk_backup запис «<дата>:<пункт>»; рахується лише дослухана."""
    now = now or today()
    import story
    seen, all_scenes = story.progress_scenes(), story.scenes(media)
    told = {"talk_used": set(), "talk_backup": set()}
    for sid, s in all_scenes.items():
        if story.is_heard(media, sid, s, seen):
            for f in told:
                told[f] |= set(s.get(f, []))
    res = results()
    out = {"given": {}, "use_next": [], "backup_due": [], "clues": {}}
    for f in sorted((media / "story" / "talks").glob("*.json")):
        if not DATE.match(f.stem):
            continue
        c = read(f)
        got = set((res.get(f.stem) or {}).get("got", []))
        for g, a in (c.get("after") or {}).items():
            ref = f"{f.stem}:{g}"
            if g in got:
                out["given"][ref] = f.stem
                if a.get("clue"):
                    out["clues"][a["clue"]] = {"scene": f"talk:{f.stem}", "date": f.stem}
                if ref not in told["talk_used"]:
                    out["use_next"].append(ref)
            elif f.stem < now and ref not in told["talk_backup"]:  # сьогоднішня розмова ще може відбутися
                out["backup_due"].append(ref)
    return out


def main():
    argv = sys.argv[1:]

    def opt(name):
        if name not in argv:
            return None
        k = argv.index(name)
        v = argv[k + 1]
        del argv[k:k + 2]
        return pathlib.Path(v)
    media, out = opt("--media"), opt("--out")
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
    elif cmd == "state" and media:
        print(json.dumps(state(media, args[0] if args else None), ensure_ascii=False, indent=1))
    elif cmd == "import" and args and media:
        r = read(args[0])
        r = r.get("data", r)
        if not DATE.match(str(r.get("date", ""))) or not isinstance(r.get("volta"), dict):
            sys.exit("це не результат розмови")
        write(media / "story" / "talks" / "results" / f"{r['date']}.json", r)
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
