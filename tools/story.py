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
  git clone --filter=blob:none --sparse https://github.com/sdhnik/volta-media && git -C volta-media sparse-checkout set story neohel-a2/transcripts
"""
import difflib
import json
import pathlib
import re
import sys
import unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards as cardslib  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
LESSONS = ROOT / "lessons"
START = "2026-12-28"
ID = re.compile(r"^([a-z]+)(\d+)-(am|pm)-(\d+)$")
HEARD_SHARE = 0.85  # майже дослухана сцена рахується прослуханою
PARTS = ("explain", "words", "review", "dialogue", "questions", "media", "exam")
PLACES = ("start", "after_words", "after_text", "after_review", "middle", "end")
TOTAL_MAX = 45 * 60  # прогулянка зі сценами разом
TOTAL_MIN = 40 * 60  # коротшою прогулянку теж не робимо
SHORT = 90  # репліка до чи після запису: якщо її немає, заміна не потрібна
WORD_LIKE = 0.6
QUOTE_LIKE = 0.7  # розшифровки машинні, тож цитату звіряємо наближено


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
    import talk
    talks = talk.state(media)  # що герой дізнався в розмовах сам, а що ще має подати сцена
    seen, all_scenes = progress_scenes(), scenes(media)
    heard = {i: seen[i]["date"] for i, s in all_scenes.items() if is_heard(media, i, s, seen)}
    waiting = [i for i in all_scenes if i not in heard]
    clues, open_clues = {}, []
    for i, s in all_scenes.items():
        for c in s.get("clues", []):
            if i in heard:
                clues.setdefault(c, {"scene": i, "date": heard[i]})
    for c, x in talks["clues"].items():
        clues.setdefault(c, x)
    for i in waiting:
        open_clues += [c for c in all_scenes[i].get("clues", []) if c not in clues and c not in open_clues]
    groups = list(dict.fromkeys(group_of(i) for i in waiting))
    last = max(heard, key=key, default=None)
    needs = {g: {k: list(dict.fromkeys(x for i in waiting if group_of(i) == g for x in (all_scenes[i].get("needs") or {}).get(k, [])))
                 for k in ("tracks", "words")} for g in groups}
    found = {}
    for i in heard:
        for f in all_scenes[i].get("findings", []):
            found.setdefault(f["clue"], {"scene": i, "date": heard[i], "src": f["src"]})
    return {"heard": heard, "waiting": waiting, "needs": needs, "found_in_records": found, "next_group": groups[0] if groups else None, "groups_ready": groups,
            "talks": talks, "last_heard": last, "clues_given": clues, "clues_waiting": open_clues,
            "partly_heard": [i for i in waiting if i in seen and seen[i]["heard"] > 30]}


# ---- урок ----
def expand(parts):
    """Урок без сцен: замість кожної сцени її instead на старому місці (за номером pN). Решту порядку не чіпає."""
    out = [{**{k: v for k, v in p.items() if k != "was_bonus"}, **({"bonus": True} if p.get("was_bonus") else {})}
           for p in parts if p.get("type") != "story"]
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


def anchor(parts, place):
    """before:<що> і after:<що>: індекс частини або None. <що> = шлях запису, джерело (speakasap) або тип частини (words)."""
    src = place.split(":", 1)[1]
    if src in PARTS:
        return next((i for i, p in enumerate(parts) if p["type"] == src), None)
    return next((i for i, p in enumerate(parts) if f'"{src}"' in json.dumps(p.get("media") or {}, ensure_ascii=False)
                 or (p.get("media") or {}).get("source") == src), None)


def place_index(parts, place):
    """Куди вставити сцену (індекс у списку без сцен)."""
    if place.startswith(("before:", "after:")):
        i = anchor(parts, place)
        return None if i is None else i + place.startswith("after:")
    core = next((i for i, p in enumerate(parts) if p.get("bonus")), len(parts))
    diag = [i for i, p in enumerate(parts) if p.get("diagnostic")]
    if diag:
        return core  # діагностика й решта уроку йдуть без сюжету, сцена лише наприкінці
    find = lambda f: next((i + 1 for i, p in enumerate(parts[:core]) if f(p)), None)  # noqa: E731
    at = {"start": lambda: 0, "end": lambda: len(parts) if all("bonus" not in p for p in parts) else core, "middle": lambda: core // 2,
          "after_words": lambda: find(lambda p: p["type"] == "words"),
          "after_review": lambda: find(lambda p: p["type"] == "review"),
          "after_text": lambda: find(lambda p: p["type"] in ("dialogue", "questions"))}[place]()
    return core // 2 if at is None else at


def attach(lesson, group, seconds_of, part_seconds):
    """Ставить сцени групи в урок. group: [(id, place)]. Повертає (урок, попередження).
    Якщо серед сцен є фінальна (end), бонуси йдуть перед нею: прогулянку завершує історія."""
    parts, warns = expand(lesson["parts"]), []
    # у день діагностики йде лише група з однієї фінальної сцени: завдання до записів змішали б сюжет із перевіркою
    if any(p.get("diagnostic") for p in parts) and any(":" in place for _, place in group):
        return dict(lesson, parts=parts), ["діагностика: ця група має завдання до записів, вона чекає наступної прогулянки"]
    # сцена про запис, якого в уроці немає, не має сенсу: вона й наступні чекають у черзі
    for k, (sid, place) in enumerate(group):
        if ":" in place and anchor(parts, place) is None:
            warns.append(f"ПОМИЛКА {sid}: в уроці немає {place.split(':', 1)[1]}; ця сцена й наступні не стали")
            group = group[:k]
            break
    if group and group[-1][1] == "end" and not any(p.get("diagnostic") for p in parts):
        parts = [{**{k: v for k, v in p.items() if k != "bonus"}, "was_bonus": True} if p.get("bonus") else p for p in parts]
    anchored = {anchor(parts, place) for _, place in group if ":" in place}
    pool = [idx for idx in fillers([dict(p, bonus=True) if p.get("was_bonus") else p for p in parts]) if not anchored & set(idx)]
    cost = lambda idx: sum(part_seconds(parts[i], 1) for i in idx)  # noqa: E731
    need = {sid: seconds_of(sid) for sid, _ in group}
    mine = {sid: [] for sid in need}
    total = sum(part_seconds(p, 1) for p in parts) + sum(need.values())

    def take(sid):
        # найменш потрібне, після чого прогулянка ще не коротка; якщо такого немає, найкоротше
        nonlocal total
        pick = next((x for x in pool if total - cost(x) >= TOTAL_MIN), None) or min(pool, key=cost)
        pool.remove(pick)
        mine[sid] += pick
        total -= cost(pick)

    while need and pool and total > TOTAL_MAX:
        take(max(need, key=lambda i: need[i] - cost(mine[i])))  # заміну отримує сцена, без якої діра найбільша
    for sid in need:
        if need[sid] > SHORT and not mine[sid]:
            if pool:
                take(sid)
            else:
                warns.append(f"{sid}: немає чим замінити, якщо сцена не озвучиться")
    taken = {i for m in mine.values() for i in m}
    plan, last = [], 0
    for n, (sid, place) in enumerate(group, 1):
        at = place_index(parts, place)
        if place == "middle":  # не далі за сцену, прив'язану до запису, яка звучить після неї
            at = min([at] + [place_index(parts, p) for _, p in group[n:] if ":" in p])
        if at < last:
            warns.append(f"{sid}: {place} стоїть раніше за попередню сцену, ставлю після неї")
            at = last
        last = at
        plan.append((at, n, sid, place))
    # завдання перед одним записом, а розбір після іншого: між ними не має бути нічого зайвого
    for (a, _, sid, one), (b, _, _, two) in zip(plan, plan[1:]):
        if one.startswith("before:") and two.startswith("after:") and "/" in one + two and b - a > 1:
            warns.append(f"{sid}: між завданням і розбором {b - a} частини; з'єднай записи однією частиною (media.tracks)")
    if total > TOTAL_MAX:
        warns.append(f"разом {total / 60:.0f} хв: скороти сцени, картки й NeoHel не чіпай")
    out = []
    for i in range(len(parts) + 1):
        for at, n, sid, place in plan:
            if at == i:
                title = "Η Σκιά" + (f" · сцена {n}" if len(group) > 1 else "")
                out.append({"id": f"s{n}", "type": "story", "title": title, "story": {"id": sid, "duration": round(need[sid], 1)},
                            # запис після репліки Міхаліса йде без сигналу й вступу Volta: він уже все сказав
                            **({"quiet_next": True} if place.startswith("before:") else {}),
                            "instead": [{**{k: v for k, v in parts[j].items() if k != "was_bonus"}, **({"bonus": True} if parts[j].get("was_bonus") else {})}
                                        for j in sorted(mine[sid])]})
        if i < len(parts) and i not in taken:
            out.append(parts[i])
    return dict(lesson, parts=out), warns


def plain(text):
    t = unicodedata.normalize("NFD", text.lower())
    return re.sub(r"[^\w]+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


def quote_found(quote, text):
    """Чи звучить фраза в записі: у вікні тієї самої довжини збігається і фраза загалом, і кожне довге слово
    (інакше «народився в Нікосії» зійшло б за «народився в Піреї»)."""
    like = lambda a, b: difflib.SequenceMatcher(None, a, b).ratio()  # noqa: E731
    q, t = plain(quote).split(), plain(text).split()
    if not q:
        return False
    for i in range(max(1, len(t) - len(q) + 1)):
        window = t[i:i + len(q)]
        if like(" ".join(q), " ".join(window)) >= QUOTE_LIKE and all(
                max(like(w, x) for x in t[max(0, i - 1):i + len(q) + 1]) >= WORD_LIKE for w in q if len(w) > 4):
            return True
    return False


def check_findings(s, media):
    """Докази із записів: фраза справді має звучати в оригіналі."""
    out = []
    for f in s.get("findings", []):
        if not all(f.get(k) for k in ("clue", "src", "quote", "uk")):
            out.append(f"findings {f.get('clue')}: потрібні clue, src, quote, uk")
            continue
        if f["clue"] not in s.get("clues", []):
            out.append(f"findings {f['clue']}: додай цей ключ і в clues")
        t = media / re.sub(r"/cd/(.+)\.mp3$", r"/transcripts/\1.json", f["src"])
        if t.suffix != ".json" or not t.exists():
            out.append(f"findings {f['clue']}: немає розшифровки до {f['src']}")
        elif not quote_found(f["quote"], read(t)["text"]):
            out.append(f"findings {f['clue']}: такої фрази в {f['src']} не знайдено")
    return out


# ---- перевірка сценарію ----
def check_scene(sid, s, a):
    out = []
    if s.get("id") != sid:
        out.append(f"id у файлі {s.get('id')!r}")
    if not re.match(r"^\d{4}-\d\d-\d\d$", str(s.get("date", ""))):
        out.append("немає date (день, коли сцена звучатиме)")
    if s.get("place") not in PLACES and not re.match(r"^(before|after):[\w./-]+$", str(s.get("place"))):
        out.append(f"place має бути одним з {', '.join(PLACES)} або before:/after:<запис>")
    record = "/" in str(s.get("place"))
    if record and s["place"].startswith("before:") and not s.get("task"):
        out.append("перед записом потрібен task: що в ньому шукати")
    if record and s["place"].split(":", 1)[1] not in (s.get("needs") or {}).get("tracks", []):
        out.append("запис із place має бути і в needs.tracks")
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
                         | {"needs": dict(list(st["needs"].items())[:2]), "write_new": len(st["groups_ready"]) < 1, "clues_waiting": len(st["clues_waiting"])}, ensure_ascii=False, indent=1))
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
            errors = check_scene(i, s, audio(media, i)) + check_findings(s, media)
            print(i, "добре" if not errors else "")
            for e in errors:
                print("  ПОМИЛКА", e)
            bad |= bool(errors)
        sys.exit(bad)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
