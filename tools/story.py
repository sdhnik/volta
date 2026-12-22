"""Volta: серіал «Η Σκιά» у щоденних уроках. Сюжету в цьому файлі немає й не має бути (репо публічне).

Сцени лежать у приватному volta-media, тека story/: scenes/<id>.json (сценарій), audio/<id>.json і mp3 (готовий звук).
id = <епізод>-<am|pm>-<номер>: p1-am-1 (пролог, день 1), e01-pm-2. Група (p1-am) — усе, що звучить за одну прогулянку.

Черга, а не календар: на прогулянку йде перша група, у якій є недослухані сцени. Пропущена прогулянка нічого не губить:
її сцени просто прозвучать наступного разу, а нові тим часом чекають.

  python tools/story.py next   --media ДИР              що звучатиме далі і чи треба писати нову групу
  python tools/story.py state  --media ДИР              оновити story/state.json і story/heard.json за прогресом
  python tools/story.py attach ДАТА СЛОТ --media ДИР    поставити сцени в урок замість наповнювачів (повторний запуск безпечний);
                                                         --draft уночі для вечора: вважати, що ранок пройдуть
  python tools/story.py detach ДАТА СЛОТ                прибрати сцени й повернути звичайний урок
  python tools/story.py check  --media ДИР [ID …]       чи є в сценарії все потрібне (зміст не друкує)

--media: тека з volta-media; досить самої story/:
  git clone --filter=blob:none --sparse https://github.com/sdhnik/volta-media && git -C volta-media sparse-checkout set story
"""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards as cardslib  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
LESSONS = ROOT / "lessons"
START = "2026-12-28"
ID = re.compile(r"^([a-z]+)(\d+)-(am|pm)-(\d+)$")
HEARD_SHARE = 0.85  # майже дослухана сцена рахується прослуханою
PLACES = ("start", "after_words", "after_text", "after_review", "middle", "end")
TOTAL_MAX = 45 * 60  # прогулянка зі сценами разом
TOTAL_MIN = 40 * 60  # коротшою прогулянку теж не робимо


def read(p, default=None):
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def write(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")


def key(sid):
    m = ID.match(sid)
    return (m[1] != "p", int(m[2]), m[3] == "pm", int(m[4]))


def group_of(sid):
    return sid.rsplit("-", 1)[0]


# ---- стан ----
def progress_scenes():
    """Сцена → {date, slot, status, heard} за найкращим прослуховуванням."""
    out = {}
    for p in cardslib.load_progress():
        if p.get("slot") not in ("am", "pm"):  # у розмов і вправ за столом частини іншого вигляду
            continue
        for x in p.get("parts", []):
            if x.get("story") and x.get("status") != "none":
                old = out.get(x["story"])
                if not old or (old["status"] != "done" and (x["status"] == "done" or x["heard"] > old["heard"])):
                    out[x["story"]] = {"date": p["date"], "slot": p["slot"], "status": x["status"], "heard": x["heard"]}
    return out


def scenes(media):
    """Написані сцени за порядком: id → сценарій."""
    d = media / "story" / "scenes"
    ids = sorted((f.stem for f in d.glob("*.json") if ID.match(f.stem)), key=key)
    return {i: read(d / f"{i}.json") for i in ids}


def audio(media, sid):
    a = read(media / "story" / "audio" / f"{sid}.json")
    # file — шлях від кореня volta-media або лише ім'я
    return a if a and a.get("ok") and a.get("duration") and (media / "story" / "audio" / pathlib.PurePath(str(a.get("file"))).name).exists() else None


def seconds(media, sid, script):
    a = audio(media, sid)
    return a["duration"] if a else (script or {}).get("minutes", 5) * 60


def is_heard(media, sid, script, seen):
    p = seen.get(sid)
    return bool(p) and (p["status"] == "done" or p["heard"] >= HEARD_SHARE * seconds(media, sid, script))


def state(media):
    """Усе виводиться з прогресу й сценаріїв, тож стан не може розійтися з тим, що справді звучало."""
    seen, all_scenes = progress_scenes(), scenes(media)
    heard = {i: seen[i]["date"] for i, s in all_scenes.items() if is_heard(media, i, s, seen)}
    waiting = [i for i in all_scenes if i not in heard]
    clues, open_clues = {}, []
    for i, s in all_scenes.items():
        for c in s.get("clues", []):
            if i in heard:
                clues.setdefault(c, {"scene": i, "date": heard[i]})
    for i in waiting:
        open_clues += [c for c in all_scenes[i].get("clues", []) if c not in clues and c not in open_clues]
    groups = list(dict.fromkeys(group_of(i) for i in waiting))
    last = max(heard, key=key, default=None)
    return {"heard": heard, "waiting": waiting, "next_group": groups[0] if groups else None, "groups_ready": groups,
            "last_heard": last, "clues_given": clues, "clues_waiting": open_clues,
            "partly_heard": [i for i in waiting if i in seen and seen[i]["heard"] > 30]}


# ---- урок ----
def expand(parts):
    """Урок без сцен: замість кожної сцени її instead на старому місці (за номером pN). Решту порядку не чіпає."""
    out = [p for p in parts if p.get("type") != "story"]
    for p in parts:
        for x in p.get("instead", []) if p.get("type") == "story" else []:
            rank = (bool(x.get("bonus")), order_of(x))
            at = next((i for i, y in enumerate(out) if order_of(y) < 999 and (bool(y.get("bonus")), order_of(y)) > rank), len(out))
            if at == len(out) and not x.get("bonus"):
                at = next((i for i, y in enumerate(out) if y.get("bonus")), len(out))
            out.insert(at, {k: v for k, v in x.items() if k != "was"})
    return out


def order_of(p):
    m = re.match(r"p(\d+)", p.get("id", ""))
    return int(m[1]) if m else 999


def source(p):
    return (p.get("media") or {}).get("source")


def fillers(parts):
    """Що сцена може замінити, від найменш потрібного. Картки, головний текст, шедоуінг, запитання, перевірки,
    діагностику й NeoHel сцени не чіпають ніколи. Історія з «Про що історія» йде парою."""
    out = []
    bonus = [i for i, p in enumerate(parts) if p.get("bonus")]
    for i in bonus:
        if parts[i]["type"] == "podcast":
            pair = [i - 1, i] if i and parts[i - 1]["type"] == "explain" and parts[i - 1].get("bonus") else [i]
            out.append((1, pair))
    for i, p in enumerate(parts):
        if p.get("bonus") or p["type"] != "media" or p.get("diagnostic"):
            continue
        s = source(p)
        lecture = s == "speakasap" and "_answer" not in json.dumps(p["media"])
        rank = {"50languages": 0, "deltos": 2, "youtube-a2": 2, "greek-na-sluh": 2, "greek-vo-sne": 3, "speakasap": 5 if lecture else 4}.get(s)
        if rank is not None:
            out.append((rank, [i]))
    return [idx for _, idx in sorted(out, key=lambda x: (x[0], -x[1][0]))]


def place_index(parts, place):
    """Куди вставити сцену (індекс у списку без сцен)."""
    core = next((i for i, p in enumerate(parts) if p.get("bonus")), len(parts))
    diag = [i for i, p in enumerate(parts) if p.get("diagnostic")]
    if diag:
        return core  # діагностика й решта уроку йдуть без сюжету, сцена лише наприкінці
    find = lambda f: next((i + 1 for i, p in enumerate(parts[:core]) if f(p)), None)  # noqa: E731
    at = {"start": lambda: 0, "end": lambda: core, "middle": lambda: core // 2,
          "after_words": lambda: find(lambda p: p["type"] == "words"),
          "after_review": lambda: find(lambda p: p["type"] == "review"),
          "after_text": lambda: find(lambda p: p["type"] in ("dialogue", "questions"))}[place]()
    return core // 2 if at is None else at


def attach(lesson, group, seconds_of, part_seconds):
    """Ставить сцени групи в урок. group: [(id, place)]. Повертає (урок, попередження)."""
    parts = expand(lesson["parts"])
    pool, warns = fillers(parts), []
    cost = lambda idx: sum(part_seconds(parts[i], 1) for i in idx)  # noqa: E731
    total = sum(part_seconds(p, 1) for p in parts)
    taken = set()
    plan = []

    def choose():
        # найменш потрібне, після чого прогулянка ще не коротка; якщо такого немає, найкоротше
        return next((x for x in pool if total - cost(x) >= TOTAL_MIN), None) or min(pool, key=cost)

    for n, (sid, place) in enumerate(group, 1):
        need, mine = seconds_of(sid), []
        total += need
        at = place_index(parts, place)
        while pool and (not mine or total > TOTAL_MAX):
            pick = choose()
            pool.remove(pick)
            mine += pick
            total -= cost(pick)
        if not mine:
            warns.append(f"{sid}: немає чим замінити, прогулянка довшає")
        taken |= set(mine)
        plan.append((at, n, sid, need, sorted(mine)))
    if total > TOTAL_MAX:
        warns.append(f"разом {total / 60:.0f} хв: скороти сцени, картки й NeoHel не чіпай")
    out = []
    for i in range(len(parts) + 1):
        for at, n, sid, need, mine in plan:
            if at == i:
                title = "Η Σκιά" + (f" · сцена {n}" if len(group) > 1 else "")
                out.append({"id": f"s{n}", "type": "story", "title": title, "story": {"id": sid, "duration": round(need, 1)},
                            "instead": [parts[j] for j in mine]})
        if i < len(parts) and i not in taken:
            out.append(parts[i])
    return dict(lesson, parts=out), warns


# ---- перевірка сценарію ----
def check_scene(sid, s, a):
    out = []
    if s.get("id") != sid:
        out.append(f"id у файлі {s.get('id')!r}")
    if not re.match(r"^\d{4}-\d\d-\d\d$", str(s.get("date", ""))):
        out.append("немає date (день, коли сцена звучатиме)")
    if s.get("place") not in PLACES:
        out.append(f"place має бути одним з {', '.join(PLACES)}")
    if not isinstance(s.get("clues"), list) or not isinstance(s.get("facts"), list):
        out.append("clues і facts мають бути списками (можна порожніми)")
    if not a:
        return out + ["звуку ще немає або ok не true"]
    if a.get("date") != s.get("date"):
        out.append(f"звук зібрано на {a.get('date')}, а сценарій на {s.get('date')}")
    end = 0
    for i, c in enumerate(a.get("cues", []), 1):
        if not (end <= c.get("start", -1) < c.get("end", 0) <= a["duration"] + 0.5):
            out.append(f"запитання {i}: час поза межами або накладається")
        if c.get("kind") != "choice" and not (c.get("el") and c.get("uk")):
            out.append(f"запитання {i}: немає el або uk")
        end = c.get("end", end)
    layers = a.get("layers")
    if not layers:
        out.append("немає layers: художній шар не відділити від навчального")
    elif any(x.get("layer") not in ("story", "study") for x in layers):
        out.append("layers: лише story або study")
    return out


def main():
    argv = sys.argv[1:]
    media = None
    if "--media" in argv:
        k = argv.index("--media")
        media = pathlib.Path(argv[k + 1])
        del argv[k:k + 2]
    cmd, args = (argv or [""])[0], argv[1:]
    if cmd != "detach" and (not media or not (media / "story").is_dir()):
        sys.exit("потрібна тека volta-media зі story/: --media ДИР (без неї урок лишається звичайним)")
    if cmd in ("next", "state"):
        st = state(media)
        if cmd == "state":
            write(media / "story" / "state.json", st)
            write(media / "story" / "heard.json", {"heard": st["heard"]})
        # у вивід лише id: ключі доказів — у state.json
        print(json.dumps({k: st[k] for k in ("next_group", "waiting", "last_heard", "partly_heard")}
                         | {"write_new": len(st["groups_ready"]) < 1, "clues_waiting": len(st["clues_waiting"])}, ensure_ascii=False, indent=1))
    elif cmd in ("attach", "detach"):
        date, slot = args[:2]
        f = LESSONS / date / f"{slot}.json"
        lesson = read(f)
        if not lesson:
            sys.exit(f"немає {f}")
        if cmd == "detach":
            write(f, dict(lesson, parts=expand(lesson["parts"])))
            return
        if date < START:
            sys.exit(f"до {START} уроки звичайні: сцен не ставимо")
        if any(p["date"] == date and p.get("slot") == slot and p.get("started") for p in cardslib.load_progress()):
            print(f"{date} {slot}: прогулянку вже почато, урок не змінюю")
            return
        st, all_scenes = state(media), scenes(media)
        group = st["next_group"]
        if "--draft" in args and slot == "pm":
            # уночі ранок ще попереду: чернетка вечора бере групу після ранкової; о 13:00 черга вирішить остаточно
            morning = {p["story"]["id"] for p in (read(LESSONS / date / "am.json") or {}).get("parts", []) if p["type"] == "story"}
            group = next((g for g in st["groups_ready"] if not any(group_of(i) == g for i in morning)), None)
        ids = [i for i in st["waiting"] if group_of(i) == group]
        if not ids:
            write(f, dict(lesson, parts=expand(lesson["parts"])))
            print("сцен у черзі немає: урок звичайний")
            return
        import check_lesson
        lesson, warns = attach(lesson, [(i, all_scenes[i].get("place", "start")) for i in ids],
                               lambda i: seconds(media, i, all_scenes[i]), check_lesson.part_seconds)
        write(f, lesson)
        print(f"{date} {slot}: {', '.join(ids)}")
        for i in ids:
            if all_scenes[i].get("date") != date:
                warns.append(f"{i}: у сценарії date {all_scenes[i].get('date')}: постав {date}, онови факти (tools/practice.py) і запуш, щоб звук перезібрався")
        for w in warns:
            print("  увага", w)
    elif cmd == "check":
        bad = False
        for i, s in scenes(media).items():
            if args and i not in args:
                continue
            errors = check_scene(i, s, audio(media, i))
            print(i, "добре" if not errors else "")
            for e in errors:
                print("  ПОМИЛКА", e)
            bad |= bool(errors)
        sys.exit(bad)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
